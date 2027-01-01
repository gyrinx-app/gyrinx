"""Starting a post-cycle action reuses reads only within the new draft."""

import json
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import card, cycle_decisions, post_cycle
from n26.core.cycle_context import CycleContext
from n26.core.deletion import destroy_campaign
from n26.core.models import ActionRecord, LedgerEvent
from n26.core.models.cycle import CycleDecision
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import GANG_ACTIONS
from n26.library import authoring
from n26.library.action_builder import create_from_draft
from n26.library.models import Action, Counter, StatlineType, Subtype
from n26.library.standard_content import MODEL_STATLINE, STANDARD_CONTENT
from n26.tests import test_campaign_cycles as cycles
from n26.tests.sandbox.actions import (
    assign,
    found_gang,
    hire,
    join_campaign,
    remove,
    tally,
)

pytestmark = pytest.mark.django_db

campaign = cycles.campaign
configured = cycles.configured
counter_action = cycles.counter_action
ended_sequence = cycles.ended_sequence
opened = cycles.opened
owner = cycles.owner
player = cycles.player
post_cycle_flag = cycles.post_cycle_flag
template = cycles.template


@pytest.fixture
def sequence(ended_sequence, campaign):
    gang, _, _ = ended_sequence
    cycle = post_cycle.ended_cycle(post_cycle.endings(campaign).get())
    return reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk]), cycle


def start_body(fighter, action):
    return {
        "command": "start",
        "fighter": fighter.pk,
        "action": action.pk,
        "key": str(uuid4()),
    }


def give_xp(fighter):
    xp = Counter.objects.get(name="XP")
    held = fighter.assignments.filter(counter=xp, archived=False).first()
    tally(held or assign(xp, miniature=fighter), 4)


class TestFighterTable:
    """Group by stable fighter identity and expose each available choice."""

    def test_results_and_remaining_actions_load_together_as_the_roster_grows(
        self, ended_sequence, sequence, client
    ):
        gang, fighter, start = ended_sequence
        url, _ = sequence
        scout = authoring.create_action(
            "Scout",
            Action.Timing.POST_CYCLE,
            outcomes=[
                authoring.create_outcome("Report back", authoring.record_action())
            ],
            requires_ended_cycle=True,
            allow_repeat_in_cycle=True,
        )
        watch = authoring.create_action(
            "Keep watch",
            Action.Timing.POST_CYCLE,
            outcomes=[authoring.create_outcome("Look out", authoring.record_action())],
            requires_ended_cycle=True,
        )

        def report(model):
            assign(scout, miniature=model)
            assign(watch, miniature=model)
            review = start(scout, model)
            saved = client.post(review["commandHref"], review["values"])
            assert saved.status_code == 200, saved.content

        def check_table(size):
            with CaptureQueriesContext(connection) as queries:
                props = client.get(url).context["props"]
            assert len(props["fighters"]) == len(props["records"]) == size
            assert {row["fighterId"] for row in props["records"]} == {
                row["id"] for row in props["fighters"]
            }
            for row in props["fighters"]:
                assert {a["name"]: a["available"] for a in row["actions"]} == {
                    "Scout": True,
                    "Keep watch": False,
                }
            return len(queries)

        report(fighter)
        count = check_table(1)
        for _ in range(4):
            report(hire(gang, fighter.membership.profile, fighter.name))
        assert check_table(5) <= count


