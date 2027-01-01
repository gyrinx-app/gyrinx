"""Each qualifying Greim loss survives independently into the ended cycle."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import alliances, cycles, post_cycle
from n26.core.campaigns import campaign_operation
from n26.core.models import ActionRecord, LedgerEvent
from n26.core.models.post_battle import DeferredGangAction as Obligation
from n26.core.operations import Refusal, operation
from n26.core.post_battle import preview_report, start_correction
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import GANG_ACTIONS
from n26.library import alliance_setup
from n26.library import authoring as a
from n26.library.models import Slot
from n26.tests import test_campaign_cycles as clock
from n26.tests.sandbox.actions import assign, hire, tally
from n26.tests.sandbox.test_alliance_agreement import build_alliance
from n26.tests.sandbox.test_alliance_history import form, report_for
from n26.tests.sandbox.test_alliance_report import apply, save

pytestmark = pytest.mark.django_db
opened = clock.opened
template = clock.template
post_cycle_flag = clock.post_cycle_flag


@pytest.fixture
def offer(
    owner,
    gang_type,
    person_type,
    campaign_type,
    template,
    opened,
    counter_tracking,
    post_cycle_flag,
    client,
):
    FeatureFlag.objects.create(slug=GANG_ACTIONS, availability=Availability.EVERYONE)
    deal = build_alliance(
        owner,
        gang_type,
        person_type,
        campaign_type,
        budget=1000,
        arbitrator=User.objects.create_user("arbitrator"),
    )
    cycles.configure(
        deal.campaign,
        actor=deal.campaign.owner,
        template_id=template.pk,
        current_position=0,
        mode="repeating",
        request_key=uuid4(),
    )
    alliance_setup._action(deal.offer, deal.pick, "service")
    deal.agreement = form(deal)
    deal.delegate = alliances.delegates(deal.agreement).first()
    profile = a.create_profile("Regular", person_type, gang_type, price=60)
    deal.recruit = hire(deal.gang, profile, "Echo", paid=60)
    assign(a.create_subtype("Ganger"), miniature=deal.recruit)
    assign(Slot.objects.get(name="Lasting Injury"), miniature=deal.recruit)
    deal.counter = assign(a.create_counter("XP"), miniature=deal.recruit)
    deal.gear = assign(
        a.create_weapon("Autogun", profiles=[("Shot", 0)]), miniature=deal.recruit
    )
    client.force_login(owner)
    return deal


def result(deal, battle=None):
    report = report_for(deal.gang, battle, models=[deal.delegate])
    answers = {"agreement": str(deal.agreement.pk), "result": "lost"}
    report = save(report, report.draft | {"gang_actions": answers})
    saved = apply(report)
    assert saved.receipt["gang_actions"]["results"][0]["reminder"]
    return report


def change_result(report, outcome):
    answers = report.draft["gang_actions"] | {"result": outcome}
    return save(report, report.draft | {"gang_actions": answers})


def end(deal):
    campaign = deal.campaign
    clock.advance(campaign, campaign.owner, cycles.load(campaign))
    cycle = post_cycle.ended_cycle(post_cycle.endings(campaign).get())
    return reverse("n26-post-cycle", args=[campaign.pk, deal.gang.pk, cycle.pk])


def read(client, url):
    return client.get(url, HTTP_ACCEPT="application/json").json()["props"]


def body(check, target="", faces=(), mode="record"):
    return dict(
        command="decide",
        key=check["key"],
        revision=check["revision"],
        mode=mode,
        target=str(target),
        faces=json.dumps(faces),
    )


def test_an_explicitly_untracked_battle_cannot_hold_the_current_cycle(offer, client):
    with campaign_operation(offer.campaign, offer.campaign.owner) as op:
        battle = op.record_battle(
            timezone.localdate(), [offer.gang], scenario="Docks", cycle=None
        )
    assert battle.cycle_id is None
    report = result(offer, battle)
    assert not Obligation.objects.get(report=report).cycle_id
    assert not read(client, end(offer))["checks"]["pending"]
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)


def test_later_recruits_cannot_be_drawn_for_an_earlier_cycle(
    offer, client, make_profile
):
    result(offer)
    url = end(offer)
    late = hire(offer.gang, make_profile("Scout"), "Late arrival")
    assign(a.create_subtype("Prospect"), miniature=late)
    assign(Slot.objects.get(name="Lasting Injury"), miniature=late)
    (check,) = read(client, url)["checks"]["pending"]
    assert [row["id"] for row in check["deferred"]["targets"]] == [
        str(offer.recruit.pk)
    ]
    assert client.post(url, body(check, late.pk, [6, 1])).status_code == 422
    assert client.post(url, body(check, offer.recruit.pk, [2, 4, 5])).status_code == 200
    late.refresh_from_db()
    assert late.status == Status.ACTIVE
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)


def test_an_arbitrator_can_resolve_service_for_a_gang_in_the_rollout(offer, client):
    from django.contrib.auth.models import Group

    group = Group.objects.create(name="Gang actions")
    offer.gang.owner.groups.add(group)
    FeatureFlag.objects.filter(slug=GANG_ACTIONS).update(
        group=group, availability=Availability.ALLOWLIST
    )
    result(offer)
    url = end(offer)
    client.force_login(offer.campaign.owner)
    (check,) = read(client, url)["checks"]["pending"]
    response = client.post(url, body(check, offer.recruit.pk, [3, 1, 4]))
    assert response.status_code == 200
    assert not read(client, url)["checks"]["pending"]
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)


@pytest.mark.parametrize(
    "faces,status,credits,xp",
    [
        ([6, 1], Status.DEAD, 60, 0),
        ([6, 5], Status.DEAD, 60, 0),
        ([3, 1, 4], Status.RECOVERY, 0, 4),
        ([2, 4, 5], Status.ACTIVE, 0, 5),
    ],
)
def test_service_commits_injury_gear_and_award_together(
    offer, client, faces, status, credits, xp
):
    report = result(offer)
    offer.gang.refresh_from_db()
    before = offer.gang.credits
    url = end(offer)
    page = read(client, url)
    assert not page["fighters"]
    (check,) = page["checks"]["pending"]
    assert check["deferred"]["kind"] == "secondment"
    assert not check["deferred"]["manual"]
    (target,) = check["deferred"]["targets"]
    assert target["id"] == str(offer.recruit.pk)
    assert target["items"] == ["Autogun"]
    assert client.post(url, body(check, offer.delegate.pk, faces)).status_code == 422
    assert client.post(url, body(check, offer.recruit.pk, [7, 1])).status_code == 422
    data = body(check, offer.recruit.pk, faces)
    response = client.post(url, data)
    assert response.status_code == 200, response.content
    assert client.post(url, data).status_code == 200
    assert client.post(url, dict(data, key=str(uuid4()))).status_code == 422
    row = Obligation.objects.get(report=report)
    assert row.state == Obligation.State.RESOLVED
    assert row.result["xp"] == xp and row.result["credits"] == credits
    assert (
        LedgerEvent.objects.get(batch=row.batch, kind=LedgerEvent.Kind.ROLLED).roll
        == faces[0] * 10 + faces[1]
    )
    assert not ActionRecord.objects.filter(gang=offer.gang).exists()
    offer.recruit.refresh_from_db()
    offer.gear.refresh_from_db()
    offer.gang.refresh_from_db()
    assert offer.gang.credits == before + credits
    assert offer.recruit.status == status
    assert offer.gear.archived == (status == Status.DEAD)
    if xp:
        assert (
            LedgerEvent.objects.get(
                batch=row.batch, kind=LedgerEvent.Kind.TALLIED
            ).counter_delta
            == xp
        )
    assert_reconciled(offer.gang)
    page = read(client, url)
    assert not page["checks"]["pending"]
    assert len(page["checks"]["resolved"]) == 1


def test_multiple_losses_recheck_pool_and_corrections_cannot_cancel_completed_service(
    offer, client, owner
):
    first = result(offer)
    second = result(offer)
    third = result(offer)
    correction = start_correction(third, actor=owner)
    withdrawn = change_result(correction, "draw")
    apply(withdrawn)
    assert Obligation.objects.get(report=third).state == Obligation.State.CANCELLED
    url = end(offer)
    one, two = read(client, url)["checks"]["pending"]
    with patch("n26.core.secondment.Dice.roll", side_effect=[31, 2]) as draws:
        request = body(one, mode="roll")
        assert client.post(url, request).status_code == 200
        assert client.post(url, request).status_code == 200
        assert draws.call_count == 2
    stale = body(two, offer.recruit.pk, [1, 2, 5])
    assert client.post(url, stale).status_code == 422
    (current,) = read(client, url)["checks"]["pending"]
    assert not current["deferred"]["targets"]
    assert client.post(url, body(current, mode="done")).status_code == 200
    assert (
        Obligation.objects.get(report=second).result["summary"]
        == "No eligible fighters"
    )
    correction = start_correction(first, actor=owner)
    changed = change_result(correction, "won")
    plan = preview_report(changed, actor=owner)
    assert not plan.valid and "already been resolved" in " ".join(plan.errors)
    fixed = change_result(changed, "lost")
    corrected = apply(fixed)
    entry = corrected.receipt["gang_actions"]["results"][0]
    assert entry["deferred"]["state"] == "resolved"
    assert entry["summary"] == "Already resolved in the post-cycle sequence."
    assert not read(client, url)["checks"]["pending"]
    offer.gang.refresh_from_db()
    assert offer.gang.credits == 840
    assert_reconciled(offer.gang)


def test_only_a_prior_secondment_can_cover_another_loss(offer, client):
    first = result(offer)
    second = result(offer)
    url = end(offer)
    one, two = read(client, url)["checks"]["pending"]
    assert one["deferred"]["multiple"] and not one["deferred"]["coveredBy"]
    assert client.post(url, body(two, mode="covered")).status_code == 422
    assert client.post(url, body(one, offer.recruit.pk, [2, 1, 2])).status_code == 200
    (again,) = read(client, url)["checks"]["pending"]
    assert not again["deferred"]["coveredBy"]
    assert client.post(url, body(again, mode="covered")).status_code == 422
    client.force_login(offer.campaign.owner)
    (again,) = read(client, url)["checks"]["pending"]
    earlier = Obligation.objects.get(report=first)
    assert again["deferred"]["coveredBy"] == str(earlier.pk)
    assert client.post(url, body(again, mode="covered")).status_code == 200
    covered = Obligation.objects.get(report=second)
    assert covered.result["covered_by"] == str(earlier.pk)
    assert not LedgerEvent.objects.filter(
        batch=covered.batch, kind=LedgerEvent.Kind.ROLLED
    ).exists()


@pytest.mark.parametrize("faces", [[3, 1, 3], [6, 1]])
def test_service_injuries_prevent_post_cycle_actions_including_direct_command(
    offer, client, faces
):
    from n26.library.models import Action

    action = a.create_action(
        "Scout",
        Action.Timing.POST_CYCLE,
        outcomes=[a.create_outcome("Report back", a.record_action())],
        requires_ended_cycle=True,
    )
    assign(action, miniature=offer.recruit)
    result(offer)
    url = end(offer)
    (check,) = read(client, url)["checks"]["pending"]
    command = dict(
        command="start", fighter=offer.recruit.pk, action=action.pk, key=uuid4()
    )
    assert client.post(url, command).status_code == 422
    assert client.post(url, body(check, offer.recruit.pk, faces)).status_code == 200
    response = client.post(url, command)
    assert response.status_code == 422, response.content
    assert not ActionRecord.objects.filter(gang=offer.gang).exists()
    assert not any(
        row["id"] == str(offer.recruit.pk) for row in read(client, url)["fighters"]
    )
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)


@pytest.fixture
def advancement(offer, client):
    xp = offer.counter.counter
    kind = a.create_slot_type("Advancement")
    pick = a.create_pickable("Initiative", kind, rating_contribution=5)
    table = a.create_picklist(
        "Advancements", kind, dice="2d6", roll_selects="threshold"
    )
    a.add_picklist_member(table, pick, position=0, roll_low=2)
    slot = a.create_slot("Advance", kind, table)
    action = a.create_action(
        "Advance",
        "post_cycle",
        outcomes=[a.create_outcome("Advance", a.resolve_advancement(slot))],
        allowance_rule=a.rank_allowance_rule(xp),
    )
    assign(action, miniature=offer.recruit)
    assign(a.create_rank_table("Ranks", xp, thresholds=[4, 5]), miniature=offer.recruit)
    tally(offer.counter, 5)
    report = result(offer)

    def correct(outcome):
        draft = start_correction(report, actor=offer.gang.owner)
        apply(change_result(draft, outcome))

    # The loss is withdrawn before the cycle ends, then restored after a start.
    correct("draw")
    url = end(offer)
    command = dict(
        command="start", fighter=offer.recruit.pk, action=action.pk, key=uuid4()
    )
    assert client.post(url, command).status_code == 200
    record = ActionRecord.objects.get(gang=offer.gang)
    return url, command, record, pick, correct


@pytest.mark.parametrize("resolved", [False, True])
def test_a_late_loss_prevents_replacing_an_earlier_roll(
    offer, advancement, client, resolved
):
    url, _, record, _, correct = advancement
    key = uuid4()
    with operation(offer.gang, actor=offer.gang.owner) as op:
        original = op.record_action_roll(
            record, record.outcome.operation, key, rolled=4
        )
    correct("lost")
    if resolved:
        (check,) = read(client, url)["checks"]["pending"]
        assert (
            client.post(url, body(check, offer.recruit.pk, [3, 1, 4])).status_code
            == 200
        )
    with operation(offer.gang, actor=offer.gang.owner) as op:
        replay = op.record_action_roll(record, record.outcome.operation, key, rolled=4)
        assert replay.roll_event_id == original.roll_event_id
    with (
        pytest.raises(Refusal, match="checks|injury prevents"),
        operation(offer.gang, actor=offer.gang.owner) as op,
    ):
        op.record_action_roll(
            record,
            record.outcome.operation,
            uuid4(),
            rolled=5,
            previous_roll=original.roll_event_id,
        )
    assert record.ledger_events.get(kind=LedgerEvent.Kind.ROLLED).roll == 4
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)


@pytest.mark.parametrize(
    "faces,state",
    [
        ([3, 1, 4], ActionRecord.State.COMPLETED),
        ([6, 1], ActionRecord.State.APPLIED_BY_HAND),
    ],
)
def test_a_late_loss_keeps_the_recorded_advancement_but_blocks_another_use(
    offer, advancement, client, faces, state
):
    url, command, record, pick, correct = advancement
    with operation(offer.gang, actor=offer.gang.owner) as op:
        op.record_action_roll(record, record.outcome.operation, uuid4(), rolled=4)
    correct("lost")
    (check,) = read(client, url)["checks"]["pending"]
    assert client.post(url, command).status_code == 200
    assert client.post(url, body(check, offer.recruit.pk, faces)).status_code == 200
    assert client.post(url, command).status_code == 200
    with operation(offer.gang, actor=offer.gang.owner) as op:
        if state == ActionRecord.State.APPLIED_BY_HAND:
            op.apply_action_by_hand(record)
        else:
            reviewed = op.review_action(
                record, outcome=record.outcome, terms={"pickable_id": str(pick.pk)}
            )
            op.complete_action(
                reviewed,
                outcome=record.outcome,
                revision=reviewed.revision,
                review=reviewed.review,
            )
    record.refresh_from_db()
    assert record.state == state
    assert record.ledger_events.get(kind=LedgerEvent.Kind.ROLLED).roll == 4
    response = client.post(url, dict(command, key=uuid4()))
    assert response.status_code == 422
    assert "injury prevents" in response.json()["error"]
    assert_reconciled(offer.gang)


def test_an_unrolled_advancement_can_be_cancelled_but_not_rolled_after_a_late_loss(
    offer, advancement, client
):
    url, command, record, _, correct = advancement
    correct("lost")
    (check,) = read(client, url)["checks"]["pending"]
    assert client.post(url, command).status_code == 422
    with pytest.raises(Refusal, match="Finish the gang"):
        with operation(offer.gang, actor=offer.gang.owner) as op:
            op.record_action_roll(record, record.outcome.operation, uuid4(), rolled=4)
    assert client.post(url, body(check, offer.recruit.pk, [3, 1, 4])).status_code == 200
    with pytest.raises(Refusal, match="injury prevents"):
        with operation(offer.gang, actor=offer.gang.owner) as op:
            op.record_action_roll(record, record.outcome.operation, uuid4(), rolled=4)
    with operation(offer.gang, actor=offer.gang.owner) as op:
        op.cancel_action(record)
    record.refresh_from_db()
    assert record.state == ActionRecord.State.CANCELLED
    assert not record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).exists()
    assert_reconciled(offer.gang)


def test_multiple_candidates_do_not_add_queries_and_include_granted_subtypes(
    offer, person_type, gang_type
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core.secondment import candidates

    xp = offer.counter.counter
    slot = Slot.objects.get(name="Lasting Injury")
    profile = a.create_profile("Youth", person_type, gang_type, price=35)
    rank = a.create_subtype("Prospect")
    a.modifier("New blood", a.targets_model(), a.ef_adds(rank), attach_to=profile)

    def measure(size):
        campaign = offer.campaign
        clock.advance(campaign, campaign.owner, cycles.load(campaign))
        cycle = post_cycle.ended_cycle(post_cycle.endings(campaign).first())
        with CaptureQueriesContext(connection) as queries:
            pool = candidates(offer.gang, cycle)
        assert len(pool) == size
        return len(queries)

    count = 0
    for i in range(4):
        fighter = hire(offer.gang, profile, f"Youth {i}")
        assign(xp, miniature=fighter)
        assign(slot, miniature=fighter)
        if not i:
            count = measure(2)
    assert measure(5) <= count
    offer.gang.refresh_from_db()
    assert_reconciled(offer.gang)
