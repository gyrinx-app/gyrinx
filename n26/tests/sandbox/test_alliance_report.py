"""The normal post-battle editor records a Strong replacement or a final loss."""

from copy import deepcopy
from uuid import uuid4

import pytest
from django.urls import reverse

from n26.core import alliances
from n26.core.models import AllianceAgreement, AllianceInjury, Assignment, LedgerEvent
from n26.core.operations import Refusal
from n26.core.post_battle import (
    apply_report,
    preview_report,
    save_draft,
    start_correction,
    start_report,
)
from n26.core.status import Status
from n26.tests.sandbox.test_alliance_agreement import build_alliance, check, request_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def deal(owner, gang_type, person_type, campaign_type):
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    # Existing Allies content already grants the table from the profile.
    from n26.library import authoring as a
    from n26.library.models import Slot

    table = Slot.objects.get(name="Delegation Lasting Injury")
    a.modifier(
        "Imported table", a.targets_model(), a.ef_adds(table), attach_to=deal.profile
    )
    command = alliances.submit(deal.gang, owner, **request_for(deal, "form_and_hire"))
    deal.agreement = command.agreement
    deal.delegates = list(alliances.delegates(deal.agreement))
    assert len(deal.delegates) == 2
    return deal


def injury_report(deal, *, both=False):
    report = start_report(deal.gang, actor=deal.gang.owner, request_key=uuid4())
    plan = preview_report(report, actor=deal.gang.owner)
    models = {model.id: model for model in plan.models}
    payload = {
        "participation_confirmed": True,
        "models": [],
        "gang_actions": {"agreement": str(deal.agreement.pk)},
    }
    for i, fighter in enumerate(deal.delegates):
        model = models[str(fighter.pk)]
        assert len(model.effect_slots) == 1
        slot = next(
            s for s in model.effect_slots if s.label == "Delegation Lasting Injury"
        )
        picks = {o.band: o.value for o in slot.options}
        assert set(picks) == {"1-2", "3-5", "6"}
        if i == 0:
            deal.wound = picks["3-5"]
        effects = []
        if both or not i:
            effects.append(
                {
                    "id": str(uuid4()),
                    "slot": slot.key,
                    "pick": picks["6"],
                    "choices": {},
                }
            )
        payload["models"].append(
            {"id": model.id, "participated": True, "effects": effects}
        )
    return save(report, payload)


def save(report, payload):
    return save_draft(
        report,
        actor=report.gang.owner,
        generation=report.generation,
        revision=report.draft_revision,
        payload=payload,
    )


def decide(report, first, decision):
    return save(
        report,
        report.draft | {"delegation": {"first": str(first.pk), "decision": decision}},
    )


def apply(report):
    owner = report.gang.owner
    preview = preview_report(report, actor=owner)
    assert preview.valid, preview.errors
    args = dict(
        actor=owner,
        generation=report.generation,
        revision=report.draft_revision,
        review=preview.review,
        submission_key=uuid4(),
    )
    revision = apply_report(report, **args)
    assert apply_report(report, **args).pk == revision.pk
    return revision


def test_dead_cannot_bypass_the_delegation_injury_table(deal, owner):
    member = deal.delegates[0]
    report = start_report(
        deal.gang,
        actor=owner,
        request_key=uuid4(),
        payload={
            "participation_confirmed": True,
            "models": [
                {
                    "id": str(member.pk),
                    "participated": True,
                    "status": "dead",
                    "equipment": "lost",
                }
            ],
        },
    )
    plan = preview_report(report, actor=owner)
    assert not plan.valid
    model = next(item for item in plan.models if item.id == str(member.pk))
    assert (
        model.is_delegate
        and "Delegation Lasting Injury" in model.field_errors["status"][0]
    )
    member.refresh_from_db()
    assert member.status == Status.ACTIVE
    check(deal.gang, 250, 250)


