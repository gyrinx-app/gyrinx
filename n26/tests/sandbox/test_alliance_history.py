"""An open or late report keeps the alliance and attendance from battle day."""

import json
from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import alliance_permission, alliances, report_actions
from n26.core.campaigns import campaign_operation
from n26.core.operations import Refusal
from n26.core.post_battle import (
    apply_report,
    preview_report,
    start_correction,
    start_report,
)
from n26.flags import GANG_ACTIONS
from n26.library import alliance_setup
from n26.library import authoring as a
from n26.library.action_builder import create_from_draft
from n26.library.gang_action_content import builder_draft, builder_version
from n26.tests.sandbox.test_alliance_agreement import build_alliance, check, request_for
from n26.tests.sandbox.test_alliance_exit import _injury
from n26.tests.sandbox.test_alliance_report import apply, save

pytestmark = pytest.mark.django_db


@pytest.fixture
def charter(owner, gang_type, person_type, campaign_type):
    FeatureFlag.objects.create(slug=GANG_ACTIONS, availability=Availability.EVERYONE)
    deal = build_alliance(owner, gang_type, person_type, campaign_type, budget=1500)
    deal.levy = create_from_draft(
        json.dumps(
            {
                "subject": "gang",
                "name": "Harbour levy",
                "timing": "rewards",
                "condition": "won",
                "participantRole": str(deal.role.pk),
                "dice": "d3",
                "change": "pay",
                "amount": 5,
            }
        )
    )
    a.modifier(
        "Harbour dues",
        a.targets_gang_alone(),
        a.ef_adds(deal.levy),
        attach_to=deal.pick,
    )
    return deal


def form(deal):
    command = alliances.submit(
        deal.gang, deal.gang.owner, **request_for(deal, "form_and_hire")
    )
    assert len(command.agreement.snapshot["actions"]) == 1
    deal.gang.refresh_from_db()
    return command.agreement


def change_rate_and_reform(deal):
    owner = deal.gang.owner
    alliances.submit(deal.gang, owner, **request_for(deal, "break"))
    permission = alliance_permission.preview(deal.gang, owner)
    alliance_permission.grant(
        deal.gang, owner, request_key=uuid4(), revision=permission["revision"]
    )
    draft = builder_draft(deal.levy)
    draft["amount"] = 10
    create_from_draft(
        json.dumps(draft), editing=deal.levy, version=builder_version(deal.levy)
    )
    return form(deal)


def battle(deal):
    with campaign_operation(deal.campaign, actor=deal.gang.owner) as op:
        return op.record_battle(
            timezone.localdate(),
            [deal.gang],
            scenario="Docks",
            result="winners",
            winners=[deal.gang],
        )


def report_for(gang, battle=None, models=()):
    return start_report(
        gang,
        actor=gang.owner,
        battle=battle,
        request_key=uuid4(),
        payload={
            "participation_confirmed": True,
            "credit_lines": [
                {"id": str(uuid4()), "amount": "50", "reason": "Scenario"}
            ],
            "models": [{"id": str(model.pk), "participated": True} for model in models],
        },
    )


def choose_agreement(report, agreement):
    return save(
        report,
        report.draft | {"gang_actions": {"agreement": str(agreement.pk)}},
    )


def rolled(report, source, **fields):
    occurrence = next(
        row["id"]
        for row in report.gang_action_terms["items"]
        if row["source_id"] == str(source.pk)
    )
    return save(
        report,
        report.draft
        | {
            "gang_actions": {
                "result": "won",
                f"{occurrence}-mode": "record",
                f"{occurrence}-1": "3",
                **fields,
            }
        },
    )


