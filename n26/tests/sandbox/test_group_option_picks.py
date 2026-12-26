"""Pick restrictions apply within a recruit, across their equipment groups."""

import pytest

from n26.core.group_hire import GroupLine, MemberChoice, resolve_members
from n26.core.hire_workflow import UnavailableHire
from n26.library import authoring as a
from n26.tests.fixtures import library_setup

pytestmark = pytest.mark.django_db


@pytest.fixture
@library_setup
def bearer(person_type, gang_type):
    profile = a.create_profile("Guide", person_type, gang_type)
    kind = a.create_slot_type("Badge", allows_repeats=False)
    red, blue = [a.create_pickable(name, kind) for name in ("Red", "Blue")]
    listed = a.create_picklist("Badges", kind, members=[red, blue])
    sets = []
    for position, picks in enumerate(((red, blue), (blue, red))):
        group = a.create_option_group(profile, f"Badge {position}")
        slot = a.create_slot(f"Badge {position}", kind, listed, hidden=True)
        sets.append(
            tuple(
                a.offer_option(
                    profile, pick.name, group=group, thing=slot, default_pickable=pick
                )
                for pick in picks
            )
        )
    return profile, kind, sets


def one(*options):
    return MemberChoice("line", 1, tuple(str(o.pk) for o in options))


def test_cannot_repeat_the_same_pick_in_a_different_group(bearer):
    profile, _, ((red, _), (_, another_red)) = bearer
    lines = [GroupLine("line", profile, 1)]
    with pytest.raises(UnavailableHire, match="different"):
        resolve_members(lines, [one(red, another_red)])
    # Unspecified groups still supply their default pick.
    with pytest.raises(UnavailableHire, match="different"):
        resolve_members(lines, [one(another_red)])


def test_two_recruits_can_take_the_same_defaults(bearer):
    profile, _, _ = bearer
    lines = [GroupLine("line", profile, 2)]
    assert len(resolve_members(lines, [one(), MemberChoice("line", 2, ())])) == 2


def test_a_repeatable_type_can_be_picked_twice(bearer):
    profile, kind, ((red, _), (_, another_red)) = bearer
    a.revise(kind, allows_repeats=True)
    assert resolve_members([GroupLine("line", profile, 1)], [one(red, another_red)])