def corrected_wound(report, deal, *, both=False):
    correction = start_correction(report, actor=deal.gang.owner)
    payload = deepcopy(correction.draft)
    assert {model["id"] for model in payload["models"]} == {
        str(fighter.pk) for fighter in deal.delegates
    }
    for model in payload["models"]:
        if both or model["id"] == str(deal.delegates[0].pk):
            model["effects"][0]["pick"] = deal.wound
    payload.pop("delegation", None)
    return save(correction, payload)


def test_correct_first_of_two_losses_requires_correcting_both(deal, owner):
    report = injury_report(deal, both=True)
    apply(decide(report, deal.delegates[0], "decline"))
    plan = preview_report(corrected_wound(report, deal), actor=owner)
    assert "Correct all delegation losses from this battle together." in plan.errors


def test_cannot_reopen_agreement_after_rejoining(deal, owner):
    from n26.core.operations import operation
    from n26.tests.sandbox.actions import join_campaign

    report = injury_report(deal, both=True)
    apply(decide(report, deal.delegates[0], "decline"))
    with operation(deal.gang, actor=owner) as op:
        op.leave_campaign()
    join_campaign(deal.gang, deal.campaign)
    plan = preview_report(corrected_wound(report, deal, both=True), actor=owner)
    assert "A later change to the alliance prevents this correction." in plan.errors


def test_replacement_requires_the_original_role_slot(deal, owner):
    from n26.core import alliance_injury
    from n26.library import authoring as a

    fighter = deal.delegates[0]
    quote = alliance_injury.preview(deal.gang, owner, fighter.pk)
    original = deal.offer.role_slot
    other = a.create_slot(
        "Other role",
        original.slot_type,
        original.picklist,
        hidden=True,
        allow_dismissal=False,
    )
    a.revise(deal.offer, role_slot=other)
    deal.offer.check_complete()
    with pytest.raises(Refusal, match="role"):
        alliance_injury.apply(
            deal.gang,
            owner,
            fighter.pk,
            revision=quote["revision"],
            request_key=uuid4(),
            face=6,
            decision="accept",
        )
    assert not deal.agreement.injuries.exists()
    check(deal.gang, 250, 250)


@pytest.mark.parametrize("report", [False, True])
def test_replacement_checks_only_the_original_ally(deal, owner, report):
    from django.core.exceptions import ValidationError

    from n26.core import alliance_injury
    from n26.library import authoring as a

    other = a.create_pickable("Neighbouring guild", deal.pick.slot_type)
    a.add_picklist_member(deal.slot.picklist, other)
    group = a.create_fighter_group("Neighbouring escort")
    a.add_fighter_group_line(group, deal.profile, quantity=1)
    a.put_live(group)
    a.put_live(a.create_alliance_terms(other, 100, group=group))
    a.stage(group)
    with pytest.raises(ValidationError):
        deal.offer.check_complete()

    fighter = deal.delegates[0]
    if report:
        apply(decide(injury_report(deal), fighter, "accept"))
    else:
        quote = alliance_injury.preview(deal.gang, owner, fighter.pk)
        alliance_injury.apply(
            deal.gang,
            owner,
            fighter.pk,
            revision=quote["revision"],
            request_key=uuid4(),
            face=6,
            decision="accept",
        )
    assert deal.agreement.injuries.get().successor is not None
    check(deal.gang, 250, 250)


@pytest.mark.parametrize(
    "withdrawal", ["deleted", "staged", "archived", "group-staged", "group-archived"]
)
def test_replacement_refuses_withdrawn_equipment(deal, owner, withdrawal):
    from n26.core.alliance_injury import apply as record
    from n26.core.alliance_injury import preview
    from n26.library import authoring as a

    fighter = deal.delegates[0]
    quote = preview(deal.gang, owner, fighter.pk)
    if withdrawal == "deleted":
        deal.profile.options.all().delete()
    elif withdrawal.startswith("group-"):
        group = a.create_option_group(deal.profile, "Starting weapon")
        for option in deal.weapons:
            a.revise(option, group=group)
        a.revise(group, **{withdrawal.removeprefix("group-"): True})
    else:
        a.revise(deal.weapons[0], **{withdrawal: True})
    with pytest.raises(Refusal, match="equipment"):
        record(
            deal.gang,
            owner,
            fighter.pk,
            revision=quote["revision"],
            request_key=uuid4(),
            face=6,
            decision="accept",
        )
    assert not deal.agreement.injuries.exists()
    check(deal.gang, 250, 250)