class TestSequenceDialog:
    accept = {"Accept": "application/json"}

    def test_review_reads_one_definition_and_confirmation_rechecks_hidden_outcomes(
        self, ended_sequence, sequence, counter_action, client, homebrew
    ):
        from n26.library.models import ActionOutcome, ApplyChange

        _, fighter, _ = ended_sequence
        url, _ = sequence
        action, _, change, balance = counter_action
        bonus = authoring.counter_change(change.counter, "add", 5, pack=homebrew)
        hidden = authoring.create_outcome(
            "Gain five marks",
            authoring.apply_changes(bonus, pack=homebrew),
            pack=homebrew,
        )
        authoring.add_action_outcome(
            action, hidden, eligibility_counter=change.counter, pack=homebrew
        )
        href = client.post(url, start_body(fighter, action)).json()["href"]
        with CaptureQueriesContext(connection) as queries:
            page = client.get(href, headers=self.accept).json()["props"]
        assert page["facts"]["stage"] == "review"
        assert not page["facts"]["change_href"]
        for model in (ActionOutcome, ApplyChange):
            assert (
                sum(f'FROM "{model._meta.db_table}"' in q["sql"] for q in queries) == 1
            )

        # A hidden choice is still part of the definition the player reviewed.
        authoring.revise(bonus, amount=6)
        response = client.post(page["commandHref"], page["values"])
        assert response.status_code == 422, response.content
        assert b"The action changed" in response.content
        balance.counter_value.refresh_from_db()
        assert balance.counter_value.value == 0

    def test_start_confirm_and_refresh(
        self, ended_sequence, sequence, counter_action, client, endpoint_result, owner
    ):
        _, fighter, _ = ended_sequence
        url, _ = sequence
        action, _, _, balance = counter_action
        start = start_body(fighter, action)
        href = endpoint_result(client.post(url, start))["href"]
        before = LedgerEvent.objects.count()
        page = client.get(href, headers=self.accept).json()["props"]
        assert page["action"] == href
        assert page["facts"]["stage"] == "review"
        assert page["commandHref"].endswith("?presentation=dialog")
        direct = client.get(href).context["action_props"]
        assert direct["facts"]["changes"] == page["facts"]["changes"]
        assert "presentation" not in direct["commandHref"]
        assert LedgerEvent.objects.count() == before

        response = client.post(page["commandHref"], page["values"])
        saved = endpoint_result(response)
        assert saved["facts"]["counterAward"] == {"name": "Marks", "amount": 3}
        assert not list(get_messages(response.wsgi_request))
        replay = client.post(page["commandHref"], page["values"]).json()
        assert replay["replayed"] and replay["facts"] == saved["facts"]
        balance.counter_value.refresh_from_db()
        assert balance.counter_value.value == 3
        roster = client.get(url, headers=self.accept).json()["props"]
        assert [r["status"] for r in roster["records"]] == ["completed"]
        assert roster["records"][0]["href"] == saved["nextUrl"]
        assert not roster["fighters"][0]["actions"][0]["available"]

        client.force_login(owner)
        done = client.get(saved["nextUrl"], headers=self.accept).json()["props"]
        assert done["facts"]["stage"] == "done"
        assert done["facts"]["undo_label"] == "Undo Field study"
        assert client.get(url, headers=self.accept).json()["props"]["arbitrator"]

    def test_the_quick_result_uses_the_actual_counter_change(
        self, ended_sequence, sequence, counter_action, client
    ):
        _, fighter, _ = ended_sequence
        url, _ = sequence
        action, _, change, balance = counter_action
        # The author raised the minimum after this fighter started on zero.
        authoring.revise(change.counter, minimum=5)
        href = client.post(url, start_body(fighter, action)).json()["href"]
        page = client.get(href, headers=self.accept).json()["props"]
        saved = client.post(page["commandHref"], page["values"]).json()
        balance.counter_value.refresh_from_db()
        assert balance.counter_value.value == 5
        assert saved["facts"]["counterAward"] == {"name": "Marks", "amount": 5}

    def test_resume_cancel_and_start_again(
        self, ended_sequence, sequence, counter_action, client
    ):
        _, fighter, _ = ended_sequence
        url, _ = sequence
        action = counter_action[0]
        href = client.post(url, start_body(fighter, action)).json()["href"]
        draft = client.get(url, headers=self.accept).json()["props"]["records"][0]
        assert draft["status"] == "started"
        resumed = client.get(draft["href"], headers=self.accept).json()
        assert resumed["nextUrl"] == href
        page = client.get(href, headers=self.accept).json()["props"]
        body = {**page["values"], "target_step": "cancel"}
        saved = client.post(page["commandHref"], body).json()
        assert saved["facts"]["state"] == "cancelled"
        assert saved["facts"]["counterAward"] is None
        assert client.post(page["commandHref"], body).json()["replayed"]
        roster = client.get(url, headers=self.accept).json()["props"]
        assert roster["fighters"][0]["actions"][0]["available"]
        assert client.post(url, start_body(fighter, action)).json()["href"] != href

    def test_json_reads_and_writes_still_require_access(
        self, ended_sequence, sequence, counter_action, client
    ):
        _, fighter, _ = ended_sequence
        url, _ = sequence
        href = client.post(url, start_body(fighter, counter_action[0])).json()["href"]
        page = client.get(href, headers=self.accept).json()["props"]
        client.force_login(User.objects.create_user("bystander"))
        before = LedgerEvent.objects.count()
        assert client.get(url, headers=self.accept).status_code == 404
        assert client.get(href, headers=self.accept).status_code == 404
        assert client.post(page["commandHref"], page["values"]).status_code == 404
        assert LedgerEvent.objects.count() == before


