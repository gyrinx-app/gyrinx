"""A gang can receive the same action from a rule, a pick or several grants."""

import json
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core import gang_actions
from n26.core.access import actions_for
from n26.core.models import ActionRecord, LedgerEvent
from n26.core.operations import LibraryError, Refusal
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.library import authoring as a
from n26.library.action_builder import create_from_draft
from n26.library.gang_action_content import builder_draft, builder_version, definition
from n26.library.models import Action
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import assign, found_gang, hire, remove

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("gang_actions_enabled")]


def action(**changes):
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
    return create_from_draft(json.dumps(draft))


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
    a.create_slot("Role", kind, choices, hidden=True, allow_dismissal=False)
    return pick


def grant(gang, action, label):
    carrier = a.create_rule(label)
    for suffix in ("Harbour", "River"):
        a.modifier(
            f"{label} {suffix}",
            a.targets_gang(),
            a.ef_adds(action),
            attach_to=carrier,
        )
    return assign(carrier, gang=gang)


def test_gang_actions_cannot_be_granted_by_a_profile_type(person_type, client):
    from django.contrib.auth.models import User
    from django.urls import reverse

    levy = action()
    with pytest.raises(ValidationError, match="profile type"):
        a.modifier(
            "Unreachable", a.targets_gang(), a.ef_adds(levy), attach_to=person_type
        )
    shared = a.modifier("Permit", a.targets_gang(), a.ef_adds(levy))
    with pytest.raises(ValidationError, match="profile type"):
        a.attach_modifiers_to(person_type, [shared])
    assert not person_type.modifiers.filter(pk=shared.pk).exists()
    original = a.modifier(
        "A shared rule",
        a.targets_gang(),
        a.ef_adds(a.create_rule("Permit holder")),
        attach_to=person_type,
    )
    with pytest.raises(ValidationError, match="profile type"):
        a.recompose_modifier(
            original, "A shared rule", a.targets_gang(), a.ef_adds(levy)
        )
    client.force_login(User.objects.create_user("writer", is_staff=True))
    page = client.get(
        reverse("authoring-detail", args=["profile-type", person_type.pk])
    )
    assert page.status_code == 200
    assert str(shared.pk) not in page.content.decode()


def test_grants_preserve_the_source_and_never_create_fighter_actions(
    gang, make_profile
):
    fighter = hire(gang, make_profile("Sentry"), "Red")
    levy = action()
    first = grant(gang, levy, "City permit")
    second = grant(gang, levy, "Escort contract")
    count = LedgerEvent.objects.count()
    issued = gang_actions.grants(gang, "rewards")
    assert [item.source_id for item in issued] == sorted(
        [str(first.pk), str(second.pk)]
    )
    assert all(item.action_id == str(levy.pk) for item in issued)
    assert not gang_actions.grants(gang, "wrap_up")
    assert not actions_for(fighter)
    assert not ActionRecord.objects.exists()
    assert LedgerEvent.objects.count() == count
    remove(first)
    assert [item.source_id for item in gang_actions.grants(gang)] == [str(second.pk)]
    assert_reconciled(gang)


def test_grant_queries_do_not_scale_with_the_number_of_actions(gang):
    def measure():
        with CaptureQueriesContext(connection) as queries:
            gang_actions.grants(gang)
        return len(queries)

    grant(gang, action(), "Dock permit")
    measure()
    before = measure()
    for number in range(3):
        grant(gang, action(name=f"Payment {number}"), f"Rule {number}")
    assert measure() == before


def test_shared_nested_grants_keep_each_gang_source_without_repeating_ordinary_effects(
    gang,
):
    from n26.core.card import build_gang_card

    levy = action()
    permit = a.create_hidden("Permit")
    office = a.create_rule("Harbour office")
    badge = a.create_rule("Badge")
    for source, target in ((permit, office), (office, levy), (office, badge)):
        a.modifier(
            f"Grant {target}",
            a.targets_gang(),
            a.ef_adds(target),
            attach_to=source,
        )
    first = grant(gang, permit, "Dockmaster")
    second = grant(gang, permit, "Assistant")
    card = build_gang_card(gang, with_statlines=False)
    issued = gang_actions.grants(gang, card=card)
    assert [item.source_id for item in issued] == sorted(
        [str(first.pk), str(second.pk)]
    )
    assert sum(item.thing == badge for item in card.acquired) == 1
    remove(first)
    assert [item.source_id for item in gang_actions.grants(gang)] == [str(second.pk)]
    assert_reconciled(gang)


def test_two_grants_of_one_slot_do_not_share_their_selected_roles(gang):
    kind = a.create_slot_type("Office")
    dock = a.create_pickable("Dockmaster", kind)
    assistant = a.create_pickable("Assistant", kind)
    offices = a.create_picklist("Offices", kind, members=[dock, assistant])
    slot = a.create_slot("Duty", kind, offices, assigned_to="gang", hidden=True)
    a.modifier("Issue levy", a.targets_gang(), a.ef_adds(action()), attach_to=dock)

    def appoint(pick):
        carrier = a.create_rule(f"Appoint {pick}")
        a.modifier(
            f"Grant {pick}",
            a.targets_gang(),
            a.ef_adds(slot, with_pick=pick),
            attach_to=carrier,
        )
        return assign(carrier, gang=gang)

    master = appoint(dock)
    appoint(assistant)
    assert [item.source_id for item in gang_actions.grants(gang)] == [str(master.pk)]