def test_cannot_reopen_agreement_after_campaign_end(deal, owner):
    from n26.core.campaigns import campaign_operation
    from n26.core.models import Campaign

    report = injury_report(deal, both=True)
    apply(decide(report, deal.delegates[0], "decline"))
    with campaign_operation(deal.campaign, actor=owner) as act:
        act.set_status(Campaign.Status.POST_CAMPAIGN)
    plan = preview_report(corrected_wound(report, deal, both=True), actor=owner)
    assert "A later change to the alliance prevents this correction." in plan.errors


def weapons(fighter):
    return list(
        Assignment.objects.filter(
            miniature_root=fighter, archived=False, weapon__isnull=False
        ).values_list("weapon_id", flat=True)
    )


@pytest.mark.parametrize("decision", ["accept", "decline"])
def test_replacement_is_an_explicit_choice_in_the_report_and_on_the_receipt(
    client,
    deal,
    owner,
    decision,
):
    report = injury_report(deal)
    first, second = deal.delegates
    original_kit = weapons(first)
    assert original_kit and original_kit != weapons(second)
    plan = preview_report(report, actor=owner)
    assert not plan.valid
    assert plan.delegation["first"] == str(first.pk)
    assert plan.delegation["replace"] and plan.delegation["decline"]
    assert plan.delegation["error"]
    check(deal.gang, 250, 250)
    assert not AllianceInjury.objects.exists()

    # The same command that records injuries carries the owner's decision.
    client.force_login(owner)
    post = {
        "generation": str(report.generation),
        "revision": report.draft_revision,
        "submission_key": str(uuid4()),
        "command_key": str(uuid4()),
        "intent": "check",
        "participation_confirmed": "on",
        "action_field": ["agreement"],
        "action-agreement": str(deal.agreement.pk),
        "delegation-first": str(first.pk),
        "delegation-decision": decision,
        "model_id": [str(first.pk), str(second.pk)],
    }
    for model in report.draft["models"]:
        prefix = f"model-{model['id']}"
        post[f"{prefix}-participated"] = "on"
        if model["effects"]:
            effect = model["effects"][0]
            post[f"{prefix}-effect"] = [effect["id"]]
            post[f"effect-{effect['id']}-pick"] = f"{effect['slot']}|{effect['pick']}"
    url = reverse("n26-post-battle-command", args=[report.pk])
    checked = client.post(url, post).json()["display"]
    assert not checked["errors"]
    assert checked["delegation"]["decision"] == decision
    assert checked["delegation"]["summary"]
    assert any(row["id"] == "delegation" for row in checked["preview"]["rows"])
    post.update(
        intent="apply",
        revision=checked["revision"],
        review=checked["review"],
        command_key=str(uuid4()),
    )
    result = client.post(url, post).json()
    assert result["nextUrl"] == client.post(url, post).json()["nextUrl"]
    revision = report.revisions.get()
    assert revision.inputs["delegation"]["decision"] == decision
    summary = revision.receipt["delegation"]["summary"]
    receipt = client.get(result["nextUrl"], HTTP_ACCEPT="application/json").json()
    assert any(
        row["id"] == "delegation" and row["value"] == summary
        for row in receipt["mission"]["actions"]
    )
    loss = AllianceInjury.objects.get(agreement=deal.agreement, fighter=first)
    assert loss.decision == decision
    assert loss.batch == revision.batch
    assert str(loss.occurrence) in revision.receipt["occurrences"]
    first.refresh_from_db()
    second.refresh_from_db()
    assert first.status == Status.LEFT
    assert second.status == Status.ACTIVE
    assert weapons(first) == original_kit
    if decision == "accept":
        assert loss.successor_id not in (None, first.pk, second.pk)
        assert weapons(loss.successor) == original_kit
        assert loss.successor.status == Status.ACTIVE
        assert alliances.delegates(deal.agreement).count() == 2
    else:
        assert loss.successor_id is None
        assert list(alliances.delegates(deal.agreement)) == [second]
    check(deal.gang, 250, 250)

    correction = corrected_wound(report, deal)
    assert len(preview_report(correction, actor=owner).models) == 2
    restored = apply(correction)
    loss.refresh_from_db()
    assert loss.reversed_by == restored.batch
    first.refresh_from_db()
    assert first.status == Status.RECOVERY and weapons(first) == original_kit
    assert list(alliances.delegates(deal.agreement)) == [first, second]
    assert not deal.agreement.injuries.filter(
        reversed_by=None, decision__in=["accept", "decline"]
    ).exists()
    assert report.revisions.count() == 2
    revision.refresh_from_db()
    assert revision.receipt["delegation"]["summary"] == summary
    check(deal.gang, 250, 250)