class TestPostCycleStart:
    """Only a new draft can use its initial eligibility check."""

    def test_a_single_target_uses_one_roster_and_is_rechecked_before_rolling(
        self, ended_sequence, sequence, make_profile, client, player
    ):
        gang, leader, _ = ended_sequence
        url, _ = sequence
        profile = make_profile("Shivver")
        STANDARD_CONTENT["auguries"].create()
        profile.profile_type.statline_type = StatlineType.objects.get(
            name=MODEL_STATLINE
        )
        profile.profile_type.save()
        authoring.set_statline(profile, willpower="7")
        reader = hire(gang, profile, "Serra")
        rank = assign(Subtype.objects.get(name="Leader"), miniature=leader)
        give_xp(leader)
        action = Action.objects.get(name="Auguries")
        authoring.revise(
            action, name="Read the signs", warn_selected_fighter_action=True
        )

        def start():
            with (
                patch.object(card, "hydrate_rows", wraps=card.hydrate_rows) as hydrate,
                CaptureQueriesContext(connection) as queries,
            ):
                response = client.post(url, start_body(reader, action))
            assert response.status_code == 200, response.content
            assert hydrate.call_count == 1
            review = client.get(response.json()["href"]).context["action_props"]
            assert review["facts"]["stage"] == "review"
            record = ActionRecord.objects.get(
                action=action, state=ActionRecord.State.STARTED
            )
            assert record.review["target"]["restricted_fighter"] == str(leader.pk)
            return review, len(queries)

        review, count = start()
        cancel = client.get(review["facts"]["cancel_href"]).context["action_props"]
        assert client.post(cancel["commandHref"], cancel["values"]).status_code == 200
        for i in range(5):
            hire(gang, leader.membership.profile, f"Worker {i}")
        review, larger_count = start()
        assert larger_count <= count

        remove(rank, actor=player)
        refused = client.post(review["commandHref"], review["values"])
        assert refused.status_code == 422
        assert not LedgerEvent.objects.filter(
            gang=gang, kind=LedgerEvent.Kind.ROLLED
        ).exists()

    @pytest.mark.parametrize("replay", [True, False])
    def test_an_unselected_draft_needs_current_access_before_auto_selection(
        self, ended_sequence, sequence, player, client, replay
    ):
        gang, fighter, _ = ended_sequence
        url, cycle = sequence
        outcome = authoring.create_outcome(
            "Report back", operation=authoring.record_action()
        )
        action = authoring.create_action(
            "Scout",
            Action.Timing.POST_CYCLE,
            outcomes=[outcome],
            requires_ended_cycle=True,
        )
        grant = assign(action, miniature=fighter)
        key = uuid4()
        with operation(
            gang, actor=player, cycle_context=CycleContext.from_cycle(cycle)
        ) as op:
            draft = op.start_action(fighter, action, key)
        body = start_body(fighter, action)
        if replay:
            body["key"] = str(key)
            remove(grant)
            assert client.post(url, body).status_code == 422
            draft.refresh_from_db()
            assert draft.outcome_id is None
            assert client.post(url, start_body(fighter, action)).status_code == 422
        else:
            response = client.post(url, body)
            assert response.status_code == 200
            draft.refresh_from_db()
            assert draft.outcome_id == outcome.pk
            assert client.post(url, body).json() == response.json()
        assert ActionRecord.objects.filter(action=action).count() == 1

    def test_only_the_owner_and_arbitrator_can_open_the_first_decision(
        self, ended_sequence, sequence, client, owner
    ):
        _, fighter, _ = ended_sequence
        url, _ = sequence
        STANDARD_CONTENT["train-action"].create()
        action = Action.objects.get(name="Train")
        give_xp(fighter)
        with patch.object(card, "hydrate_rows", wraps=card.hydrate_rows) as hydrate:
            response = client.post(url, start_body(fighter, action))
        assert response.status_code == 200
        assert hydrate.call_count == 1
        href = response.json()["href"]
        assert client.get(href).status_code == 200
        client.force_login(owner)
        assert client.get(href).status_code == 200
        client.force_login(User.objects.create_user("other-arbitrator"))
        assert client.get(href).status_code == 404