def test_manual_wrap_up_reminders_follow_the_battle_agreement(charter, owner):
    rule = a.add_alliance_rule(
        charter.terms,
        "drawback",
        "Dock inspection",
        "Check whether any cargo was lost.",
        timing="wrap_up",
    )
    a.add_alliance_rule(
        charter.terms,
        "benefit",
        "Early warning",
        "Choose a lookout before the battle.",
        timing="pre_battle",
    )
    a.add_alliance_rule(
        charter.terms,
        "drawback",
        "Check the dues",
        "Review the levy.",
        timing="wrap_up",
        action=charter.levy,
    )
    original = form(charter)
    played = battle(charter)
    a.revise(rule, summary="Check for damaged cargo instead.")
    change_rate_and_reform(charter)
    report = choose_agreement(report_for(charter.gang, played), original)
    expected = [
        {"title": "Dock inspection", "summary": "Check whether any cargo was lost."}
    ]
    assert (
        preview_report(report, actor=owner).gang_actions["history"]["wrapUp"]
        == expected
    )
    revision = apply(report)
    assert revision.receipt["credits_total"] == 50
    correction = start_correction(report, actor=owner)
    assert (
        preview_report(correction, actor=owner).gang_actions["history"]["wrapUp"]
        == expected
    )

    unlinked = report_for(charter.gang)
    for choice in ("", "none"):
        draft = rolled(unlinked, original.source, agreement=choice)
        assert not preview_report(draft, actor=owner).gang_actions["history"]["wrapUp"]
        unlinked = draft


def test_a_late_linked_report_uses_the_original_levy_and_retired_participant(
    charter, owner
):
    original = form(charter)
    first, second = alliances.delegates(original)
    played = battle(charter)
    replacement = change_rate_and_reform(charter)
    report = report_for(charter.gang, played)
    options = preview_report(report, actor=owner).gang_actions["history"]["options"]
    assert [option["value"] for option in options] == [str(original.pk), "none"]
    report = choose_agreement(report, original)
    history = preview_report(report, actor=owner).gang_actions["history"]
    assert {option["value"] for option in history["members"]} == {
        str(first.pk),
        str(second.pk),
    }
    report = rolled(
        report,
        original.source,
        agreement=str(original.pk),
        **{f"member-{first.pk}": "yes"},
    )
    receipt = apply(report).receipt["gang_actions"]
    assert receipt["agreement"]["id"] == str(original.pk)
    (entry,) = receipt["results"]
    assert entry["source_id"] == str(original.source_id)
    assert entry["credits"] == -15
    assert entry["source_id"] != str(replacement.source_id)
    assert receipt["participants"] == [str(first.pk)]
    check(charter.gang, 785, 250)


@pytest.mark.parametrize("entered_after_break", [False, True])
def test_a_later_break_cannot_restore_attendance_after_a_departure(
    charter, owner, entered_after_break
):
    from n26.core import alliance_injury

    gang = charter.gang
    agreement = form(charter)
    first, second = alliances.delegates(agreement)
    review = alliance_injury.preview(gang, owner, first.pk)
    alliance_injury.apply(
        gang,
        owner,
        first.pk,
        request_key=uuid4(),
        revision=review["revision"],
        face=6,
        decision="decline",
    )
    played = None if entered_after_break else battle(charter)
    alliances.submit(gang, owner, **request_for(charter, "break"))

    report = choose_agreement(report_for(gang, played or battle(charter)), agreement)
    history = preview_report(report, actor=owner).gang_actions["history"]
    assert [member["value"] for member in history["members"]] == [str(second.pk)]
    report = rolled(
        report,
        agreement.source,
        agreement=str(agreement.pk),
        **{f"member-{first.pk}": "yes"},
    )
    assert apply(report).receipt["credits_total"] == 50
    check(gang, 1050, 0)