def test_simultaneous_losses_require_order_and_refusing_a_replacement_ends_the_alliance_without_payment(
    deal, owner
):
    report = injury_report(deal, both=True)
    first, second = deal.delegates
    plan = preview_report(report, actor=owner)
    assert not plan.valid
    assert {option["value"] for option in plan.delegation["options"]} == {
        str(first.pk),
        str(second.pk),
    }
    assert not plan.delegation["first"]
    revision = apply(decide(report, second, "decline"))
    assert deal.agreement.injuries.get(fighter=second).decision == "decline"
    assert not deal.agreement.injuries.get(fighter=first).decision
    deal.agreement.refresh_from_db()
    assert deal.agreement.ended == AllianceAgreement.End.LOSS
    assert not alliances.delegates(deal.agreement).exists()
    assert not Assignment.objects.filter(
        gang=deal.gang, pickable=deal.relic, archived=False
    ).exists()
    assert not revision.ledger_events.exclude(credits_delta=0).exists()
    check(deal.gang, 250, 0)

    restored = apply(corrected_wound(report, deal, both=True))
    deal.agreement.refresh_from_db()
    assert not deal.agreement.ended
    assert deal.agreement.injuries.filter(reversed_by=restored.batch).count() == 2
    assert list(
        alliances.delegates(deal.agreement).values_list("status", flat=True)
    ) == [Status.RECOVERY, Status.RECOVERY]
    assert Assignment.objects.filter(
        gang=deal.gang, pickable=deal.relic, archived=False
    ).exists()
    check(deal.gang, 250, 250)


def test_credit_correction_keeps_the_successor_but_later_participation_blocks_erasing_them(
    deal, owner
):
    report = injury_report(deal)
    first, _ = deal.delegates
    apply(decide(report, first, "accept"))
    loss = AllianceInjury.objects.get(agreement=deal.agreement)
    correction = start_correction(report, actor=owner)
    assert len(preview_report(correction, actor=owner).models) == 2
    correction = save(
        correction,
        correction.draft
        | {
            "credit_lines": [{"id": str(uuid4()), "amount": "12", "reason": "Scenario"}]
        },
    )
    apply(correction)
    assert (
        AllianceInjury.objects.get(agreement=deal.agreement).successor == loss.successor
    )
    check(deal.gang, 262, 250)

    later = start_report(
        deal.gang,
        actor=owner,
        request_key=uuid4(),
        payload={
            "participation_confirmed": True,
            "models": [{"id": str(loss.successor_id), "participated": True}],
            "gang_actions": {"agreement": str(deal.agreement.pk)},
        },
    )
    apply(later)
    blocked = corrected_wound(report, deal)
    count = LedgerEvent.objects.filter(gang=deal.gang).count()
    with pytest.raises(Refusal):
        apply_report(
            blocked,
            actor=owner,
            generation=blocked.generation,
            revision=blocked.draft_revision,
            submission_key=uuid4(),
            review=preview_report(blocked, actor=owner).review,
        )
    assert count == LedgerEvent.objects.filter(gang=deal.gang).count()
    assert report.revisions.count() == 2
    check(deal.gang, 262, 250)