@pytest.mark.parametrize(
    "mode,faces,active",
    [
        ("skip", [], False),
        ("record", [5], False),
        ("record", [6], True),
        ("roll", [], True),
    ],
)
def test_decisions_precede_fighter_actions(
    well,
    campaign,
    owner,
    player,
    counter_tracking,
    client,
    mode,
    faces,
    active,
    endpoint_result,
):
    from django.contrib.auth.models import Group

    testers = Group.objects.create(name="Gang actions")
    player.groups.add(testers)
    FeatureFlag.objects.filter(slug=GANG_ACTIONS).update(
        availability=Availability.ALLOWLIST, group=testers
    )
    gang, fighter, *_ = well
    client.force_login(player)
    cycle = _end_cycle(campaign, owner)
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk])

    def read():
        return client.get(url, HTTP_ACCEPT="application/json").json()["props"]

    page = read()
    assert not page["fighters"]
    (row,) = page["checks"]["pending"]
    assert row["fighter"] == fighter.name
    # The arbitrator can run the same sequence even outside the rollout.
    client.force_login(owner)
    arbitrator = read()
    assert not arbitrator["fighters"]
    (other,) = arbitrator["checks"]["pending"]
    assert other["revision"] == row["revision"]
    if mode != "roll":
        client.force_login(player)
    body = {
        "command": "decide",
        "key": row["key"],
        "revision": row["revision"],
        "mode": mode,
        "faces": json.dumps(faces),
    }
    assert client.post(url, dict(body, mode="record", faces="[7]")).status_code == 422
    with patch("n26.core.gang_actions.roll_faces", return_value=(6,)) as rolled:
        saved = endpoint_result(client.post(url, body))
        assert saved["resolved"] and saved["message"]
        assert saved["key"] == row["key"]
        assert client.post(url + "?recover=1", body).json() == saved
        assert rolled.call_count == int(mode == "roll")
    assert client.post(url, dict(body, key=uuid4())).status_code == 422
    assert CycleDecision.objects.filter(gang=gang, cycle=cycle).count() == 1
    assert not ActionRecord.objects.filter(gang=gang).exists()
    fighter.refresh_from_db()
    assert fighter.status == (Status.ACTIVE if active else Status.RECOVERY)
    refreshed = read()
    assert not refreshed["checks"]["pending"]
    assert len(refreshed["checks"]["resolved"]) == 1
    assert refreshed["fighters"]
    assert_reconciled(gang)


@pytest.fixture
def well(
    request, configured, campaign, player, gang_type, make_profile, post_cycle_flag
):
    gang = found_gang("Pool", gang_type, owner=player, budget=500)
    join_campaign(gang, campaign)
    FeatureFlag.objects.create(slug=GANG_ACTIONS, availability=Availability.EVERYONE)
    profile = make_profile("Worker")
    recovering = hire(gang, profile, "Rook")
    later = hire(gang, profile, "Echo")
    change = getattr(request, "param", "recover")
    action = create_from_draft(
        json.dumps(
            dict(
                name="Water supply",
                subject="gang",
                timing="before_post_cycle_actions",
                target="recovering",
                optional=True,
                dice="d6",
                minimum=6,
                change=change,
                amount=7 if change == "credits" else 0,
            )
        )
    )
    carrier = authoring.create_rule("Well")
    authoring.modifier(
        "Drink water",
        authoring.targets_gang(),
        authoring.ef_adds(action),
        attach_to=carrier,
    )
    source = assign(carrier, gang=gang)
    with operation(gang, actor=player) as op:
        op.set_status(recovering, Status.RECOVERY)
    return gang, recovering, later, action, source


def _end_cycle(campaign, owner):
    ended = cycles.start_campaign(campaign, owner)
    cycles.advance(campaign, owner, ended)
    return post_cycle.ended_cycle(post_cycle.endings(campaign).get())