@pytest.mark.parametrize("already_open", [False, True])
@pytest.mark.parametrize("linked", [False, True])
def test_an_undone_replacement_cannot_trigger_the_levy_on_a_same_day_report(
    charter, owner, already_open, linked
):
    gang = charter.gang
    agreement = form(charter)
    first, second = alliances.delegates(agreement)
    loss = _injury(charter, first, "accept")
    replacement = loss.injury.successor
    played = battle(charter) if linked else None
    selection = {"agreement": str(agreement.pk)}
    if already_open:
        report = report_for(gang, played, [replacement])
        report = rolled(report, agreement.source, **selection)
        assert preview_report(report, actor=owner).credits_total == 35

    _injury(charter, first, face=4, correction=loss.request_key)
    if already_open:
        report.refresh_from_db()
    else:
        report = report_for(gang, played)
        report = rolled(
            report, agreement.source, **selection, **{f"member-{replacement.pk}": "yes"}
        )

    plan = preview_report(report, actor=owner)
    assert not plan.gang_actions["history"]["members"]
    receipt = apply(report).receipt
    assert receipt["credits_total"] == 50
    assert not receipt["gang_actions"]["participants"]
    members = receipt["gang_actions"]["agreement"]["members"]
    assert {member["id"] for member in members} == {str(first.pk), str(second.pk)}
    check(gang, 1300, 250)


@pytest.mark.parametrize("already_open", [False, True])
def test_declining_a_replacement_in_a_correction_keeps_the_original_departure(
    charter, owner, already_open
):
    gang = charter.gang
    agreement = form(charter)
    first, second = alliances.delegates(agreement)
    loss = _injury(charter, first, "accept")
    played = battle(charter)
    if already_open:
        report = report_for(gang, played, [loss.injury.successor])
    _injury(charter, first, "decline", correction=loss.request_key)
    if not already_open:
        report = report_for(gang, played)
    report = rolled(
        report,
        agreement.source,
        agreement=str(agreement.pk),
        **{f"member-{first.pk}": "yes"},
    )
    plan = preview_report(report, actor=owner)
    assert not plan.gang_actions["history"]["members"]
    receipt = apply(report).receipt
    assert receipt["credits_total"] == 50
    members = receipt["gang_actions"]["agreement"]["members"]
    assert [member["id"] for member in members] == [str(second.pk)]
    check(gang, 1300, 250)


@pytest.mark.parametrize("face,restored", [(2, False), (4, False), (4, True)])
@pytest.mark.parametrize("already_open", [False, True])
def test_a_correction_that_introduces_a_departure_keeps_earlier_attendance(
    charter, owner, face, restored, already_open
):
    gang = charter.gang
    agreement = form(charter)
    first = alliances.delegates(agreement).first()
    prior = _injury(charter, first, "accept").request_key if restored else None
    original = _injury(charter, first, face=face, correction=prior)
    played = battle(charter)
    if already_open:
        report = report_for(gang, played, [first])

    loss = _injury(charter, first, "accept", correction=original.request_key)
    later = battle(charter)
    _injury(charter, first, "decline", correction=loss.request_key)
    if not already_open:
        report = report_for(gang, played)
    attendance = {"agreement": str(agreement.pk), f"member-{first.pk}": "yes"}
    report = rolled(report, agreement.source, **attendance)
    history = preview_report(report, actor=owner).gang_actions["history"]
    assert [member["value"] for member in history["members"]] == [str(first.pk)]
    receipt = apply(report).receipt
    assert receipt["credits_total"] == 35
    assert receipt["gang_actions"]["participants"] == [str(first.pk)]

    after = rolled(report_for(gang, later), agreement.source, **attendance)
    assert apply(after).receipt["credits_total"] == 50
    check(gang, 1335, 250)