def test_a_shared_gang_action_only_applies_its_fighter_modifier_once(
    gang, make_profile
):
    from n26.core.card import build_card, build_modifier_index, carriers
    from n26.core.effects import compute

    fighter = hire(gang, make_profile("Sentry"), "Red")
    levy = action()
    bonus = a.modifier(
        "Permit holder",
        a.targets_every_model(),
        a.ef_adds(a.create_rule("Licensed")),
        attach_to=levy,
    )
    grant(gang, levy, "Dock permit")
    grant(gang, levy, "City permit")
    card = build_card(fighter, with_statlines=False)
    computed = compute(card, build_modifier_index(carriers(card)))
    assert sum(step.modifier == bonus for step in computed.plan) == 1


def test_a_role_and_win_must_both_be_confirmed_and_only_the_remaining_earnings_are_paid(
    role,
):
    terms = definition(action(participantRole=str(role.pk)))
    for result in ("lost", "draw", "unknown", None):
        assert not gang_actions.applies(
            terms, result=result, participant_roles=[role.pk]
        )
    assert not gang_actions.applies(terms, result="won")
    assert gang_actions.applies(terms, result="won", participant_roles=[role.pk])
    paid = gang_actions.resolve(terms, faces=[3], gross=8)
    assert (paid.due, paid.credits) == (15, -8)
    assert gang_actions.resolve(terms, faces=paid.faces, gross=20).credits == -15
    assert gang_actions.resolve(terms, faces=paid.faces, gross=0).credits == 0


@pytest.mark.parametrize("faces", [[], [4], [0], [True], [1, 1], ["3"], 3])
def test_untrusted_faces_are_checked_individually(default_pack, faces):
    with pytest.raises(Refusal):
        gang_actions.resolve(definition(action()), faces=faces)


def test_a_result_uses_the_accepted_terms_after_an_author_changes_the_rate(
    default_pack,
):
    levy = action()
    terms = json.loads(json.dumps(definition(levy)))
    draft = builder_draft(levy)
    draft["amount"] = 2
    version = builder_version(levy)
    current = create_from_draft(json.dumps(draft), editing=levy, version=version)
    assert current.pk == levy.pk
    assert gang_actions.resolve(terms, faces=[3], gross=8).credits == -8
    assert gang_actions.resolve(definition(current), faces=[3], gross=8).credits == -6
    with pytest.raises(ValidationError, match="Another author"):
        create_from_draft(json.dumps(draft), editing=levy, version=version)


def test_an_optional_recovery_check_and_a_second_role_specific_reward(role):
    before = Action.Timing.BEFORE_POST_CYCLE_ACTIONS
    terms = definition(
        action(
            timing=before,
            condition="always",
            target="recovering",
            optional=True,
            dice="d6",
            minimum=6,
            change="recover",
            amount=0,
        )
    )
    fighter = SimpleNamespace(status=Status.RECOVERY)
    assert gang_actions.eligible(terms, fighter)
    assert gang_actions.resolve(terms, skip=True).skipped
    with pytest.raises(Refusal):
        gang_actions.resolve(terms, skip=True, faces=[6])
    assert gang_actions.resolve(terms, faces=[5]).status is None
    assert gang_actions.resolve(terms, faces=[6]).status == Status.ACTIVE
    award = definition(
        action(
            name="Escort support",
            timing=before,
            condition="always",
            target="recovering",
            optional=True,
            targetRole=str(role.pk),
            dice="d6",
            minimum=4,
            change="credits",
            amount=7,
        )
    )
    assert not gang_actions.eligible(award, fighter)
    assert gang_actions.eligible(award, fighter, roles=[role.pk])
    result = gang_actions.resolve(award, faces=[4])
    assert (result.credits, result.status) == (28, None)
    assert gang_actions.resolve(award, faces=[3]).credits == 0


def test_a_fixed_result_checks_the_participant_before_affecting_status(default_pack):
    terms = definition(
        action(
            timing="wrap_up",
            condition="lost",
            target="participant",
            change="recovery",
            dice="",
            amount=0,
        )
    )
    fighter = SimpleNamespace(status=Status.ACTIVE)
    assert not gang_actions.eligible(terms, fighter)
    assert gang_actions.eligible(terms, fighter, participated=True)
    fighter.status = Status.RECOVERY
    assert not gang_actions.eligible(terms, fighter, participated=True)
    assert gang_actions.resolve(terms).status == Status.RECOVERY
    with pytest.raises(Refusal):
        gang_actions.resolve(terms, faces=[1])
    with pytest.raises(Refusal):
        gang_actions.resolve(terms, skip=True)


def test_two_d3_preserve_each_face_and_do_not_require_a_win(default_pack):
    terms = definition(
        action(condition="enemy_leader_out", change="credits", dice="2d3", amount=10)
    )
    assert gang_actions.applies(terms, result="lost", enemy_leader_out=True)
    assert not gang_actions.applies(terms, result="won")
    assert gang_actions.resolve(terms, faces=[2, 3]).credits == 50
    with pytest.raises(Refusal):
        gang_actions.resolve(terms, faces=[1, 4])
    faces = gang_actions.roll_faces(terms)
    assert len(faces) == 2 and all(1 <= value <= 3 for value in faces)


def test_the_resolver_refuses_an_incompatible_change_added_after_publication(gang):
    levy = action()
    grant(gang, levy, "River toll")
    table = levy.outcomes.get().outcome.roll_for_result
    a.add_apply_change(table.results.get().effects, a.give_gang_credits(10))
    with pytest.raises(LibraryError, match="gang change"):
        gang_actions.grants(gang)