@pytest.mark.django_db(transaction=True)
def test_closing_checks_lock_phase_payees_together_with_recovering_gangs(
    well, campaign, player, owner, gang_type, make_profile
):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import connections, transaction
    from django.utils import timezone

    from n26.core.models import Gang

    first, recovering, _, _, _ = well
    second = found_gang("Later", gang_type, owner=owner, budget=500)
    join_campaign(second, campaign)
    other = found_gang("Outside", gang_type, owner=owner, budget=500)
    with operation(first, actor=player) as op:
        op.set_status(recovering, Status.ACTIVE)
    fighter = hire(second, make_profile("Guard"), "River")
    with operation(second, actor=owner) as op:
        op.set_status(fighter, Status.RECOVERY)

    def available_for_transfer():
        try:
            with transaction.atomic():
                return set(
                    Gang.objects.filter(pk__in=[first.pk, second.pk, other.pk])
                    .select_for_update(skip_locked=True)
                    .values_list("pk", flat=True)
                )
        finally:
            connections.close_all()

    # A two-gang payment must not be able to take the first gang while
    # closure holds the second and still needs the first for phase credits.
    with transaction.atomic(), ThreadPoolExecutor(max_workers=1) as pool:
        cycle_decisions.capture(campaign, timezone.now())
        assert pool.submit(available_for_transfer).result(timeout=10) == {other.pk}


def test_later_injuries_cannot_reopen_an_ended_cycle(well, owner, player, campaign):
    gang, recovering, later, _, _ = well
    cycle = _end_cycle(campaign, owner)
    assert [item.fighter for item in cycle_decisions.opportunities(gang, cycle)] == [
        recovering
    ]

    # Both are now in Recovery, but neither injury belongs to that cycle.
    with operation(gang, actor=player) as op:
        op.set_status(later, Status.RECOVERY)
        op.set_status(recovering, Status.ACTIVE)
        op.set_status(recovering, Status.RECOVERY)
    assert not list(cycle_decisions.opportunities(gang, cycle))


@pytest.mark.parametrize("change", ["new_grant", "restored_source"])
def test_old_sources_cannot_introduce_new_checks_after_the_cycle(
    well, owner, player, campaign, change
):
    gang, _, _, action, source = well
    carrier = authoring.create_rule("Spring")
    assign(carrier, gang=gang)
    if change == "restored_source":
        remove(source)
    cycle = _end_cycle(campaign, owner)
    if change == "restored_source":
        with operation(gang, actor=player) as op:
            op.restore(source)
        expected = []
    else:
        authoring.modifier(
            "Another drink",
            authoring.targets_gang(),
            authoring.ef_adds(action),
            attach_to=carrier,
        )
        expected = [str(source.pk)]
    checks = cycle_decisions.opportunities(gang, cycle)
    assert [item.grant.source_id for item in checks] == expected
    assert_reconciled(gang)


@pytest.mark.parametrize("disabled", ["sequence", "tracking", "neither_allowed"])
def test_pending_checks_cannot_block_a_gang_with_no_access_to_the_sequence(
    well,
    campaign,
    owner,
    player,
    counter_tracking,
    post_cycle_flag,
    opened,
    client,
    disabled,
):
    gang, _, fighter, _, _ = well
    action = authoring.create_action(
        "Practise",
        "post_cycle",
        outcomes=[authoring.create_outcome("Practised", authoring.record_action())],
    )
    assign(action, miniature=fighter)
    cycle = _end_cycle(campaign, owner)
    assert list(cycle_decisions.opportunities(gang, cycle))
    flag = opened if disabled == "tracking" else post_cycle_flag
    flag.availability = (
        Availability.ALLOWLIST if disabled == "neither_allowed" else Availability.OFF
    )
    flag.save()
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk])
    for actor in (player, owner):
        client.force_login(actor)
        assert client.get(url).status_code == 404
    with operation(gang, actor=player) as op:
        assert op.start_action(fighter, action, uuid4()).action == action
    assert_reconciled(gang)


def test_a_check_that_only_the_arbitrator_can_resolve_still_precedes_actions(
    well, campaign, owner, player, post_cycle_flag, client
):
    from django.contrib.auth.models import Group

    gang, _, fighter, _, _ = well
    cycle = _end_cycle(campaign, owner)
    arbitrators = Group.objects.create(name="Arbitrators")
    owner.groups.add(arbitrators)
    post_cycle_flag.group = arbitrators
    post_cycle_flag.availability = Availability.ALLOWLIST
    post_cycle_flag.save()
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk])
    client.force_login(player)
    assert client.get(url).status_code == 404
    client.force_login(owner)
    assert client.get(url).status_code == 200
    assert cycle_decisions.action_hold(fighter, None)