@pytest.mark.parametrize("linked", [False, True])
def test_a_battle_before_formation_on_the_same_day_earns_no_bounty(
    owner, gang_type, person_type, campaign_type, linked
):
    FeatureFlag.objects.create(slug=GANG_ACTIONS, availability=Availability.EVERYONE)
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    alliance_setup._action(deal.offer, deal.pick, "bounty")
    agreement = alliances.submit(
        deal.gang, owner, **request_for(deal, "form")
    ).agreement
    report = report_for(deal.gang, battle(deal) if linked else None)
    key = report.gang_action_terms["items"][0]["id"]
    answers = {
        "enemy": "yes",
        f"{key}-mode": "record",
        f"{key}-1": "2",
        f"{key}-2": "3",
    }
    report = save(report, report.draft | {"gang_actions": answers})
    preview = preview_report(report, actor=owner)
    assert preview.credits_total == 50
    assert not preview.valid
    assert [
        option["value"] for option in preview.gang_actions["history"]["options"]
    ] == [
        str(agreement.pk),
        "none",
    ]

    def confirm(report, value):
        return save(
            report, report.draft | {"gang_actions": answers | {"agreement": value}}
        )

    report = confirm(report, "none")
    first = apply(report)
    assert first.receipt["credits_total"] == 50
    assert not first.receipt["gang_actions"]["results"]
    check(deal.gang, 300, 250)

    correction = start_correction(report, actor=owner)
    assert (
        preview_report(correction, actor=owner).action_receipt["agreement"]["id"]
        == "none"
    )
    correction = confirm(correction, str(agreement.pk))
    assert apply(correction).receipt["credits_total"] == 100
    check(deal.gang, 350, 250)

    removed = confirm(start_correction(correction, actor=owner), "none")
    assert apply(removed).receipt["credits_total"] == 50
    check(deal.gang, 300, 250)


def test_a_battle_entered_after_dissolution_can_recall_the_original_agreement(
    charter, owner
):
    original = form(charter)
    first = alliances.delegates(original).first()
    alliances.submit(charter.gang, owner, **request_for(charter, "break"))
    report = report_for(charter.gang, battle(charter))
    plan = preview_report(report, actor=owner)
    assert not plan.valid
    assert [row["value"] for row in plan.gang_actions["history"]["options"]] == [
        str(original.pk),
        "none",
    ]
    report = rolled(
        report,
        original.source,
        agreement=str(original.pk),
        **{f"member-{first.pk}": "yes"},
    )
    receipt = apply(report).receipt
    assert receipt["credits_total"] == 35
    assert receipt["gang_actions"]["participants"] == [str(first.pk)]
    check(charter.gang, 1035, 0)


def test_a_same_day_unlinked_report_requires_confirmation_and_rejects_an_invented_agreement(
    charter, owner
):
    def alliance_at_battle(actions):
        rows = report_actions.summary(actions)
        return next(row["value"] for row in rows if row["id"] == "agreement")

    original = form(charter)
    latest = change_rate_and_reform(charter)
    report = report_for(charter.gang)
    plan = preview_report(report, actor=owner)
    assert not plan.valid
    assert alliance_at_battle(plan.action_receipt) == "Not confirmed"
    assert {opt["value"] for opt in plan.gang_actions["history"]["options"]} == {
        str(original.pk),
        str(latest.pk),
        "none",
    }
    report = rolled(report, latest.source, agreement="unrelated")
    assert not preview_report(report, actor=owner).valid
    selected = rolled(report, original.source, agreement="none")
    assert (
        alliance_at_battle(preview_report(selected, actor=owner).action_receipt)
        == "No Alliance"
    )
    revision = apply(selected)
    assert alliance_at_battle(revision.receipt["gang_actions"]) == "No Alliance"
    assert revision.receipt["credits_total"] == 50
    assert not revision.receipt["gang_actions"]["results"]
    check(charter.gang, 800, 250)


def test_an_alliance_selection_cannot_contradict_a_participating_delegate(
    charter, owner
):
    first = form(charter)
    next_deal = change_rate_and_reform(charter)
    member = alliances.delegates(next_deal).first()
    report = report_for(charter.gang, models=[member])
    for selection in ("none", str(first.pk)):
        report = rolled(report, first.source, agreement=selection)
        plan = preview_report(report, actor=owner)
        assert not plan.valid and "participation" in " ".join(plan.errors)
    report = rolled(report, next_deal.source, agreement=str(next_deal.pk))
    assert apply(report).receipt["credits_total"] == 20
    check(charter.gang, 770, 250)


