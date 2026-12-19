"""A player resolves earned advancements through the whole browser flow."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import (
    ActionAllowance,
    ActionRecord,
    Assignment,
    LedgerEvent,
    SkillSelection,
)
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.library import authoring as a
from n26.library.models import Dice, Skill
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import found_gang, hire
from n26.tests.sandbox.test_action_client import post_action
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
@library_setup
def advancement(default_pack, gang_type, make_profile, make_statline, counter_tracking):
    owner = User.objects.create_user("advancement-player")
    gang = found_gang("The Climbers", gang_type, owner=owner, budget=1000)
    profile = make_profile("Prospect", price=100)
    make_statline(profile)

    agility = a.create_category("Skills", "Agility", position=0)
    brawn = a.create_category("Skills", "Brawn", position=1)
    skills = {
        "owned": a.create_skill("Catfall", category=agility, position=1),
        "primary": a.create_skill("Dodge", category=agility, position=2),
        "secondary": a.create_skill("Bull Charge", category=brawn, position=1),
    }
    catalogue = a.create_collection("Skills", contains=[Skill])
    primary = a.section_of(catalogue, "Primary", 0)
    secondary = a.section_of(catalogue, "Secondary", 1)
    a.section_of(catalogue, "Other", 2, is_default=True)
    for category, section in ((agility, primary), (brawn, secondary)):
        a.modifier(
            f"Prospect: {category} is {section}",
            a.targets_model(),
            a.ef_places(category, section),
            attach_to=profile,
        )

    kind = a.create_slot_type("Advancement")
    results = {}
    for position, (key, label, section, mode) in enumerate(
        (
            ("primary", "Select Primary skill", primary, "select"),
            ("secondary", "Select Secondary skill", secondary, "select"),
            ("any", "Select any skill", None, "select"),
            ("random", "Random Primary skill", primary, "random"),
        )
    ):
        results[key] = a.create_pickable(
            label,
            kind,
            rating_contribution=5 + position,
            effects=[
                (
                    a.targets_model(),
                    a.ef_offers_choice(
                        Skill,
                        from_section=section,
                        label=label,
                        mode=mode,
                    ),
                )
            ],
        )
    table = a.create_picklist(
        "Prospect advancement results", kind, dice="2d6", roll_selects="threshold"
    )
    for position, result in enumerate(results.values()):
        a.add_picklist_member(table, result, position=position, roll_low=2 + position)
    slot = a.create_slot("Prospect advancement", kind, table)
    outcome = a.create_outcome("Advancement", a.resolve_advancement(slot))
    xp = a.create_counter("XP")
    ranks = a.create_rank_table("Prospect ranks", xp, thresholds=[4])
    action = a.create_action(
        "Advance",
        "post_cycle",
        outcomes=[outcome],
        allowance_rule=a.rank_allowance_rule(xp),
    )
    fighter = hire(gang, profile, "Kara")
    with operation(gang, actor=owner) as op:
        op.assign(action, miniature=fighter)
        op.assign(ranks, miniature=fighter)
        counter = op.assign(xp, miniature=fighter)
        op.open_counter(counter, 0)
        op.assign(skills["owned"], miniature=fighter)
        op.tally(counter, 4)
    allowance = ActionAllowance.objects.get(fighter=fighter, threshold=4)
    return SimpleNamespace(
        owner=owner,
        gang=gang,
        fighter=fighter,
        profile=profile,
        action=action,
        outcome=outcome,
        results=results,
        skills=skills,
        primary=primary,
        secondary=secondary,
        allowance=allowance,
        xp=counter,
    )


def _load_rolls(monkeypatch, *rolls):
    rolled = iter(rolls)
    monkeypatch.setattr(
        Dice, "roll", classmethod(lambda cls, dice, rng=None: next(rolled))
    )


def _start(client, advancement):
    client.force_login(advancement.owner)
    with operation(
        advancement.gang,
        actor=advancement.owner,
        cycle_context=getattr(advancement, "cycle_context", None),
    ) as op:
        record = op.start_action(
            advancement.fighter,
            advancement.action,
            uuid4(),
            allowance=advancement.allowance,
        )
        return op.save_action_choices(record, outcome=advancement.outcome, terms={})


def _post_roll(client, advancement, record):
    url = reverse("n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"])
    page = client.get(url)
    assert page.context["stage"] == "roll"
    response = post_action(
        client,
        url,
        {
            "request_key": page.context["form"]["request_key"].value(),
            "roll_mode": "roll",
        },
    )
    assert response.status_code == 302
    return response.url


def _choose_result(client, advancement, record, result, *, stage="choose"):
    url = reverse("n26-action-flow", args=[advancement.fighter.pk, record.pk, stage])
    response = post_action(client, url, {"pickable_id": str(result.pk)})
    assert response.status_code == 302
    return response.url


class TestAnEarnedAdvancementStartsAndResumes:
    """XP remains held while its earned use keeps one saved 2D6 result."""

    @pytest.mark.parametrize("json_command", [False, True])
    def test_one_outcome_opens_on_the_roll_and_starts_only_with_a_valid_roll(
        self, client, advancement, json_command
    ):
        client.force_login(advancement.owner)
        start_url = reverse(
            "n26-action-start", args=[advancement.fighter.pk, advancement.action.pk]
        )
        page = client.get(f"{start_url}?allowance={advancement.allowance.pk}")
        assert page.context["stage"] == "roll"
        props = page.context["action_props"]
        assert [step["label"] for step in props["facts"]["steps"]] == [
            "Roll",
            "Advancement",
            "Skill or power",
            "Review",
            "Completed",
        ]
        assert props["facts"]["steps"][0]["current"]
        assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()

        url = props["commandHref"] if json_command else props["action"]
        data = {**props["values"], "roll_mode": "record", "rolled": "1"}
        response = client.post(url, data)
        if json_command:
            assert response.status_code == 422
            assert response.json()["errors"]["rolled"]
        else:
            assert response.status_code == 200
            assert response.context["form"].errors["rolled"]
        assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()

        data["rolled"] = "12"
        first = client.post(url, data)
        repeated = client.post(url, data)
        if json_command:
            assert first.status_code == repeated.status_code == 200
            assert first.json()["nextUrl"] == repeated.json()["nextUrl"]
            next_url = first.json()["nextUrl"]
        else:
            assert first.status_code == repeated.status_code == 302
            assert first.url == repeated.url
            next_url = first.url
        choice = client.get(next_url)
        assert choice.context["roll_value"] == 12
        record = ActionRecord.objects.get(fighter=advancement.fighter)
        assert record.allowance == advancement.allowance
        assert list(
            record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).values_list(
                "roll", flat=True
            )
        ) == [12]

    def test_one_earned_flow_confirms_then_rolls_resumes_and_refuses_cancellation(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        response = post_action(
            client,
            reverse(
                "n26-action-start", args=[advancement.fighter.pk, advancement.action.pk]
            ),
            {
                "request_key": str(uuid4()),
                "outcome": str(advancement.outcome.pk),
                "allowance": str(advancement.allowance.pk),
            },
        )
        assert response.status_code == 302
        assert response.url == reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
        )
        assert (
            ActionRecord.objects.filter(fighter=advancement.fighter).get().pk
            == record.pk
        )

        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "by-hand"]
        )
        assert client.get(url).context["stage"] == "by-hand"
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED

        choose_url = _post_roll(client, advancement, record)
        assert client.get(choose_url).context["roll_value"] == 12
        resume = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
        )
        resumed = client.get(resume, follow=True)
        assert resumed.context["roll_value"] == 12
        advancement.xp.counter_value.refresh_from_db()
        assert advancement.xp.counter_value.value == 4
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 1
        )

        cancel = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "cancel"]
        )
        response = post_action(client, cancel)
        record.refresh_from_db()
        assert response.status_code == 302
        assert record.state == ActionRecord.State.STARTED

    def test_a_recorded_roll_is_durable_and_the_highest_available_results_come_first(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch)
        record = _start(client, advancement)
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"]
        )
        page = client.get(url)
        payload = {
            "request_key": page.context["form"]["request_key"].value(),
            "roll_mode": "record",
            "rolled": "4",
        }
        response = post_action(client, url, payload)
        assert response.status_code == 302
        page = client.get(response.url)
        assert page.context["roll_value"] == 4
        assert [
            item["option"].name for item in page.context["advancement_options"]
        ] == ["Select any skill", "Select Secondary skill", "Select Primary skill"]
        html = page.content.decode()
        assert "Choose any result at or below your roll." in html
        assert "It asks" not in html
        assert any(
            option["minimum"] == 4
            for option in page.context["action_props"]["facts"]["advancements"]
        )
        back = client.get(page.context["back_href"])
        assert back.context["advancement_roll"]["previousRoll"] == 4
        post_action(client, page.context["back_href"], {**payload, "rolled": "12"})
        record.refresh_from_db()
        assert record.advancement_selection.roll_event.roll == 4
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 1
        )

    def test_invalid_or_missing_roll_controls_leave_the_draft_unrolled(
        self, client, monkeypatch, advancement
    ):
        rolled = "0"
        _load_rolls(monkeypatch)
        record = _start(client, advancement)
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"]
        )
        page = client.get(url)
        response = post_action(
            client,
            url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "roll_mode": "record",
                "rolled": rolled,
            },
        )
        assert response.status_code == 200
        assert "rolled" in response.context["form"].errors
        assert response.context["advancement_roll"]["rolled"] == rolled
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()

        response = post_action(
            client, url, {"request_key": page.context["form"]["request_key"].value()}
        )
        assert response.status_code == 200
        assert response.context["form"].errors["roll_mode"] == ["Choose how to roll."]
        assert response.context["advancement_roll"]["mode"] == ""
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()

    def test_generated_roll_ignores_the_disabled_total(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 6)
        record = _start(client, advancement)
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"]
        )
        page = client.get(url)
        response = post_action(
            client,
            url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "roll_mode": "roll",
                "rolled": "8",
            },
        )
        assert response.status_code == 302
        assert (
            LedgerEvent.objects.get(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).roll
            == 6
        )


class TestEarnedThresholdLabels:
    """The offer, saved flow and result keep the threshold that earned the use."""

    def test_available_uses_name_their_thresholds_and_the_next_use(
        self, client, advancement
    ):
        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
        client.force_login(advancement.owner)
        page = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        panel = next(p for p in page.context["action_panels"] if p.name == "Advance")
        assert panel.earned_thresholds == ("4 XP", "8 XP")
        shown = island_props(page, "fighter-edit")["activity"]["panels"][0]
        assert shown["thresholds"] == ["4 XP", "8 XP"]
        start = client.get(shown["startHref"])
        assert start.context["earned_threshold"] == "4 XP"
        later = ActionAllowance.objects.get(fighter=advancement.fighter, threshold=8)
        selected = client.get(
            reverse(
                "n26-action-start", args=[advancement.fighter.pk, advancement.action.pk]
            ),
            {"allowance": str(later.pk)},
        )
        assert selected.context["earned_threshold"] == "8 XP"

    def test_an_unstarted_use_disappears_below_its_threshold_and_returns_once(
        self, client, advancement
    ):
        from n26.core.progression import progression_for

        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
            op.tally(advancement.xp, -2)
        later = ActionAllowance.objects.get(fighter=advancement.fighter, threshold=8)
        client.force_login(advancement.owner)
        page = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        panel = next(p for p in page.context["action_panels"] if p.name == "Advance")
        assert (panel.available_uses, panel.held_uses) == (1, 0)
        assert panel.earned_thresholds == ("4 XP",)
        shown = island_props(page, "fighter-edit")["activity"]["panels"][0]
        assert shown["thresholds"] == ["4 XP"]
        assert shown["drafts"] == []
        assert [
            (rank.threshold, rank.state)
            for rank in progression_for(advancement.fighter).history
        ] == [(4, "available")]
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 2)
        restored = client.get(
            reverse("n26-edit-fighter", args=[advancement.fighter.pk])
        )
        panel = next(
            p for p in restored.context["action_panels"] if p.name == "Advance"
        )
        assert panel.earned_thresholds == ("4 XP", "8 XP")
        assert (
            ActionAllowance.objects.get(fighter=advancement.fighter, threshold=8).pk
            == later.pk
        )
        assert ActionAllowance.objects.filter(fighter=advancement.fighter).count() == 2

    def test_a_started_use_on_hold_is_separate_from_another_available_use(
        self, client, advancement
    ):
        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
            later = ActionAllowance.objects.get(
                fighter=advancement.fighter, threshold=8
            )
            op.start_action(
                advancement.fighter, advancement.action, uuid4(), allowance=later
            )
            op.tally(advancement.xp, -2)
        client.force_login(advancement.owner)
        page = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        panel = next(p for p in page.context["action_panels"] if p.name == "Advance")
        assert (panel.available_uses, panel.held_uses) == (1, 1)
        shown = island_props(page, "fighter-edit")["activity"]["panels"][0]
        assert shown["availableUses"] == 1
        assert shown["thresholds"] == ["4 XP"]
        [draft] = shown["drafts"]
        assert draft["threshold"] == "8 XP"
        assert draft["problem"] == "On hold until 8 XP."

    def test_marking_as_applied_names_the_explicit_or_default_threshold(
        self, client, advancement
    ):
        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
        client.force_login(advancement.owner)
        url = reverse(
            "n26-action-by-hand", args=[advancement.fighter.pk, advancement.action.pk]
        )
        later = ActionAllowance.objects.get(fighter=advancement.fighter, threshold=8)
        for params, expected in (({}, "4 XP"), ({"allowance": str(later.pk)}, "8 XP")):
            page = client.get(url, params)
            assert page.context["earned_threshold"] == expected
            assert page.context["action_props"]["facts"]["earned_threshold"] == expected
        assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()

    def test_the_original_threshold_remains_through_completion_and_undo(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 5)
        roll = client.get(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"]
            )
        )
        assert roll.context["earned_threshold"] == "4 XP"
        edit = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        panel = next(p for p in edit.context["action_panels"] if p.name == "Advance")
        assert panel.drafts[0].earned_threshold == "4 XP"
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        assert client.get(skill_url).context["earned_threshold"] == "4 XP"
        review = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        reviewed = client.get(review.url)
        assert reviewed.context["earned_threshold"] == "4 XP"
        links = {
            step.label: step.href for step in reviewed.context["steps"] if step.href
        }
        expected_links = {
            label: reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, step]
            )
            for label, step in (
                ("Roll", "roll"),
                ("Advancement", "choose"),
                ("Skill or power", "skill"),
            )
        }
        assert links == expected_links
        done = post_action(
            client, review.url, {"review": reviewed.context["form"]["review"].value()}
        )
        receipt = client.get(done.url, follow=True)
        assert receipt.context["action_props"]["facts"]["earned_threshold"] == "4 XP"
        assert not any(step.href for step in receipt.context["steps"])
        edit = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        [history] = island_props(edit, "fighter-edit")["activity"]["actionHistory"]
        assert history["results"][0]["threshold"] == "4 XP"
        undo = client.get(
            reverse("n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"])
        )
        assert undo.context["earned_threshold"] == "4 XP"

    def test_more_completed_thresholds_do_not_add_queries_to_the_edit_page(
        self, client, advancement
    ):
        for threshold in (8, 12, 16):
            a.add_rank_threshold(advancement.allowance.rank_table, threshold)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 12)
            op.apply_allowance_by_hand(
                advancement.fighter, advancement.action, uuid4(), advancement.allowance
            )
        client.force_login(advancement.owner)
        url = reverse("n26-edit-fighter", args=[advancement.fighter.pk])

        def measure(expected_count):
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                page = client.get(url)
            panel = next(
                p for p in page.context["action_history_panels"] if p.name == "Advance"
            )
            assert len(panel.completed) == expected_count
            assert all(result.earned_threshold for result in panel.completed)
            return len(queries)

        one = measure(1)
        for threshold in (8, 12):
            allowance = ActionAllowance.objects.get(
                fighter=advancement.fighter, threshold=threshold
            )
            with operation(advancement.gang, actor=advancement.owner) as op:
                op.apply_allowance_by_hand(
                    advancement.fighter, advancement.action, uuid4(), allowance
                )
        assert measure(3) == one


class TestChangingTheRoll:
    def test_correcting_2d6_preserves_the_skill_roll_but_clears_the_pending_choice(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12, 2)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        page = client.get(skill_url)
        category = page.context["skill_groups"][0]["key"]
        assert (
            post_action(
                client,
                skill_url,
                {
                    "request_key": page.context["form"]["request_key"].value(),
                    "skill_set_id": category,
                },
            ).status_code
            == 302
        )
        old_selection = SkillSelection.objects.get(action_record=record)
        assert old_selection.selected_skill == advancement.skills["primary"]
        old_event = old_selection.random_attempts[-1]["event_id"]
        roll_url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "roll"]
        )
        page = client.get(roll_url)
        payload = {
            "request_key": page.context["form"]["request_key"].value(),
            "previous_roll": page.context["form"]["previous_roll"].value(),
            "roll_mode": "record",
            "rolled": "12",
        }
        assert post_action(client, roll_url, payload).status_code == 302
        assert SkillSelection.objects.filter(pk=old_selection.pk).exists()

        fresh = client.get(roll_url).context["action_props"]["values"]
        payload = {
            **payload,
            **{
                name: fresh[name]
                for name in ("command_key", "revision", "request_key", "previous_roll")
            },
            "rolled": "11",
        }
        assert post_action(client, roll_url, payload).status_code == 302
        record.refresh_from_db()
        assert "pickable_id" not in record.terms
        assert record.review == {}
        assert LedgerEvent.objects.filter(pk=old_event, action_record=record).exists()
        skill_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        page = client.get(skill_url)
        assert page.context["stage"] == "skill"
        assert page.context["skill_resolved"] is True
        assert page.context["submit_label"] == "Review result"
        assert post_action(client, skill_url, {"review_skill": "1"}).status_code == 302
        selection = SkillSelection.objects.get(action_record=record)
        assert selection.selected_skill == advancement.skills["primary"]
        assert selection.random_attempts == old_selection.random_attempts
        assert post_action(client, roll_url, payload).status_code == 302
        assert SkillSelection.objects.filter(pk=selection.pk).exists()
        assert sorted(
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).values_list("roll", flat=True)
        ) == [2, 11, 12]
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_back_allows_a_correction_and_invalidates_the_old_review(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        reviewed = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        review_page = client.get(reviewed.url)
        token = review_page.context["form"]["review"].value()
        skill_page = client.get(review_page.context["back_href"])
        choices = client.get(skill_page.context["back_href"])
        roll_url = choices.context["back_href"]
        page = client.get(roll_url)
        payload = {
            "request_key": page.context["form"]["request_key"].value(),
            "previous_roll": page.context["form"]["previous_roll"].value(),
            "roll_mode": "record",
            "rolled": "3",
        }
        second_form_key = client.get(roll_url).context["action_props"]["values"][
            "command_key"
        ]
        response = post_action(client, roll_url, payload)
        assert response.status_code == 302, response.context["form"].errors
        record.refresh_from_db()
        assert record.advancement_selection.roll_event.roll == 3
        assert record.review == {}
        assert "pickable_id" not in record.terms
        assert "skill_id" not in record.terms
        choices = client.get(response.url)
        assert choices.context["roll_value"] == 3
        assert [
            item["option"].name for item in choices.context["advancement_options"]
        ] == ["Select Secondary skill", "Select Primary skill"]
        assert post_action(client, roll_url, payload).status_code == 302
        stale = post_action(
            client,
            roll_url,
            {
                **payload,
                "command_key": second_form_key,
                "request_key": str(uuid4()),
                "rolled": "5",
            },
        )
        assert stale.status_code == 200
        assert stale.context["action_props"]["initialConflict"] is True
        post_action(client, reviewed.url, {"review": token})
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert sorted(
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).values_list("roll", flat=True)
        ) == [3, 12]
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)


class TestSelectingSkills:
    """The same saved roll can resolve each authored skill access tier."""

    def test_each_authored_access_tier_shows_and_reviews_its_allowed_skills(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        for result_key, skill_key in (
            ("primary", "primary"),
            ("secondary", "secondary"),
            ("any", "secondary"),
        ):
            skill_url = _choose_result(
                client, advancement, record, advancement.results[result_key]
            )
            skill = advancement.skills[skill_key]
            page = client.get(skill_url)
            expected = {
                "primary": {str(advancement.skills["primary"].pk)},
                "secondary": {str(advancement.skills["secondary"].pk)},
                "any": {
                    str(advancement.skills["primary"].pk),
                    str(advancement.skills["secondary"].pk),
                },
            }
            offered = {
                skill["key"]
                for group in page.context["skill_groups"]
                for skill in group["skills"]
            }
            assert offered == expected[result_key]
            if result_key == "primary":
                assert page.context["skill_roll"] is None
                assert "rolled" not in page.context["form"].fields
                assert 'data-react-name="advancement-roll"' not in page.content.decode()
            assert str(skill) in page.content.decode()
            assert page.context["back_href"] == reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "choose"]
            )
            assert client.get(page.context["back_href"]).context["roll_value"] == 12
            response = post_action(client, skill_url, {"skill_id": str(skill.pk)})
            assert response.status_code == 302
            assert ActionRecord.objects.get(pk=record.pk).terms["skill_id"] == str(
                skill.pk
            )
            review = client.get(response.url)
            assert review.context["back_href"] == skill_url
            assert review.context["show_outcome"] is False
            summary = review.context["review_choice"]
            assert summary["title"] == str(skill)
            assert summary["source"] == f"From {advancement.results[result_key]}"
            assert summary["label"] == ""

        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert record.payment_id is None
        assert not Assignment.objects.filter(
            miniature_root=advancement.fighter,
            skill__in=[advancement.skills["primary"], advancement.skills["secondary"]],
            archived=False,
        ).exists()

    def test_random_skill_rerolls_an_unavailable_result_and_keeps_the_success(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12, 1, 2)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        page = client.get(skill_url)
        category = next(iter(page.context["skill_groups"]))
        first = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": category["key"],
            },
        )
        assert first.status_code == 302
        assert (
            post_action(
                client,
                skill_url,
                {
                    "request_key": page.context["form"]["request_key"].value(),
                    "skill_set_id": category["key"],
                },
            ).status_code
            == 302
        )
        resume = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
        )
        retry = client.get(resume, follow=True)
        assert retry.context["stage"] == "skill"
        assert "No available skill was rolled." in retry.content.decode()
        second = post_action(
            client,
            first.url,
            {
                "request_key": retry.context["form"]["request_key"].value(),
                "skill_set_id": category["key"],
            },
        )
        resolved = client.get(second.url)
        assert str(advancement.skills["primary"]) in resolved.content.decode()
        record.refresh_from_db()
        assert [
            attempt["roll"] for attempt in record.skill_selection.random_attempts
        ] == [1, 2]


class TestRecordingASkillRoll:
    """A random skill result takes the D6 the player rolled at the table."""

    def _skill_page(self, client, monkeypatch, advancement, *rolls):
        _load_rolls(monkeypatch, 12, *rolls)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        return record, skill_url, client.get(skill_url)

    def test_closing_cycle_tracking_refuses_carried_skill_roll_changes(
        self,
        client,
        monkeypatch,
        advancement,
        past_cycle_context,
        cycle_tracking_switch,
    ):
        advancement.cycle_context = past_cycle_context(advancement.gang)
        ferocity = a.create_category("Skills", "Ferocity", position=2)
        a.create_skill("Berserker", category=ferocity, position=1)
        a.modifier(
            "Prospect: Ferocity is Primary",
            a.targets_model(),
            a.ef_places(ferocity, advancement.primary),
            attach_to=advancement.profile,
        )
        record, skill_url, page = self._skill_page(client, monkeypatch, advancement)
        options = {
            option["label"]: option["value"]
            for option in page.context["skill_roll"]["choices"]["options"]
        }
        assert (
            post_action(
                client,
                skill_url,
                {
                    "request_key": page.context["form"]["request_key"].value(),
                    "skill_set_id": options["Skills: Agility"],
                    "roll_mode": "record",
                    "rolled": "1",
                },
            ).status_code
            == 302
        )
        record.refresh_from_db()
        selection = record.skill_selection
        attempts, selected_set = list(selection.random_attempts), selection.skill_set_id
        events = record.ledger_events.count()
        cycle_tracking_switch(False)
        refused = post_action(
            client,
            skill_url,
            {
                "request_key": str(uuid4()),
                "skill_set_id": options["Skills: Ferocity"],
                "roll_mode": "roll",
            },
        )
        assert refused.status_code == 200
        assert "Cycle tracking is not available" in refused.content.decode()
        selection.refresh_from_db()
        assert selection.random_attempts == attempts
        assert selection.skill_set_id == selected_set
        assert record.ledger_events.count() == events
        assert_reconciled(advancement.gang)

    def test_closing_cycle_tracking_refuses_the_initial_action_roll(
        self, client, advancement, past_cycle_context, cycle_tracking_switch
    ):
        from n26.core.models import AdvancementSelection
        from n26.core.operations import Refusal

        advancement.cycle_context = past_cycle_context(advancement.gang)
        record = _start(client, advancement)
        cycle_tracking_switch(False)
        before = record.ledger_events.count()
        with pytest.raises(Refusal, match="Cycle tracking is not available"):
            with operation(advancement.gang, actor=advancement.owner) as op:
                op.record_action_roll(
                    record, advancement.outcome.operation, uuid4(), rolled=12
                )
        assert record.ledger_events.count() == before
        assert not AdvancementSelection.objects.filter(action_record=record).exists()
        assert_reconciled(advancement.gang)

    def test_the_recorded_d6_controls_refuse_impossible_input_then_save_its_result(
        self, client, monkeypatch, advancement
    ):
        record, skill_url, page = self._skill_page(client, monkeypatch, advancement)
        props = page.context["skill_roll"]
        assert props["dice"] == "D6"
        assert (props["minimum"], props["maximum"]) == (1, 6)
        assert props["totalLabel"] == "Your D6 roll"
        assert props["mode"] == "roll"
        assert props["choices"]["name"] == "skill_set_id"
        assert props["choices"]["legend"] == "Select a skill set"
        assert [option["label"] for option in props["choices"]["options"]] == [
            "Skills: Agility"
        ]
        assert all(not option["carried"] for option in props["choices"]["options"])
        assert page.context["submit_label"] == "Continue"
        assert 'data-react-name="action-workflow"' in page.content.decode()

        rolled = "0"
        agility = page.context["skill_roll"]["choices"]["options"][0]["value"]
        response = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": agility,
                "roll_mode": "record",
                "rolled": rolled,
            },
        )
        assert response.status_code == 200
        assert response.context["skill_roll"]["rolledErrors"]
        assert response.context["skill_roll"]["mode"] == "record"
        assert response.context["skill_roll"]["choices"]["value"] == agility
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 1
        )

        agility = page.context["skill_roll"]["choices"]["options"][0]["value"]
        response = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": agility,
                "roll_mode": "record",
                "rolled": "2",
            },
        )
        assert response.status_code == 302
        record.refresh_from_db()
        attempt = record.skill_selection.random_attempts[-1]
        assert attempt["roll"] == 2
        assert attempt["skill_id"] == str(advancement.skills["primary"].pk)
        assert LedgerEvent.objects.get(pk=attempt["event_id"]).roll == 2
        resolved = client.get(skill_url)
        assert resolved.context["skill_resolved"] is True
        assert resolved.context["skill_roll"] is None
        assert resolved.context["skill_result_roll"] == {
            "total": 2,
            "resultName": str(advancement.skills["primary"]),
            "unavailableReason": None,
        }
        response = post_action(client, skill_url)
        assert response.status_code == 302
        review = client.get(response.url).context["review_choice"]
        assert review["roll"] == 2
        assert review["title"] == str(advancement.skills["primary"])

    def test_gyrinx_still_rolls_when_asked(self, client, monkeypatch, advancement):
        record, skill_url, page = self._skill_page(client, monkeypatch, advancement, 2)
        agility = page.context["skill_roll"]["choices"]["options"][0]["value"]
        post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": agility,
                "roll_mode": "roll",
                "rolled": "5",
            },
        )
        record.refresh_from_db()
        assert record.skill_selection.random_attempts[-1]["roll"] == 2

    def test_a_set_that_reuses_the_last_die_says_so_and_refuses_another_number(
        self, client, monkeypatch, advancement
    ):
        ferocity = a.create_category("Skills", "Ferocity", position=2)
        berserker = a.create_skill("Berserker", category=ferocity, position=1)
        a.modifier(
            "Prospect: Ferocity is Primary",
            a.targets_model(),
            a.ef_places(ferocity, advancement.primary),
            attach_to=advancement.profile,
        )
        record, skill_url, page = self._skill_page(client, monkeypatch, advancement)
        options = {
            option["label"]: option["value"]
            for option in page.context["skill_roll"]["choices"]["options"]
        }
        # Catfall sits at 1 in Agility and the model already has it.
        post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": options["Skills: Agility"],
                "roll_mode": "record",
                "rolled": "1",
            },
        )
        page = client.get(skill_url)
        carried = {
            option["label"]: option["carried"]
            for option in page.context["skill_roll"]["choices"]["options"]
        }
        assert carried == {
            "Skills: Agility": "",
            "Skills: Ferocity": "Your D6 roll of 1 carries over to this skill set.",
        }

        refused = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": options["Skills: Ferocity"],
                "roll_mode": "record",
                "rolled": "5",
            },
        )
        assert refused.status_code == 200
        assert refused.context["form"].non_field_errors() == [
            "You cannot record a different roll for Ferocity. "
            "Your D6 roll of 1 carries over to it."
        ]
        record.refresh_from_db()
        assert len(record.skill_selection.random_attempts) == 1

        carried_over = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": options["Skills: Ferocity"],
            },
        )
        assert carried_over.status_code == 302
        record.refresh_from_db()
        first, second = record.skill_selection.random_attempts
        assert second["roll"] == 1
        assert second["event_id"] == first["event_id"]
        assert second["skill_id"] == str(berserker.pk)


class TestCompletingAndCorrecting:
    """Confirm an advancement once and correct its selected result without repeating payment or consuming another use."""

    def test_confirmation_and_correction_preserve_the_use_roll_money_and_history(
        self, client, monkeypatch, advancement
    ):
        credits = advancement.gang.recompute_credits()
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        review = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        review_page = client.get(review.url)
        token = review_page.context["form"]["review"].value()
        completed = post_action(client, review.url, {"review": token})
        assert completed.status_code == 302
        assert post_action(client, review.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        payment = record.payment_id
        assert record.state == ActionRecord.State.COMPLETED
        assert advancement.gang.recompute_credits() == credits

        def history_detail():
            page = client.get(
                reverse("n26-edit-fighter", args=[advancement.fighter.pk])
            )
            panel = next(
                panel
                for panel in page.context["action_history_panels"]
                if panel.action_id == str(advancement.action.pk)
            )
            return panel.completed[0].detail

        assert history_detail() == "Select Primary skill: Dodge"

        from n26.core.rating import read_rating_receipt

        receipt = read_rating_receipt(advancement.fighter)
        assert ("Advancements", 5) in [
            (line.label, line.rating) for line in receipt.contributions
        ]
        advancement.fighter.refresh_from_db()
        assert receipt.total == advancement.fighter.rating

        corrected_skill = _choose_result(
            client,
            advancement,
            record,
            advancement.results["secondary"],
            stage="correct",
        )
        assert corrected_skill.startswith(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "skill"]
            )
        )
        skill_page = client.get(corrected_skill)
        choices = client.get(skill_page.context["back_href"])
        assert choices.context["form"]["pickable_id"].value() == str(
            advancement.results["secondary"].pk
        )
        record.refresh_from_db()
        assert record.terms["pickable_id"] == str(advancement.results["primary"].pk)
        reviewed = post_action(
            client,
            corrected_skill,
            {"skill_id": str(advancement.skills["secondary"].pk)},
        )
        correction_page = client.get(reviewed.url)
        assert correction_page.context["review_choice"]["title"] == "Bull Charge"
        assert client.get(completed.url).context["review_choice"]["title"] == "Dodge"
        assert history_detail() == "Select Primary skill: Dodge"
        skill_page = client.get(correction_page.context["back_href"])
        assert skill_page.context["form"]["skill_id"].value() == str(
            advancement.skills["secondary"].pk
        )
        choices = client.get(skill_page.context["back_href"])
        assert choices.context["form"]["pickable_id"].value() == str(
            advancement.results["secondary"].pk
        )
        record.refresh_from_db()
        assert record.terms["skill_id"] == str(advancement.skills["primary"].pk)
        corrected = post_action(
            client,
            reviewed.url,
            {"review": correction_page.context["form"]["review"].value()},
        )
        assert corrected.status_code == 302
        assert (
            client.get(corrected.url).context["review_choice"]["title"] == "Bull Charge"
        )
        assert history_detail() == "Select Secondary skill: Bull Charge"
        record.refresh_from_db()
        assert record.payment_id == payment
        assert advancement.gang.recompute_credits() == credits
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 1
        )
        assert Assignment.objects.filter(
            miniature_root=advancement.fighter,
            skill=advancement.skills["secondary"],
            archived=False,
        ).exists()
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_another_owner_cannot_read_or_post_any_stage(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        stranger = User.objects.create_user("advancement-stranger")
        client.force_login(stranger)
        for stage in (
            "choose",
            "skill",
            "review",
            "done",
            "correct",
            "cancel",
            "by-hand",
            "reopen",
            "undo",
        ):
            url = reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, stage]
            )
            assert client.get(url).status_code == 404
            assert post_action(client, url, {}).status_code == 404


def _waiting(advancement):
    from n26.core.action_flow import available_action_names

    card = SimpleNamespace(id=str(advancement.fighter.pk), action_ids=())
    return available_action_names(advancement.gang, [card]).get(card.id, ())


def _edit_page(client, advancement):
    response = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
    return island_props(response, "fighter-edit")["activity"]


def _offers_mark_as_applied(activity):
    return any(
        item["label"].startswith("Mark as applied")
        for panel in activity["panels"]
        for item in panel["menu"]
    )


def _mark_unused_by_hand(client, advancement, request_key=None):
    client.force_login(advancement.owner)
    url = (
        reverse(
            "n26-action-by-hand",
            args=[advancement.fighter.pk, advancement.action.pk],
        )
        + f"?allowance={advancement.allowance.pk}"
    )
    response = post_action(client, url, {"request_key": str(request_key or uuid4())})
    assert response.status_code == 302
    return response


def _flow(client, advancement, record, step):
    return post_action(
        client,
        reverse("n26-action-flow", args=[advancement.fighter.pk, record.pk, step]),
    )


def _story(advancement):
    from n26.core import history

    return [
        "".join(span.text for span in act.spans)
        for act in history.build(advancement.gang)
    ]


class TestApplyingByHand:
    """Mark an externally applied result to consume its earned use and clear the available-action indicator."""

    def test_reopening_an_applied_use_keeps_its_historical_cycle(
        self, advancement, past_cycle_context
    ):
        context = past_cycle_context(advancement.gang)
        with operation(
            advancement.gang, actor=advancement.owner, cycle_context=context
        ) as op:
            record = op.apply_allowance_by_hand(
                advancement.fighter,
                advancement.action,
                uuid4(),
                allowance=advancement.allowance,
            )
        original = record.cycle_id
        with operation(advancement.gang, actor=advancement.owner) as op:
            record = op.reopen_action(record)
        assert record.cycle_id == original
        assert record.cycle.phase.name == "Occupation"
        assert set(record.ledger_events.values_list("cycle_id", flat=True)) == {
            original
        }
        assert record.ledger_events.filter(
            kind=LedgerEvent.Kind.ACTION_USE_REOPENED
        ).exists()
        assert_reconciled(advancement.gang)

    def test_marking_an_unused_use_preserves_the_fighter_replays_refuses_and_reopens(
        self, client, advancement
    ):
        with operation(advancement.gang, actor=advancement.owner) as op:
            by_hand = op.assign(
                advancement.skills["secondary"], miniature=advancement.fighter
            )
        assert _waiting(advancement) == ("Advance",)
        client.force_login(advancement.owner)
        assert _offers_mark_as_applied(_edit_page(client, advancement))

        key = uuid4()
        _mark_unused_by_hand(client, advancement, key)

        record = ActionRecord.objects.get(fighter=advancement.fighter)
        assert record.state == ActionRecord.State.APPLIED_BY_HAND
        from n26.core.progression import progression_for

        [rank] = progression_for(advancement.fighter).history
        assert rank.state_label == "Applied by hand"
        assert record.allowance == advancement.allowance
        assert _waiting(advancement) == ()
        assert not ActionAllowance.objects.filter(fighter=advancement.fighter).unused()
        by_hand.refresh_from_db()
        assert not by_hand.archived
        assert "applied Advance by hand for Kara" in _story(advancement)
        page = _edit_page(client, advancement)
        [history] = page["actionHistory"]
        [applied] = history["results"]
        assert applied["appliedByHand"]
        assert applied["reopenHref"]
        assert not _offers_mark_as_applied(page)
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

        _mark_unused_by_hand(client, advancement, key)
        assert ActionRecord.objects.filter(fighter=advancement.fighter).count() == 1
        assert (
            LedgerEvent.objects.filter(
                kind=LedgerEvent.Kind.ACTION_USE_APPLIED_BY_HAND
            ).count()
            == 1
        )

        post_action(
            client,
            reverse(
                "n26-action-start",
                args=[advancement.fighter.pk, advancement.action.pk],
            ),
            {
                "request_key": str(uuid4()),
                "outcome": str(advancement.outcome.pk),
                "allowance": str(advancement.allowance.pk),
            },
        )
        assert not ActionRecord.objects.filter(
            fighter=advancement.fighter, state=ActionRecord.State.STARTED
        ).exists()

        _flow(client, advancement, record, "reopen")

        record.refresh_from_db()
        assert record.state == ActionRecord.State.CANCELLED
        assert _waiting(advancement) == ("Advance",)
        assert list(
            ActionAllowance.objects.filter(fighter=advancement.fighter).unused()
        ) == [advancement.allowance]
        assert "reopened Advance for Kara" in _story(advancement)
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_another_owner_cannot_mark_an_unused_use(self, client, advancement):
        client.force_login(User.objects.create_user("by-hand-stranger"))
        url = reverse(
            "n26-action-by-hand", args=[advancement.fighter.pk, advancement.action.pk]
        )
        assert (
            post_action(client, url, {"request_key": str(uuid4())}).status_code == 404
        )
        assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()

    def test_the_menu_link_opens_a_confirmation_first(self, client, advancement):
        client.force_login(advancement.owner)
        url = reverse(
            "n26-action-by-hand", args=[advancement.fighter.pk, advancement.action.pk]
        )
        page = client.get(url)
        assert page.status_code == 200
        assert page.context["stage"] == "by-hand"
        assert page.context["action_props"]["facts"]["stage"] == "by-hand"
        assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()

    def test_a_result_picked_by_hand_into_the_rolled_slot_stays(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        rolled_slot = record.advancement_selection.slot_assignment
        with operation(advancement.gang, actor=advancement.owner) as op:
            picked = op.choose(rolled_slot, advancement.results["primary"])

        _flow(client, advancement, record, "by-hand")

        record.refresh_from_db()
        rolled_slot.refresh_from_db()
        picked.refresh_from_db()
        assert record.state == ActionRecord.State.APPLIED_BY_HAND
        assert not rolled_slot.archived
        assert not picked.archived

    def test_a_flow_reopened_from_review_can_still_be_confirmed(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        record.refresh_from_db()
        assert record.review

        _flow(client, advancement, record, "by-hand")
        _flow(client, advancement, record, "reopen")

        record.refresh_from_db()
        assert record.review == {}
        review = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        token = client.get(review.url).context["form"]["review"].value()
        assert post_action(client, review.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED

    def test_marking_then_undoing_a_rolled_flow_restores_its_roll_and_slot_to_finish(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        rolled_slot = record.advancement_selection.slot_assignment

        assert _waiting(advancement) == ("Advance",)
        assert _offers_mark_as_applied(_edit_page(client, advancement))

        assert _flow(client, advancement, record, "by-hand").status_code == 302

        record.refresh_from_db()
        assert record.state == ActionRecord.State.APPLIED_BY_HAND
        assert _waiting(advancement) == ()
        assert LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()
        resumed = client.get(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
            )
        )
        assert resumed.url == reverse("n26-edit-fighter", args=[advancement.fighter.pk])

        rolled_slot.refresh_from_db()
        assert rolled_slot.archived

        _flow(client, advancement, record, "reopen")

        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert _waiting(advancement) == ("Advance",)
        resumed = client.get(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
            ),
            follow=True,
        )
        assert resumed.context["roll_value"] == 12

        record.advancement_selection.refresh_from_db()
        rebound = record.advancement_selection.slot_assignment
        assert not rebound.archived
        assert rebound.slot_id == rolled_slot.slot_id
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        review = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        token = client.get(review.url).context["form"]["review"].value()
        assert post_action(client, review.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_an_older_flow_marked_now_keeps_its_undo_above_newer_results(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        for _ in range(3):
            ActionRecord.objects.create(
                gang=advancement.gang,
                fighter=advancement.fighter,
                action=advancement.action,
                outcome=advancement.outcome,
                request_key=uuid4(),
                state=ActionRecord.State.COMPLETED,
            )

        _flow(client, advancement, record, "by-hand")

        [history] = _edit_page(client, advancement)["actionHistory"]
        applied = next(
            result for result in history["results"] if result["appliedByHand"]
        )
        assert applied["reopenHref"] == reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "reopen"]
        )

    def _later_allowance(self, advancement):
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
        return ActionAllowance.objects.create(
            action=advancement.action,
            fighter=advancement.fighter,
            source=advancement.fighter.membership,
            source_kind=ActionAllowance.Source.RANK,
            threshold=8,
            rank_table=advancement.allowance.rank_table,
        )

    def test_undo_waits_while_a_later_flow_is_started(self, client, advancement):
        later = self._later_allowance(advancement)
        _mark_unused_by_hand(client, advancement)
        marked = ActionRecord.objects.get(fighter=advancement.fighter)
        post_action(
            client,
            reverse(
                "n26-action-start",
                args=[advancement.fighter.pk, advancement.action.pk],
            ),
            {
                "request_key": str(uuid4()),
                "outcome": str(advancement.outcome.pk),
                "allowance": str(later.pk),
                "roll_mode": "record",
                "rolled": "12",
            },
        )
        assert ActionRecord.objects.filter(
            allowance=later, state=ActionRecord.State.STARTED
        ).exists()

        _flow(client, advancement, marked, "reopen")

        marked.refresh_from_db()
        assert marked.state == ActionRecord.State.APPLIED_BY_HAND

    def test_undo_waits_for_a_later_rank_already_taken(self, client, advancement):
        later = self._later_allowance(advancement)
        _mark_unused_by_hand(client, advancement)
        marked = ActionRecord.objects.get(allowance=advancement.allowance)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.apply_allowance_by_hand(
                advancement.fighter, advancement.action, uuid4(), later
            )

        _flow(client, advancement, marked, "reopen")

        marked.refresh_from_db()
        assert marked.state == ActionRecord.State.APPLIED_BY_HAND
        assert _waiting(advancement) == ()

    def test_a_malformed_allowance_falls_back_to_the_earliest_use(
        self, client, advancement
    ):
        client.force_login(advancement.owner)
        url = (
            reverse(
                "n26-action-by-hand",
                args=[advancement.fighter.pk, advancement.action.pk],
            )
            + "?allowance=not-a-ulid"
        )
        response = post_action(client, url, {"request_key": str(uuid4())})
        assert response.status_code == 302
        assert ActionRecord.objects.get(fighter=advancement.fighter).allowance == (
            advancement.allowance
        )


class TestAdvancementHoldsAndUndo:
    """XP corrections retain one earned use and every recorded roll."""

    def test_correction_and_undo_keep_the_records_past_cycle_context(
        self, client, monkeypatch, advancement, past_cycle_context
    ):
        advancement.cycle_context = past_cycle_context(advancement.gang)
        record = self._complete(client, monkeypatch, advancement)
        original_cycle = record.cycle_id
        corrected_skill = _choose_result(
            client,
            advancement,
            record,
            advancement.results["secondary"],
            stage="correct",
        )
        reviewed = post_action(
            client,
            corrected_skill,
            {"skill_id": str(advancement.skills["secondary"].pk)},
        )
        page = client.get(reviewed.url)
        assert (
            post_action(
                client, reviewed.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        record.refresh_from_db()
        from n26.core.advancements import advancement_undo_snapshot

        with operation(advancement.gang, actor=advancement.owner) as op:
            op.undo_action(record, expected=advancement_undo_snapshot(record))
        record.refresh_from_db()
        assert record.cycle_id == original_cycle
        assert record.cycle.phase.name == "Occupation"
        batches = record.ledger_events.values_list("batch", flat=True)
        events = LedgerEvent.objects.filter(gang=advancement.gang, batch__in=batches)
        assert set(events.values_list("cycle_id", flat=True)) == {original_cycle}
        assert set(events.values_list("campaign_id", flat=True)) == {
            record.cycle.campaign_id
        }
        assert record.ledger_events.filter(
            kind=LedgerEvent.Kind.ACTION_USE_CORRECTED
        ).exists()
        assert record.ledger_events.filter(
            kind=LedgerEvent.Kind.ACTION_USE_UNDONE
        ).exists()
        assert_reconciled(advancement.gang)

    @pytest.mark.parametrize("stage", ["unused", "started", "rolled", "reviewed"])
    def test_lowering_xp_holds_the_use_and_raising_it_restores_the_same_flow(
        self, client, monkeypatch, advancement, stage
    ):
        from n26.core.operations import Refusal
        from n26.core.progression import progression_for

        _load_rolls(monkeypatch, 12)
        client.force_login(advancement.owner)
        record = None
        reviewed = None
        if stage != "unused":
            record = _start(client, advancement)
        if stage in {"rolled", "reviewed"}:
            _post_roll(client, advancement, record)
        if stage == "reviewed":
            skill_url = _choose_result(
                client, advancement, record, advancement.results["primary"]
            )
            reviewed = post_action(
                client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
            )
            page = client.get(reviewed.url)
            token = page.context["form"]["review"].value()
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, -1)
        rank_history = progression_for(advancement.fighter).history
        if record:
            assert rank_history[0].state_label == "On hold"
        else:
            assert rank_history == ()
        assert not _waiting(advancement)
        edit = client.get(reverse("n26-edit-fighter", args=[advancement.fighter.pk]))
        panel = next(
            (
                p
                for p in edit.context["action_panels"]
                if p.action_id == str(advancement.action.pk)
            ),
            None,
        )
        if record:
            assert not panel.flagged and not panel.start_href
            assert panel.held_uses == 1
            assert "On hold until 4 XP." in edit.content.decode()
        else:
            assert panel is None
            assert "On hold until 4 XP." not in edit.content.decode()
        with pytest.raises(Refusal, match="On hold"):
            with operation(advancement.gang, actor=advancement.owner) as op:
                op.start_action(
                    advancement.fighter,
                    advancement.action,
                    uuid4(),
                    allowance=advancement.allowance,
                )
        if record:
            resumed = client.get(
                reverse(
                    "n26-action-flow",
                    args=[advancement.fighter.pk, record.pk, "resume"],
                )
            )
            assert "On hold" in resumed.content.decode()
            assert resumed.context["back_href"] == reverse(
                "n26-edit-fighter", args=[advancement.fighter.pk]
            )
            assert not resumed.context["outcome_href"]
            assert client.get(resumed.context["back_href"]).status_code == 200
        if reviewed:
            blocked = post_action(client, reviewed.url, {"review": token})
            assert "On hold" in blocked.content.decode()
            record.refresh_from_db()
            assert record.state == ActionRecord.State.STARTED
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 1)
        assert _waiting(advancement)
        assert (
            ActionAllowance.objects.filter(fighter=advancement.fighter).get().pk
            == advancement.allowance.pk
        )
        assert ActionRecord.objects.filter(fighter=advancement.fighter).count() == (
            stage != "unused"
        )
        if record and stage in {"rolled", "reviewed"}:
            assert record.advancement_selection.roll_event.roll == 12
            assert (
                LedgerEvent.objects.filter(
                    action_record=record, kind=LedgerEvent.Kind.ROLLED
                ).count()
                == 1
            )
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_a_later_unused_rank_does_not_mask_the_started_flows_hold_reason(
        self, client, advancement
    ):
        a.add_rank_threshold(advancement.allowance.rank_table, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
        _start(client, advancement)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, -5)
        response = client.get(
            reverse("n26-edit-fighter", args=[advancement.fighter.pk])
        )
        panel = next(
            panel
            for panel in response.context["action_panels"]
            if panel.action_id == str(advancement.action.pk)
        )
        assert panel.held_uses == 1
        assert panel.hold_reason == "On hold until 4 XP."
        assert panel.drafts[0].problem == panel.hold_reason

    def _complete(self, client, monkeypatch, advancement):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        reviewed = post_action(
            client, skill_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        page = client.get(reviewed.url)
        assert (
            post_action(
                client, reviewed.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        record.refresh_from_db()
        return record

    def test_undo_removes_only_the_result_and_retains_the_same_use_roll_and_history(
        self, client, monkeypatch, advancement
    ):
        from n26.core.operations import Refusal

        before = advancement.fighter.recompute_rating()
        credits = advancement.gang.recompute_credits()
        record = self._complete(client, monkeypatch, advancement)
        original_roll = record.advancement_selection.roll_event
        assert advancement.fighter.recompute_rating() == before + 5
        undo = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        page = client.get(undo)
        assert page.context["stage"] == "undo"
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        token = page.context["form"]["review"].value()
        for _ in range(2):
            assert post_action(client, undo, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert record.allowance_id == advancement.allowance.pk
        assert record.advancement_selection.roll_event_id == original_roll.pk
        assert advancement.fighter.recompute_rating() == before
        from n26.core.action_records import action_changes

        assert action_changes(record).rating_delta == 0
        assert advancement.gang.recompute_credits() == credits
        assert not Assignment.objects.filter(
            miniature_root=advancement.fighter,
            skill=advancement.skills["primary"],
            archived=False,
        ).exists()
        assert Assignment.objects.filter(
            miniature_root=advancement.fighter,
            skill=advancement.skills["owned"],
            archived=False,
        ).exists()
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ACTION_USE_UNDONE
            ).count()
            == 1
        )
        assert any("undid Advance for Kara" in text for text in _story(advancement))
        assert any("completed Advance for Kara" in text for text in _story(advancement))
        with pytest.raises(Refusal, match="cannot change the roll"):
            with operation(advancement.gang, actor=advancement.owner) as op:
                op.record_action_roll(
                    record,
                    advancement.outcome.operation,
                    uuid4(),
                    rolled=11,
                    previous_roll=original_roll.pk,
                )
        resume = client.get(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
            ),
            follow=True,
        )
        assert resume.status_code == 200
        # Reviewing the retained choice applies it once, with no new roll or use.
        reviewed = post_action(
            client,
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "skill"]
            ),
            {"skill_id": str(advancement.skills["primary"].pk)},
        )
        page = client.get(reviewed.url)
        assert (
            post_action(
                client, reviewed.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        assert advancement.fighter.recompute_rating() == before + 5
        assert action_changes(record).rating_delta == 5
        stale = post_action(client, undo, {"review": token})
        assert "The advancement changed." in stale.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert advancement.fighter.recompute_rating() == before + 5
        assert ActionRecord.objects.filter(fighter=advancement.fighter).count() == 1
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ROLLED
            ).count()
            == 1
        )
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_undo_keeps_the_random_skill_attempt_when_the_flow_resumes(
        self, client, monkeypatch, advancement
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        page = client.get(skill_url)
        skill_set = page.context["skill_roll"]["choices"]["options"][0]["value"]
        reviewed = post_action(
            client,
            skill_url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "skill_set_id": skill_set,
                "roll_mode": "record",
                "rolled": "2",
            },
        )
        assert client.get(reviewed.url).context["skill_resolved"]
        reviewed = post_action(client, skill_url, {"review_skill": "1"})
        review = client.get(reviewed.url)
        reviewed_choice = review.context["action_props"]["facts"]["reviewChoice"]
        assert reviewed_choice["roll"] == 2
        token = review.context["form"]["review"].value()
        completed = post_action(client, reviewed.url, {"review": token})
        done = client.get(completed.url)
        assert done.context["action_props"]["facts"]["reviewChoice"] == reviewed_choice
        record.refresh_from_db()
        attempts = record.skill_selection.random_attempts
        undo = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        undo_page = client.get(undo)
        assert (
            undo_page.context["action_props"]["facts"]["reviewChoice"]
            == reviewed_choice
        )
        assert undo_page.context["back_href"] == completed.url
        token = undo_page.context["form"]["review"].value()
        assert post_action(client, undo, {"review": token}).status_code == 302
        resumed = client.get(skill_url)
        assert resumed.context["skill_resolved"]
        assert resumed.context["skill_roll"] is None
        with operation(advancement.gang, actor=advancement.owner) as op:
            attempt = op.record_skill_roll(
                record,
                advancement.outcome.operation,
                uuid4(),
                pickable_id=advancement.results["random"].pk,
                skill_set_id=skill_set,
                rolled=6,
            )
        record.refresh_from_db()
        assert attempt == attempts[-1]
        assert record.skill_selection.random_attempts == attempts
        assert record.skill_selection.selected == advancement.skills["primary"]
        assert record.advancement_selection.roll_event.roll == 12
        assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == 2

    @pytest.mark.parametrize("earlier_random_attempt", [False, True])
    def test_a_selected_skill_can_switch_to_random_after_undo(
        self, client, monkeypatch, advancement, earlier_random_attempt
    ):
        def roll_random_skill(url):
            page = client.get(url)
            skill_set = page.context["skill_roll"]["choices"]["options"][0]["value"]
            response = post_action(
                client,
                url,
                {
                    "request_key": page.context["form"]["request_key"].value(),
                    "skill_set_id": skill_set,
                    "roll_mode": "record",
                    "rolled": "2",
                },
            )
            assert response.status_code == 302
            assert client.get(response.url).context["skill_resolved"]

        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        if earlier_random_attempt:
            random_url = _choose_result(
                client, advancement, record, advancement.results["random"]
            )
            roll_random_skill(random_url)
        selected_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        reviewed = post_action(
            client, selected_url, {"skill_id": str(advancement.skills["primary"].pk)}
        )
        token = client.get(reviewed.url).context["form"]["review"].value()
        assert post_action(client, reviewed.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.skill_selection.mode == SkillSelection.Mode.SELECT
        original_roll = record.advancement_selection.roll_event_id
        undo = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        token = client.get(undo).context["form"]["review"].value()
        assert post_action(client, undo, {"review": token}).status_code == 302
        random_url = _choose_result(
            client, advancement, record, advancement.results["random"]
        )
        roll_random_skill(random_url)
        reviewed = post_action(client, random_url, {"review_skill": "1"})
        token = client.get(reviewed.url).context["form"]["review"].value()
        assert post_action(client, reviewed.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert record.skill_selection.mode == SkillSelection.Mode.RANDOM
        assert len(record.skill_selection.random_attempts) == 1
        assert record.advancement_selection.roll_event_id == original_roll
        assert record.ledger_events.filter(kind=LedgerEvent.Kind.ROLLED).count() == 2

    def test_undo_accepts_long_authored_pick_and_skill_names(
        self, client, monkeypatch, advancement
    ):
        pick = advancement.results["primary"]
        skill = advancement.skills["primary"]
        pick.name = "P" * 200
        skill.name = "S" * 200
        pick.save(update_fields=["name", "modified"])
        skill.save(update_fields=["name", "modified"])
        record = self._complete(client, monkeypatch, advancement)
        original_roll = record.advancement_selection.roll_event_id
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        token = client.get(url).context["form"]["review"].value()
        assert post_action(client, url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        event = record.ledger_events.get(kind=LedgerEvent.Kind.ACTION_USE_UNDONE)
        assert event.note == f"{pick}: {skill}"[:255]
        assert len(event.note) == 255
        reviewed = post_action(
            client,
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "skill"]
            ),
            {"skill_id": str(skill.pk)},
        )
        token = client.get(reviewed.url).context["form"]["review"].value()
        assert post_action(client, reviewed.url, {"review": token}).status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert record.advancement_selection.roll_event_id == original_roll

    def test_changed_content_refuses_undo_before_removing_the_applied_result(
        self, client, monkeypatch, advancement
    ):
        record = self._complete(client, monkeypatch, advancement)
        rating = advancement.fighter.recompute_rating()
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        token = client.get(url).context["form"]["review"].value()
        pick = advancement.results["primary"]
        pick.name = "Renamed skill result"
        pick.save(update_fields=["name", "modified"])
        for response in (client.get(url), post_action(client, url, {"review": token})):
            assert "table changed after the roll" in response.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert not record.advancement_selection.pick_assignment.archived
        assert advancement.fighter.recompute_rating() == rating
        assert not record.ledger_events.filter(
            kind=LedgerEvent.Kind.ACTION_USE_UNDONE
        ).exists()

    def test_completed_results_survive_lower_xp_until_undo_then_wait_on_hold(
        self, client, monkeypatch, advancement
    ):
        record = self._complete(client, monkeypatch, advancement)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, -1)
        assert record.advancement_selection.pick_assignment.archived is False
        undo = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        page = client.get(undo)
        assert (
            page.context["action_props"]["facts"]["hold_reason"]
            == "On hold until 4 XP."
        )
        assert (
            post_action(
                client, undo, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        assert not _waiting(advancement)
        resumed = client.get(
            reverse(
                "n26-action-flow", args=[advancement.fighter.pk, record.pk, "resume"]
            )
        )
        assert "On hold" in resumed.content.decode()

    def test_undo_refuses_a_dependency_added_after_confirmation_was_opened(
        self, client, monkeypatch, advancement
    ):
        record = self._complete(client, monkeypatch, advancement)
        undo = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        page = client.get(undo)
        token = page.context["form"]["review"].value()
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.assign(
                a.create_rule("Later result"),
                miniature=advancement.fighter,
                caused_by=record.advancement_selection.pick_assignment,
            )
        response = post_action(client, undo, {"review": token})
        assert "Later changes depend on this advancement." in response.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert (
            LedgerEvent.objects.filter(
                action_record=record, kind=LedgerEvent.Kind.ACTION_USE_UNDONE
            ).count()
            == 0
        )
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_undo_waits_for_another_started_flow_of_the_same_action(
        self, client, monkeypatch, advancement
    ):
        record = self._complete(client, monkeypatch, advancement)
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        token = client.get(url).context["form"]["review"].value()
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 4)
        later = ActionAllowance.objects.create(
            action=advancement.action,
            fighter=advancement.fighter,
            source=advancement.fighter.membership,
            source_kind=ActionAllowance.Source.RANK,
            threshold=8,
            rank_table=advancement.allowance.rank_table,
        )
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.start_action(
                advancement.fighter, advancement.action, uuid4(), allowance=later
            )
        response = post_action(client, url, {"review": token})
        assert "another flow for this action is started" in response.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert not record.advancement_selection.pick_assignment.archived
        assert not record.ledger_events.filter(
            kind=LedgerEvent.Kind.ACTION_USE_UNDONE
        ).exists()

    def test_an_old_undo_confirmation_cannot_undo_a_changed_advancement(
        self, client, monkeypatch, advancement
    ):
        record = self._complete(client, monkeypatch, advancement)
        url = reverse(
            "n26-action-flow", args=[advancement.fighter.pk, record.pk, "undo"]
        )
        token = client.get(url).context["form"]["review"].value()
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.review_action_correction(record, terms=dict(record.terms))
        response = post_action(client, url, {"review": token})
        assert "The advancement changed." in response.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ACTION_USE_UNDONE
        ).exists()

    def test_a_held_unrolled_flow_can_be_cancelled_but_not_marked_as_applied(
        self, client, advancement
    ):
        record = _start(client, advancement)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, -1)
        marked = _flow(client, advancement, record, "by-hand")
        assert "On hold" in marked.content.decode()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert _flow(client, advancement, record, "cancel").status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.CANCELLED
        assert not _waiting(advancement)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.tally(advancement.xp, 1)
        assert _waiting(advancement)


@pytest.fixture
@library_setup
def chancer(advancement):
    kind = a.create_slot_type("Legendary name")
    pick = a.create_pickable("Chancer", kind)
    for section in (advancement.primary, advancement.secondary):
        a.modifier(
            f"Chancer: random {section.name} advancements",
            a.targets_model(),
            a.ef_randomises_skill_advancements(section),
            attach_to=pick,
        )
    table = a.create_picklist("Legendary names", kind)
    a.add_picklist_member(table, pick)
    slot = a.create_slot("Legendary name", kind, table)
    with operation(advancement.gang, actor=advancement.owner) as op:
        anchor = op.assign(slot, miniature=advancement.fighter)
        return op.choose(anchor, pick)


def _record_chancer_skill(client, advancement, skill_url, rolled):
    page = client.get(skill_url)
    assert page.context["skill_random"] is True
    assert page.context["skill_title"] == "Roll for a skill"
    assert "skill_id" not in page.context["form"].fields
    response = post_action(
        client,
        skill_url,
        {
            "request_key": str(uuid4()),
            "roll_mode": "record",
            "rolled": rolled,
            "skill_set_id": page.context["skill_groups"][0]["key"],
        },
    )
    assert response.status_code == 302
    return response.url


class TestChancerSkillAdvancements:
    """A legendary name changes the resolution method without removing skill access."""

    @pytest.mark.parametrize("tier,rolled", [("primary", 2), ("secondary", 1)])
    def test_selected_skills_are_rolled_and_the_result_is_recorded(
        self, client, monkeypatch, advancement, chancer, tier, rolled
    ):
        from n26.core.operations import Refusal

        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results[tier]
        )
        skill = advancement.skills[tier]
        forged = post_action(client, skill_url, {"skill_id": str(skill.pk)})
        assert forged.status_code == 200
        record.refresh_from_db()
        with pytest.raises(Refusal, match="Roll D6 again"):
            with operation(advancement.gang, actor=advancement.owner) as op:
                op.review_action(
                    record,
                    outcome=advancement.outcome,
                    terms={
                        "pickable_id": str(advancement.results[tier].pk),
                        "skill_id": str(skill.pk),
                    },
                )
        skill_url = _record_chancer_skill(client, advancement, skill_url, rolled)
        reviewed = post_action(client, skill_url, {"review_skill": "1"})
        assert reviewed.status_code == 302
        page = client.get(reviewed.url)
        record.refresh_from_db()
        assert record.review["target"]["skill_mode"] == "random"
        completed = post_action(
            client, reviewed.url, {"review": page.context["form"]["review"].value()}
        )
        assert completed.status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        selection = record.skill_selection
        assert selection.mode == "random"
        assert selection.selected == skill
        assert selection.skill_assignment.skill == skill
        assert selection.random_attempts[-1]["roll"] == rolled
        authored = advancement.results[tier].modifiers.get().effect
        assert authored.mode == "select"
        advancement.gang.refresh_from_db()
        assert_reconciled(advancement.gang)

    def test_an_owned_random_result_requires_another_roll(
        self, client, monkeypatch, advancement, chancer
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        skill_url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        skill_url = _record_chancer_skill(client, advancement, skill_url, 1)
        page = client.get(skill_url)
        assert not page.context["skill_resolved"]
        assert "No available skill was rolled." in page.content.decode()
        skill_url = _record_chancer_skill(client, advancement, skill_url, 2)
        assert client.get(skill_url).context["skill_selected"] == "Dodge"
        record.refresh_from_db()
        assert [a["roll"] for a in record.skill_selection.random_attempts] == [1, 2]

    @pytest.mark.parametrize("key,random", [("random", True), ("any", False)])
    def test_other_advancement_modes_remain_unchanged(
        self, client, monkeypatch, advancement, chancer, key, random
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(client, advancement, record, advancement.results[key])
        assert client.get(url).context["skill_random"] is random

    def test_removing_the_name_restores_selection_for_an_unfinished_advancement(
        self, client, monkeypatch, advancement, chancer
    ):
        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute

        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        assert client.get(url).context["skill_random"] is True
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.remove(chancer)
        page = client.get(url)
        assert page.context["skill_random"] is False
        assert "skill_id" in page.context["form"].fields
        card = build_card(advancement.fighter)
        computed = compute(card, build_modifier_index(carriers(card)))
        assert {p.section.pk for p in computed.placements} == {
            advancement.primary.pk,
            advancement.secondary.pk,
        }
        assert Assignment.objects.filter(
            miniature_root=advancement.fighter,
            skill=advancement.skills["owned"],
            archived=False,
        ).exists()

    def test_completed_random_results_keep_their_mode_after_the_name_is_removed(
        self, client, monkeypatch, advancement, chancer
    ):
        from n26.core.advancements import advancement_options, recorded_skill

        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        url = _record_chancer_skill(client, advancement, url, 2)
        reviewed = post_action(client, url, {"review_skill": "1"})
        page = client.get(reviewed.url)
        assert (
            post_action(
                client, reviewed.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        record.refresh_from_db()
        attempts = record.skill_selection.random_attempts
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.remove(chancer)
        record.refresh_from_db()
        configured = advancement.outcome.operation
        option = next(
            o
            for o in advancement_options(record, configured)
            if o.id == str(advancement.results["primary"].pk)
        )
        assert option.skill_mode == "random"
        assert (
            recorded_skill(record, configured, option.id)
            == advancement.skills["primary"]
        )
        assert record.skill_selection.random_attempts == attempts
        assert (
            record.skill_selection.skill_assignment.skill
            == advancement.skills["primary"]
        )
        assert_reconciled(advancement.gang)


class TestChancerAuthoring:
    def test_the_composer_can_create_and_edit_the_random_advancement_effect(
        self, client, advancement, chancer
    ):
        from n26.library.forms import ModifierComposerForm

        data = {
            "scope_kind": "targets_model",
            "effect_kind": "ef_randomises_skill_advancements",
            "what-from_section": str(advancement.primary.pk),
            "conditions-TOTAL_FORMS": "0",
            "conditions-INITIAL_FORMS": "0",
        }
        form = ModifierComposerForm(data, attach_to=chancer.pickable)
        assert form.is_valid(), form.errors
        modifier = form.save()
        advancement.owner.is_staff = True
        advancement.owner.save(update_fields=["is_staff"])
        client.force_login(advancement.owner)
        url = reverse("authoring-modifier", args=[modifier.pk])
        page = client.get(url)
        assert page.status_code == 200
        assert "must roll for skill advancements from Primary" in page.content.decode()
        data["what-from_section"] = str(advancement.secondary.pk)
        response = post_action(client, url, data)
        assert response.status_code == 302
        modifier.refresh_from_db()
        assert modifier.effect.from_section == advancement.secondary

    def test_effects_and_their_descriptions_are_loaded_before_evaluation(
        self, advancement, chancer, django_assert_num_queries
    ):
        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute
        from n26.library.prose import sentence_for
        from n26.library.references import reading_sentences

        card = build_card(advancement.fighter)
        index = build_modifier_index(carriers(card))
        with django_assert_num_queries(0):
            computed = compute(card, index)
        assert {e.from_section_id for e in computed.random_skill_advancements} == {
            advancement.primary.pk,
            advancement.secondary.pk,
        }
        modifiers = list(reading_sentences(chancer.pickable.modifiers.all()))
        with django_assert_num_queries(0):
            assert all(
                "must roll for skill advancements" in sentence_for(m).text
                for m in modifiers
            )


class TestChancerChangesBetweenAdvancements:
    def test_a_later_advancement_can_select_a_skill_after_chancer_is_removed(
        self, client, monkeypatch, advancement, chancer
    ):
        _load_rolls(monkeypatch, 12, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        url = _record_chancer_skill(client, advancement, url, 2)
        reviewed = post_action(client, url, {"review_skill": "1"})
        page = client.get(reviewed.url)
        assert (
            post_action(
                client, reviewed.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        ranks = Assignment.objects.get(
            miniature_root=advancement.fighter, rank_table__isnull=False, archived=False
        ).rank_table
        a.add_rank_threshold(ranks, 8)
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.remove(chancer)
            op.tally(advancement.xp, 4)
        advancement.allowance = ActionAllowance.objects.get(
            fighter=advancement.fighter, threshold=8
        )
        later = _start(client, advancement)
        _post_roll(client, advancement, later)
        url = _choose_result(
            client, advancement, later, advancement.results["secondary"]
        )
        page = client.get(url)
        assert page.context["skill_random"] is False
        reviewed = post_action(
            client, url, {"skill_id": str(advancement.skills["secondary"].pk)}
        )
        assert reviewed.status_code == 302
        later.refresh_from_db()
        assert later.review["target"]["skill_mode"] == "select"
        record.refresh_from_db()
        assert record.skill_selection.mode == "random"
        assert (
            record.skill_selection.skill_assignment.skill
            == advancement.skills["primary"]
        )

    def test_removing_chancer_invalidates_an_unconfirmed_random_review(
        self, client, monkeypatch, advancement, chancer
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        url = _record_chancer_skill(client, advancement, url, 2)
        reviewed = post_action(client, url, {"review_skill": "1"})
        page = client.get(reviewed.url)
        token = page.context["form"]["review"].value()
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.remove(chancer)
        post_action(client, reviewed.url, {"review": token})
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert record.skill_selection.skill_assignment_id is None


class TestChancerQueryGrowth:
    def test_more_random_advancement_modifiers_do_not_add_per_modifier_queries(
        self, client, monkeypatch, advancement, chancer
    ):
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )

        def measure():
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                response = client.get(url)
            assert response.status_code == 200
            assert response.context["skill_random"] is True
            return len(queries)

        one = measure()
        for i in range(5):
            a.modifier(
                f"Extra random advancement {i}",
                a.targets_model(),
                a.ef_randomises_skill_advancements(advancement.primary),
                attach_to=chancer.pickable,
            )
        assert measure() == one


class TestSharedRandomAdvancementModifiers:
    def test_suppressing_one_carrier_keeps_the_other_carriers_random_requirement(
        self, client, monkeypatch, advancement
    ):
        first = a.create_rule("First random-skill rule")
        second = a.create_rule("Second random-skill rule")
        shared = a.modifier(
            "Shared random Primary advancement",
            a.targets_model(),
            a.ef_randomises_skill_advancements(advancement.primary),
        )
        a.attach_modifiers_to(first, [shared])
        a.attach_modifiers_to(second, [shared])
        a.modifier(
            "Suppress the first random-skill rule",
            a.targets_model(),
            a.ef_removes(first),
            attach_to=advancement.profile,
        )
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.assign(first, miniature=advancement.fighter)
            surviving = op.assign(second, miniature=advancement.fighter)
        _load_rolls(monkeypatch, 12)
        record = _start(client, advancement)
        _post_roll(client, advancement, record)
        url = _choose_result(
            client, advancement, record, advancement.results["primary"]
        )
        page = client.get(url)
        assert page.context["skill_random"] is True
        assert "skill_id" not in page.context["form"].fields
        with operation(advancement.gang, actor=advancement.owner) as op:
            op.remove(surviving)
        assert client.get(url).context["skill_random"] is False


def _mark_fields(page):
    [mark] = page["marks"]
    return {
        "surface": "fighter-edit",
        "request_key": mark["requestKey"],
        "gang_id": page["gangId"],
        **mark["target"],
    }


def _undo_fields(page):
    [entry] = page["actionHistory"]
    [applied] = entry["results"]
    return {
        "surface": "fighter-edit",
        "request_key": applied["commandKey"],
        "gang_id": page["gangId"],
        "target_kind": "flow",
        "target_step": "reopen",
        "target_id": applied["id"],
        "revision": str(applied["revision"]),
    }


def test_editor_reopens_the_original_advancement_once(
    client, advancement, endpoint_result
):
    client.force_login(advancement.owner)
    offered = _edit_page(client, advancement)
    command = offered["commandHref"]
    original = _mark_fields(offered)
    assert original["target_allowance"] == str(advancement.allowance.pk)
    assert offered["marks"][0]["threshold"] == "4 XP"
    response = client.post(command, original, HTTP_ACCEPT="application/json")
    assert endpoint_result(response)["outcome"] == "completed"
    assert response.json()["requestKey"] == original["request_key"]
    assert [message["tone"] for message in response.json()["messages"]] == ["success"]
    assert response.json()["recordId"] == str(
        ActionRecord.objects.get(fighter=advancement.fighter).pk
    )
    marked = _edit_page(client, advancement)
    assert not marked["marks"]
    assert marked["rankHistory"][0]["state"] == "Applied by hand"
    undo = _undo_fields(marked)
    assert client.post(command, undo).json()["outcome"] == "completed"
    assert client.post(command, undo).json()["replayed"]
    assert client.post(command, original).json()["replayed"]
    assert _waiting(advancement) == ("Advance",)
    assert list(
        ActionAllowance.objects.filter(fighter=advancement.fighter).unused()
    ) == [advancement.allowance]
    assert (
        ActionRecord.objects.get(fighter=advancement.fighter).state
        == ActionRecord.State.CANCELLED
    )
    assert (
        LedgerEvent.objects.filter(
            kind=LedgerEvent.Kind.ACTION_USE_APPLIED_BY_HAND
        ).count()
        == 1
    )
    advancement.gang.refresh_from_db()
    assert_reconciled(advancement.gang)


def test_editor_checks_the_reviewed_draft_before_marking_or_undoing(
    client, advancement
):
    record = _start(client, advancement)
    offered = _edit_page(client, advancement)
    command = offered["commandHref"]
    mark = _mark_fields(offered)
    assert mark["target_id"] == str(record.pk)
    assert mark["revision"] == str(record.revision)
    earlier = {**mark, "revision": str(record.revision + 1)}
    assert client.post(command, earlier).status_code == 409
    missing = {**mark}
    del missing["revision"]
    assert client.post(command, missing).status_code == 422
    assert client.post(command, mark).status_code == 200
    undo = _undo_fields(_edit_page(client, advancement))
    assert client.post(command, undo).status_code == 200
    record.refresh_from_db()
    assert record.state == ActionRecord.State.STARTED
    assert record.outcome == advancement.outcome
    assert client.post(command, mark).json()["replayed"]
    assert (
        client.post(command, {**mark, "request_key": str(uuid4())}).status_code == 409
    )
    record.refresh_from_db()
    assert record.state == ActionRecord.State.STARTED
    assert _mark_fields(_edit_page(client, advancement))["revision"] == str(
        record.revision
    )


def test_editor_never_substitutes_an_unused_advancement(client, advancement):
    client.force_login(advancement.owner)
    offered = _edit_page(client, advancement)
    command = offered["commandHref"]
    mark = _mark_fields(offered)
    stale = {**mark, "target_allowance": str(advancement.fighter.pk)}
    assert client.post(command, stale).status_code == 422
    assert not ActionRecord.objects.filter(fighter=advancement.fighter).exists()
    client.force_login(User.objects.create_user("other-owner"))
    assert client.post(command, mark).status_code == 404
    client.logout()
    assert client.post(command, mark).status_code == 401
    assert _waiting(advancement) == ("Advance",)