@pytest.mark.parametrize("resume", [False, True])
def test_standalone_post_cycle_actions_cannot_bypass_pending_checks(
    well, campaign, owner, player, counter_tracking, resume
):
    gang, _, fighter, _, _ = well
    outcome = authoring.create_outcome("Practised", authoring.record_action())
    action = authoring.create_action("Practise", "post_cycle", outcomes=[outcome])
    assign(action, miniature=fighter)
    if resume:
        with operation(gang, actor=player) as op:
            draft = op.start_action(fighter, action, uuid4())
    cycle = _end_cycle(campaign, owner)
    with pytest.raises(Refusal, match="checks"), operation(gang, actor=player) as op:
        if resume:
            op.save_action_choices(draft, outcome=outcome, terms={})
        else:
            op.start_action(fighter, action, uuid4())
    (item,) = cycle_decisions.opportunities(gang, cycle)
    with operation(
        gang, actor=player, cycle_context=CycleContext.from_cycle(cycle)
    ) as op:
        cycle_decisions.decide(
            op, cycle, key=uuid4(), revision=item.revision, mode="skip", faces=[]
        )
    with operation(gang, actor=player) as op:
        assert op.start_action(fighter, action, uuid4()).action == action
    assert_reconciled(gang)


@pytest.mark.parametrize(
    "well,event,credits,status",
    [
        ("recover", LedgerEvent.Kind.STATUS_SET, 0, Status.ACTIVE),
        ("credits", LedgerEvent.Kind.INCOME, 42, Status.RECOVERY),
    ],
    indirect=["well"],
)
def test_destroying_a_campaign_keeps_the_gangs_completed_check_history(
    well, campaign, owner, player, event, credits, status
):
    gang, fighter, _, _, _ = well
    cycle = _end_cycle(campaign, owner)
    (item,) = cycle_decisions.opportunities(gang, cycle)
    before = gang.credits
    with operation(
        gang, actor=player, cycle_context=CycleContext.from_cycle(cycle)
    ) as op:
        decision = cycle_decisions.decide(
            op, cycle, key=uuid4(), revision=item.revision, mode="record", faces=[6]
        )
    events = LedgerEvent.objects.filter(gang=gang, batch=decision.batch)
    identifiers = set(events.values_list("pk", flat=True))
    assert set(events.values_list("kind", flat=True)) == {
        LedgerEvent.Kind.CYCLE_CHECK,
        event,
    }
    destroy_campaign(campaign)
    assert not CycleDecision.objects.filter(gang=gang).exists()
    assert set(events.filter(cycle=None).values_list("pk", flat=True)) == identifiers
    fighter.refresh_from_db()
    assert fighter.status == status
    gang.refresh_from_db()
    assert gang.credits == before + credits
    assert_reconciled(gang)


def test_expired_check_session_needs_sign_in_before_retry(
    well, campaign, owner, client
):
    gang, *_ = well
    cycle = _end_cycle(campaign, owner)
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk])
    assert client.get(url).status_code == 302
    response = client.post(url, {"command": "decide"})
    assert response.status_code == 401
    assert not CycleDecision.objects.filter(gang=gang).exists()


def test_a_refused_retry_prevents_a_delayed_check_from_applying(
    well, campaign, owner, player, client
):
    gang, fighter, _, _, source = well
    cycle = _end_cycle(campaign, owner)
    client.force_login(player)
    url = reverse("n26-post-cycle", args=[campaign.pk, gang.pk, cycle.pk])
    (check,) = client.get(url, HTTP_ACCEPT="application/json").json()["props"][
        "checks"
    ]["pending"]
    body = dict(
        command="decide",
        key=check["key"],
        revision=check["revision"],
        mode="record",
        faces="[6]",
    )
    remove(source)
    refused = client.post(url + "?recover=1", body)
    assert refused.status_code == 422
    assert refused.json()["terminal"] and refused.json()["key"] == check["key"]
    with operation(gang, actor=player) as op:
        op.restore(source)
    assert client.post(url, body).json() == refused.json()
    assert not CycleDecision.objects.filter(gang=gang).exists()
    fighter.refresh_from_db()
    assert fighter.status == Status.RECOVERY
    saved = client.post(url, dict(body, key=uuid4()))
    assert saved.status_code == 200
    assert_reconciled(gang)