def test_an_open_report_and_credit_only_correction_keep_participation_after_retirement(
    charter, owner
):
    current = form(charter)
    first = alliances.delegates(current).first()
    report = report_for(charter.gang, battle(charter), [first])
    report = rolled(report, current.source, agreement=str(current.pk))
    assert preview_report(report, actor=owner).credits_total == 35
    alliances.submit(charter.gang, owner, **request_for(charter, "break"))
    # Reopening the report after the break must re-read the gang's balance.
    report.refresh_from_db()
    applied = apply(report)
    assert applied.receipt["credits_total"] == 35
    assert applied.receipt["gang_actions"]["participants"] == [str(first.pk)]
    correction = start_correction(report, actor=owner)
    correction.draft["credit_lines"][0]["amount"] = "60"
    next_revision = apply(save(correction, correction.draft))
    assert next_revision.receipt["credits_change"] == 10
    assert next_revision.receipt["gang_actions"]["results"][0]["faces"] == [3]
    check(charter.gang, 1045, 0)


def test_a_retired_delegate_can_attend_without_gang_actions(charter, owner):
    current = form(charter)
    first = alliances.delegates(current).first()
    FeatureFlag.objects.filter(slug=GANG_ACTIONS).update(availability=Availability.OFF)
    report = report_for(charter.gang, battle(charter), [first])
    report = choose_agreement(report, current)
    assert report.gang_action_terms["attendanceOnly"]
    alliances.submit(charter.gang, owner, **request_for(charter, "break"))
    report.refresh_from_db()
    applied = apply(report)
    assert applied.receipt["credits_total"] == 50
    assert applied.receipt["gang_actions"]["participants"] == [str(first.pk)]
    assert applied.receipt["gang_actions"]["results"] == []
    correction = start_correction(report, actor=owner)
    correction.draft["credit_lines"][0]["amount"] = "60"
    revised = apply(save(correction, correction.draft))
    assert revised.receipt["credits_change"] == 10
    assert revised.receipt["gang_actions"]["participants"] == [str(first.pk)]


def test_an_agreement_covering_the_entire_day_needs_no_confirmation(charter, owner):
    agreement = form(charter)
    report = start_report(
        charter.gang,
        actor=owner,
        date=timezone.localdate(agreement.created) + timedelta(days=1),
        request_key=uuid4(),
    )
    plan = preview_report(report, actor=owner)
    assert not plan.gang_actions["history"]["options"]
    assert plan.action_receipt["agreement"]["id"] == str(agreement.pk)


def test_a_battle_recorded_before_the_alliance_cannot_charge_it(charter, owner):
    earlier = battle(charter)
    form(charter)
    report = report_for(charter.gang, earlier)
    assert not preview_report(report, actor=owner).gang_actions["items"]
    assert apply(report).receipt["credits_total"] == 50


def test_moving_a_battle_past_dissolution_drops_the_former_levy(charter, owner):
    current = form(charter)
    played = battle(charter)
    report = report_for(charter.gang, played, [alliances.delegates(current).first()])
    report = rolled(report, current.source, agreement=str(current.pk))
    initial = preview_report(report, actor=owner)
    assert initial.valid and initial.credits_total == 35
    alliances.submit(charter.gang, owner, **request_for(charter, "break"))
    with campaign_operation(charter.campaign, actor=owner) as op:
        op.edit_battle(
            played,
            scenario=played.scenario,
            date=played.date + timedelta(days=1),
            gangs=[charter.gang],
            result="winners",
            winners=[charter.gang],
            revision=played.revision,
        )
    report.refresh_from_db()
    updated = preview_report(report, actor=owner)
    assert not updated.gang_actions["items"]
    assert updated.gang_actions["history"] is None
    assert apply(report).receipt["credits_total"] == 50


