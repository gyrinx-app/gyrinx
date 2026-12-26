"""Recruit the same profile under different terms in one operation."""

import pytest

from n26.core.models import ActionAllowance, Assignment, Miniature
from n26.core.operations import HireRole, operation
from n26.core.reconcile import assert_reconciled
from n26.library import authoring as a
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import found_gang

pytestmark = pytest.mark.django_db


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("The Guard", gang_type, owner=owner, budget=250)


@pytest.fixture
@library_setup
def guard(person_type, gang_type, default_pack):
    return a.create_profile("Guard", person_type, gang_type, price=100)


@pytest.fixture
@library_setup
def role(default_pack):
    kind = a.create_slot_type("Recruitment role")
    pick = a.create_pickable("Delegate", kind)
    choices = a.create_picklist("Roles", kind, members=[pick])
    slot = a.create_slot("Role", kind, choices, hidden=True, allow_dismissal=False)
    return HireRole(slot, pick)


def test_role_applies_before_recruitment_allowances(
    gang, guard, role, counter_tracking
):
    action = a.create_action(
        "Briefing",
        "recruitment",
        outcomes=[a.create_outcome("Attend", a.record_action())],
        allowance_rule=a.recruitment_allowance_rule(),
    )
    a.modifier(
        "Delegate briefing",
        a.targets_model(),
        a.ef_adds(action),
        attach_to=role.pick,
    )
    with operation(gang, actor=gang.owner) as op:
        delegate = op.hire(guard, "Visitor", paid=0, role=role)
        regular = op.hire(guard, "Recruit")

    pick = Assignment.objects.get(miniature=delegate, pickable=role.pick)
    assert pick.chosen_for.caused_by_id == delegate.membership_id
    assert not Assignment.objects.filter(miniature=regular, pickable=role.pick).exists()
    allowance = ActionAllowance.objects.get(action=action)
    assert allowance.fighter_id == delegate.pk
    assert allowance.source_id == delegate.membership_id
    assert_reconciled(gang)


def test_off_list_role_rolls_back_the_whole_hire(gang, guard, role):
    other = a.create_pickable("Visitor", role.slot.slot_type)
    with pytest.raises(ValueError, match="Invalid recruitment role"):
        with operation(gang, actor=gang.owner) as op:
            op.hire(guard, "Recruit")
            op.hire(guard, "Visitor", role=HireRole(role.slot, other))
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    assert_reconciled(gang)


@pytest.mark.parametrize(
    "change", ["status", "archived", "staged", "record_only", "dismissible"]
)
def test_recruitment_requires_a_live_permanent_role(gang, guard, role, change):
    if change == "status":
        a.revise(role.slot, follows_status=True)
    elif change == "dismissible":
        a.revise(role.slot, allow_dismissal=True)
    else:
        a.revise(role.pick, **{change: True})

    with pytest.raises(ValueError, match="Invalid recruitment role"):
        with operation(gang, actor=gang.owner) as op:
            op.hire(guard, "Visitor", role=role)
    assert not Miniature.objects.filter(membership__gang=gang).exists()
