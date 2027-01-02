"""Report edits, rolls and corrections share the host's permission and ledger checks."""

import json
from copy import deepcopy
from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.campaigns import campaign_operation
from n26.core.models import ActionRecord, LedgerEvent
from n26.core.operations import HireRole, Refusal, operation
from n26.core.post_battle import (
    apply_report,
    preview_report,
    save_draft,
    start_correction,
    start_report,
)
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import ALLIANCES
from n26.library import authoring as a
from n26.library.action_builder import create_from_draft
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import (
    assign,
    found_campaign,
    found_gang,
    hire,
    join_campaign,
    remove,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def enabled():
    return FeatureFlag.objects.create(
        slug=ALLIANCES, availability=Availability.EVERYONE
    )


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("The Guard", gang_type, owner=owner, budget=500)


@pytest.fixture
@library_setup
def role(default_pack):
    kind = a.create_slot_type("Recruitment role")
    pick = a.create_pickable("Escort", kind)
    a.hire_policy(pick)
    choices = a.create_picklist("Roles", kind, members=[pick])
    slot = a.create_slot("Role", kind, choices, hidden=True, allow_dismissal=False)
    return HireRole(slot, pick)


@pytest.fixture
def escort(gang, role, person_type):
    profile = a.create_profile("Guard", person_type, gang.gang_type)
    with operation(gang, actor=gang.owner) as op:
        return op.hire(profile, "Ash", paid=0, role=role)


def grant(gang, **changes):
    draft = {
        "name": "Harbour levy",
        "subject": "gang",
        "timing": "rewards",
        "condition": "won",
        "change": "pay",
        "dice": "d3",
        "amount": 5,
        **changes,
    }
    action = create_from_draft(json.dumps(draft))
    carrier = a.create_rule(f"Source for {action.name}")
    a.modifier(
        f"Grant {action.name}", a.targets_gang(), a.ef_adds(action), attach_to=carrier
    )
    return assign(carrier, gang=gang)


def start(gang, *models, battle=None):
    return start_report(
        gang,
        actor=gang.owner,
        request_key=uuid4(),
        battle=battle,
        payload={
            "participation_confirmed": True,
            "models": [{"id": str(model.pk), "participated": True} for model in models],
            "credit_lines": [{"id": str(uuid4()), "amount": "8", "reason": "Scenario"}],
        },
    )


def save(report, *, fields=None, gross=None, attending=True):
    payload = deepcopy(report.draft)
    if fields is not None:
        payload["gang_actions"] = fields
    if gross is not None:
        payload["credit_lines"][0]["amount"] = str(gross)
    if not attending:
        payload["models"][0]["participated"] = False
    return save_draft(
        report,
        actor=report.gang.owner,
        generation=report.generation,
        revision=report.draft_revision,
        payload=payload,
    )


def apply(report, *, review=None, key=None):
    owner = report.gang.owner
    plan = preview_report(report, actor=owner)
    assert plan.valid, plan.errors
    return apply_report(
        report,
        actor=owner,
        generation=report.generation,
        revision=report.draft_revision,
        review=review or plan.review,
        submission_key=key or uuid4(),
    )


def assert_balance(gang, expected):
    gang.refresh_from_db()
    assert gang.credits == expected
    assert_reconciled(gang)


def answers(report, result="won", face="3"):
    fields = {"result": result}
    for item in report.gang_action_terms["items"]:
        fields[f"{item['id']}-mode"] = "record"
        fields[f"{item['id']}-1"] = face
    return fields


def post_data(report, intent, fields):
    return {
        "intent": intent,
        "generation": str(report.generation),
        "revision": report.draft_revision,
        "submission_key": str(uuid4()),
        "command_key": str(uuid4()),
        "participation_confirmed": "on",
        "action_field": list(fields),
        **{f"action-{key}": value for key, value in fields.items()},
    }


def test_legacy_report_stays_unchanged_after_rollout(gang, enabled):
    grant(gang)
    enabled.delete()
    report = start(gang)
    assert report.gang_action_terms is None
    FeatureFlag.objects.create(slug=ALLIANCES, availability=Availability.EVERYONE)
    revision = apply(save(report, fields={"result": "won"}))
    assert revision.receipt["credits_total"] == 8
    assert "gang_actions" not in revision.receipt
    assert "gang_actions" not in revision.inputs


@pytest.mark.usefixtures("enabled")
class TestReportActions:
    def test_penance_draw_excludes_participating_vehicles(
        self, gang, escort, owner, vehicle_type, role
    ):
        rig = hire(gang, a.create_profile("Rig", vehicle_type, gang.gang_type), "Truck")
        grant(
            gang,
            name="Penance",
            condition="lost",
            timing="wrap_up",
            dice="",
            amount=0,
            participantRole=str(role.pick.pk),
            change="recovery",
            target="participant",
        )
        report = start(gang, escort, rig)
        key = report.gang_action_terms["items"][0]["id"]
        report = save(report, fields={"result": "lost", f"{key}-target": str(rig.pk)})
        plan = preview_report(report, actor=owner)
        assert [row["value"] for row in plan.gang_actions["items"][0]["targets"]] == [
            str(escort.pk)
        ]
        assert not plan.valid

    def test_levy_and_correction_are_separate_capped_entries_on_one_occurrence(
        self, gang, escort, role, owner, enabled
    ):
        source = grant(gang, participantRole=str(role.pick.pk))
        report = start(gang, escort)
        report = save(report, fields=answers(report))
        shown = preview_report(report, actor=owner)
        assert shown.credits_after == gang.credits
        assert shown.credits_total == 0
        key = uuid4()
        first = apply(report, key=key)
        assert (
            apply_report(
                report,
                actor=owner,
                generation=report.generation,
                revision=report.draft_revision,
                submission_key=key,
                review="ignored",
            ).pk
            == first.pk
        )
        assert sorted(
            first.ledger_events.filter(kind=LedgerEvent.Kind.INCOME).values_list(
                "credits_delta", flat=True
            )
        ) == [-8, 8]
        (entry,) = first.receipt["gang_actions"]["results"]
        assert (entry["due"], entry["credits"], entry["delta"]) == (15, -8, -8)
        assert entry["source_id"] == str(source.pk)
        assert entry["method"] == "record"
        assert len(entry["event_ids"]) == 1
        assert first.receipt["gang_actions"]["participants"] == [str(escort.pk)]
        enabled.delete()
        remove(source)
        correction = start_correction(report, actor=owner)
        next_report = save(correction, gross=20)
        next_plan = preview_report(next_report, actor=owner)
        assert next_plan.credits_change == next_plan.credits_total == 5
        second = apply(next_report)
        (changed,) = second.receipt["gang_actions"]["results"]
        assert changed["id"] == entry["id"]
        assert changed["faces"] == [3]
        assert (changed["due"], changed["credits"], changed["delta"]) == (15, -15, -7)
        assert sorted(
            second.ledger_events.filter(kind=LedgerEvent.Kind.INCOME).values_list(
                "credits_delta", flat=True
            )
        ) == [-12, 7]
        assert (
            second.ledger_events.filter(post_battle_occurrence=entry["id"]).count() == 1
        )
        assert not ActionRecord.objects.exists()
        assert_balance(gang, 505)

    @pytest.mark.parametrize(
        "result,attending",
        [
            ("draw", True),
            ("unknown", True),
            ("lost", True),
            ("won", False),
        ],
    )
    def test_levy_only_with_participating_role_and_win(
        self, gang, role, escort, result, attending
    ):
        grant(gang, participantRole=str(role.pick.pk))
        report = start(gang, escort)
        revision = apply(save(report, fields={"result": result}, attending=attending))
        assert revision.receipt["credits_total"] == 8
        (entry,) = revision.receipt["gang_actions"]["results"]
        assert not entry["applies"] and not entry["event_ids"]
        assert_balance(gang, 508)

    def test_multiple_levies_share_gross_and_zero_gross_preserves_faces(
        self, gang, owner
    ):
        grant(gang)
        grant(gang, name="Toll")
        report = start(gang)
        revision = apply(save(report, fields=answers(report)))
        assert revision.receipt["credits_total"] == 0
        assert [
            entry["credits"] for entry in revision.receipt["gang_actions"]["results"]
        ] == [-8, 0]
        correction = start_correction(report, actor=owner)
        corrected = apply(save(correction, gross=0))
        assert corrected.receipt["credits_change"] == 0
        assert [
            entry["faces"] for entry in corrected.receipt["gang_actions"]["results"]
        ] == [[3], [3]]
        assert_balance(gang, 500)

    def test_tampering_a_face_or_generated_proof_cannot_apply(self, gang, owner):
        grant(gang)
        report = start(gang)
        occurrence = report.gang_action_terms["items"][0]["id"]
        report = save(report, fields=answers(report, face="4"))
        assert not preview_report(report, actor=owner).valid
        report = save(
            report,
            fields={
                **answers(report),
                f"{occurrence}-mode": "roll",
                f"{occurrence}-proof": "copied",
            },
        )
        assert not preview_report(report, actor=owner).valid
        report = save(report, fields=answers(report))
        review = preview_report(report, actor=owner).review
        with pytest.raises(Refusal, match="changed"):
            apply(save(report, fields=answers(report, face="2")), review=review)
        assert not report.revisions.exists()

    def test_bounty_requires_enemy_fact_and_both_d3_faces(self, gang, owner):
        grant(
            gang,
            name="Bounty",
            dice="2d3",
            condition="enemy_leader_out",
            amount=10,
            change="credits",
        )
        report = start(gang)
        assert not preview_report(report, actor=owner).valid
        occurrence = report.gang_action_terms["items"][0]["id"]
        fields = {**answers(report), "enemy": "yes"}
        report = save(report, fields=fields)
        assert not preview_report(report, actor=owner).valid
        fields[f"{occurrence}-2"] = "2"
        revision = apply(save(report, fields=fields))
        assert revision.receipt["credits_total"] == 58
        assert revision.receipt["gang_actions"]["results"][0]["faces"] == [3, 2]
        assert_balance(gang, 558)

    def test_the_arbitrator_captures_the_gang_owners_actions(
        self, gang, campaign_type, enabled
    ):
        from django.contrib.auth.models import Group

        enabled.group = Group.objects.create(name="Gang actions")
        enabled.group.user_set.add(gang.owner)
        enabled.availability = Availability.ALLOWLIST
        enabled.save()
        arbitrator = User.objects.create_user("arbitrator")
        campaign = found_campaign("Docks", campaign_type, owner=arbitrator)
        join_campaign(gang, campaign)
        with campaign_operation(campaign, actor=arbitrator) as op:
            battle = op.record_battle(
                date(2026, 8, 3), [gang], scenario="Stand-off", result="draw"
            )
        grant(gang)
        report = start_report(
            gang, actor=arbitrator, battle=battle, request_key=uuid4()
        )
        assert len(report.gang_action_terms["items"]) == 1

    def test_campaign_result_overrules_posted_value(self, gang, owner, campaign_type):
        campaign = found_campaign("Docks", campaign_type, owner=owner, budget=500)
        join_campaign(gang, campaign)
        with campaign_operation(campaign, actor=owner) as op:
            battle = op.record_battle(
                date(2026, 8, 3), [gang], scenario="Stand-off", result="draw"
            )
        grant(gang)
        report = start(gang, battle=battle)
        assert preview_report(report, actor=owner).gang_actions["resultLocked"]
        revision = apply(save(report, fields=answers(report)))
        assert revision.receipt["gang_actions"]["result"] == "draw"
        assert revision.receipt["credits_total"] == 8

    def test_lost_roll_response_replays_exact_faces_and_allows_a_manual_note(
        self, gang, client, owner
    ):
        report = start(gang)
        url = reverse("n26-post-battle-command", args=[report.pk])
        data = post_data(
            report,
            "report-roll:other",
            {
                "other-rule": "Crew ruling",
                "other-count": "2",
                "other-sides": "8",
                "other-note": "Keep the higher die.",
            },
        )
        client.force_login(User.objects.create_user("other-player"))
        assert client.post(url, data).status_code == 404
        client.force_login(owner)
        first = client.post(url, data).json()
        second = client.post(url, data).json()
        assert first["acknowledged"] == second["acknowledged"]
        assert (
            first["display"]["gangActions"]["otherSummary"]
            == second["display"]["gangActions"]["otherSummary"]
        )
        report.refresh_from_db()
        assert report.draft_revision == 1
        revision = apply(report)
        other = revision.receipt["gang_actions"]["other"]
        assert other["method"] == "roll" and len(other["faces"]) == 2
        assert all(1 <= face <= 8 for face in other["faces"])
        assert other["note"] == "Keep the higher die."
        assert revision.receipt["credits_change"] == 0
        assert not revision.ledger_events.filter(kind=LedgerEvent.Kind.INCOME).exists()
        assert_balance(gang, 500)

    @pytest.mark.parametrize(
        "fields",
        [
            {"other-note": "Settled at the table."},
            {
                "other-mode": "record",
                "other-count": "2",
                "other-sides": "10",
                "other-1": "10",
                "other-2": "1",
            },
        ],
    )
    def test_other_result_is_historical_only(self, gang, fields):
        report = start(gang)
        revision = apply(save(report, fields={"other-rule": "Ruling", **fields}))
        result = revision.receipt["gang_actions"]["other"]
        assert result["name"] == "Ruling"
        assert result["faces"] == ([10, 1] if "other-mode" in fields else [])
        assert revision.receipt["credits_total"] == 8

    def test_a_reversed_loss_restores_the_drawn_fighter_and_cancels_the_reminder(
        self,
        gang,
        owner,
        escort,
    ):
        grant(
            gang,
            name="Penance",
            dice="",
            condition="lost",
            timing="wrap_up",
            change="recovery",
            target="participant",
            amount=0,
        )
        grant(
            gang,
            name="Review",
            dice="",
            condition="lost",
            timing="wrap_up",
            change="reminder",
            amount=0,
        )
        report = start(gang, escort)
        item = next(
            row
            for row in report.gang_action_terms["items"]
            if row["definition"]["name"] == "Penance"
        )
        report = save(
            report, fields={"result": "lost", f"{item['id']}-target": str(escort.pk)}
        )
        first = apply(report)
        escort.refresh_from_db()
        assert escort.status == Status.RECOVERY
        assert any(
            row.get("reminder") for row in first.receipt["gang_actions"]["results"]
        )
        unchanged = apply(save(start_correction(report, actor=owner), gross=12))
        assert not unchanged.ledger_events.filter(
            kind=LedgerEvent.Kind.STATUS_SET
        ).exists()
        corrected = apply(
            save(start_correction(report, actor=owner), fields={"result": "draw"})
        )
        escort.refresh_from_db()
        assert escort.status == Status.ACTIVE
        assert not any(
            row.get("reminder") for row in corrected.receipt["gang_actions"]["results"]
        )
        assert_balance(gang, 512)

    def test_server_roll_survives_http_retry_and_reviewed_receipt(
        self, client, gang, owner
    ):
        grant(gang)
        client.force_login(owner)
        report = start(gang)
        url = reverse("n26-post-battle-command", args=[report.pk])
        key = report.gang_action_terms["items"][0]["id"]
        line = report.draft["credit_lines"][0]["id"]
        credits = {
            "credit_line": [line],
            f"credit-{line}-amount": "8",
            f"credit-{line}-reason": "Scenario",
        }
        data = {**post_data(report, f"report-roll:{key}", {"result": "won"}), **credits}
        rolled = client.post(url, data).json()
        assert rolled["acknowledged"] == client.post(url, data).json()["acknowledged"]
        display = rolled["display"]
        fields = display["gangActions"]["fields"]
        assert fields[f"{key}-mode"] == "roll" and fields[f"{key}-proof"]
        face = int(fields[f"{key}-1"])
        assert 1 <= face <= 3
        report.refresh_from_db()
        data = {
            **post_data(report, "apply", fields),
            **credits,
            "review": display["review"],
        }
        applied = client.post(url, data).json()
        assert applied["nextUrl"] == client.post(url, data).json()["nextUrl"]
        assert report.revisions.count() == 1
        receipt = client.get(applied["nextUrl"], HTTP_ACCEPT="application/json").json()
        rows = {r["id"]: r["value"] for r in receipt["mission"]["actions"]}
        assert rows["gross"] == "+8¢"
        assert (
            rows[key]
            == f"Gyrinx · {face} · −{min(8, face * 5)}¢ paid of {face * 5}¢ due"
        )
        assert_balance(gang, 508 - min(8, face * 5))

    def test_swapping_two_draws_replays_the_pools_and_keeps_both_fighters_in_recovery(
        self, gang, owner, escort, person_type
    ):
        guard = hire(
            gang, a.create_profile("Sentry", person_type, gang.gang_type), "Kit"
        )
        for name in ("Penance", "Duty"):
            grant(
                gang,
                name=name,
                dice="",
                condition="lost",
                timing="wrap_up",
                change="recovery",
                target="participant",
                amount=0,
            )
        report = start(gang, escort, guard)
        first, second = [
            f"{item['id']}-target" for item in report.gang_action_terms["items"]
        ]
        ash, kit = str(escort.pk), str(guard.pk)
        fields = {"result": "lost", first: ash, second: kit}
        apply(save(report, fields=fields))

        correction = start_correction(report, actor=owner)
        fields[first] = kit
        correction = save(correction, fields=fields)
        plan = preview_report(correction, actor=owner)
        early, late = plan.gang_actions["items"]
        assert {option["value"] for option in early["targets"]} == {ash, kit}
        assert [option["value"] for option in late["targets"]] == [ash]
        assert late["error"] and not plan.valid

        fields[second] = ash
        swapped = apply(save(correction, fields=fields))
        results = swapped.receipt["gang_actions"]["results"]
        assert [entry["target"] for entry in results] == [kit, ash]
        assert not swapped.ledger_events.filter(
            kind=LedgerEvent.Kind.STATUS_SET
        ).exists()
        escort.refresh_from_db()
        guard.refresh_from_db()
        assert escort.status == guard.status == Status.RECOVERY

        apply(save(start_correction(report, actor=owner), fields={"result": "draw"}))
        escort.refresh_from_db()
        guard.refresh_from_db()
        assert escort.status == guard.status == Status.ACTIVE
        assert_balance(gang, 508)

    def test_turning_a_failed_roll_into_a_success_cannot_restore_a_dead_fighter(
        self, owner, escort, gang
    ):
        grant(
            gang,
            name="Penance",
            dice="d6",
            minimum=4,
            condition="lost",
            timing="wrap_up",
            change="recovery",
            target="participant",
            amount=0,
        )
        report = start(gang, escort)
        key = report.gang_action_terms["items"][0]["id"]
        fields = answers(report, "lost", "2") | {f"{key}-target": str(escort.pk)}
        apply(save(report, fields=fields))
        with operation(gang, actor=owner) as op:
            op.set_status(escort, Status.DEAD, note="A later battle")
        correction = start_correction(report, actor=owner)
        assert preview_report(correction, actor=owner).valid
        corrected = save(correction, fields=fields | {f"{key}-1": "6"})
        plan = preview_report(corrected, actor=owner)
        assert not plan.valid and any(
            "status has changed" in message for message in plan.errors
        )
        assert_balance(gang, 508)

    def test_later_status_change_cannot_be_reversed_by_a_correction(
        self, owner, escort, gang
    ):
        grant(
            gang,
            name="Penance",
            dice="",
            condition="lost",
            timing="wrap_up",
            change="recovery",
            target="participant",
            amount=0,
        )
        report = start(gang, escort)
        item = report.gang_action_terms["items"][0]
        apply(
            save(
                report,
                fields={"result": "lost", f"{item['id']}-target": str(escort.pk)},
            )
        )
        with operation(gang, actor=owner) as op:
            op.set_status(escort, Status.ACTIVE, note="Recovered")
            op.set_status(escort, Status.RECOVERY, note="A later battle")
        correction = save(
            start_correction(report, actor=owner), fields={"result": "draw"}
        )
        plan = preview_report(correction, actor=owner)
        assert not plan.valid and any(
            "status has changed" in message for message in plan.errors
        )
        assert_balance(gang, 508)