def test_moving_the_linked_battle_to_an_earlier_day_invalidates_review(charter, owner):
    current = form(charter)
    played = battle(charter)
    report = report_for(charter.gang, played, [alliances.delegates(current).first()])
    report = rolled(report, current.source, agreement=str(current.pk))
    first = preview_report(report, actor=owner)
    assert first.valid and first.credits_total == 35
    day = played.date - timedelta(days=1)
    with campaign_operation(charter.campaign, actor=owner) as op:
        op.edit_battle(
            played,
            scenario=played.scenario,
            date=day,
            gangs=[charter.gang],
            result="winners",
            winners=[charter.gang],
            revision=played.revision,
        )
    with pytest.raises(Refusal, match="changed"):
        apply_report(
            report,
            actor=owner,
            generation=report.generation,
            revision=report.draft_revision,
            submission_key=uuid4(),
            review=first.review,
        )
    report.refresh_from_db()
    updated = preview_report(report, actor=owner)
    assert not updated.valid and "participation" in " ".join(updated.errors)
    assert not updated.gang_actions["items"]
    report.draft["models"][0]["participated"] = False
    assert apply(save(report, report.draft)).receipt["credits_total"] == 50


def _injure(report, fighter, *, band):
    owner = report.gang.owner
    model = next(
        model
        for model in preview_report(report, actor=owner).models
        if model.id == str(fighter.pk)
    )
    slot = next(
        slot for slot in model.effect_slots if slot.label == "Delegation Lasting Injury"
    )
    pick = next(option.value for option in slot.options if option.band == band)
    return save(
        report,
        report.draft
        | {
            "models": [
                {
                    "id": model.id,
                    "participated": False,
                    "effects": [
                        {
                            "id": str(uuid4()),
                            "slot": slot.key,
                            "pick": pick,
                            "choices": {},
                        }
                    ],
                }
            ],
            "delegation": {
                "first": model.id,
                "decision": "decline" if band == "6" else "",
            },
        },
    )


@pytest.mark.parametrize("actions,band", [(False, "6"), (True, "3-5"), (False, "1-2")])
def test_a_delegate_hired_later_that_day_cannot_be_injured_in_an_earlier_battle(
    owner, gang_type, person_type, campaign_type, actions, band
):
    if actions:
        FeatureFlag.objects.create(
            slug=GANG_ACTIONS, availability=Availability.EVERYONE
        )
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    agreement = alliances.submit(
        deal.gang, owner, **request_for(deal, "form")
    ).agreement
    deal.gang.refresh_from_db()
    earlier = battle(deal)
    alliances.submit(deal.gang, owner, **request_for(deal, "hire"))
    member = alliances.delegates(agreement).first()
    report = report_for(deal.gang, earlier)
    report = choose_agreement(report, agreement)
    report = _injure(report, member, band=band)
    assert bool(report.gang_action_terms.get("attendanceOnly")) is not actions
    plan = preview_report(report, actor=owner)
    assert not plan.valid and "not in the delegation" in " ".join(plan.errors)
    with pytest.raises(Refusal, match="not in the delegation"):
        apply_report(
            report,
            actor=owner,
            generation=report.generation,
            revision=report.draft_revision,
            submission_key=uuid4(),
            review=plan.review,
        )
    member.refresh_from_db()
    assert member.status == "active"
    assert not report.revisions.exists()
    check(deal.gang, 250, 250)

    # A same-day battle after intake can apply the same injury.
    later = report_for(deal.gang, battle(deal))
    later = choose_agreement(later, agreement)
    later = _injure(later, member, band=band)
    apply(later)
    member.refresh_from_db()
    assert member.status == {"1-2": "active", "3-5": "recovery", "6": "left"}[band]
    check(deal.gang, 300, 250)
