"""Recruit the same profile under different terms in one operation."""

import pytest

from n26.core.group_hire import GroupLine, MemberChoice, hire_group
from n26.core.hire_workflow import UnavailableHire
from n26.core.models import Miniature
from n26.core.operations import HireRole, NotEnoughCredits, operation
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


@pytest.fixture
@library_setup
def weapons(guard):
    return tuple(
        a.offer_option(
            guard,
            name,
            price=price,
            thing=a.create_weapon(name, profiles=[("Attack", 0)]),
        )
        for name, price in [("Rifle", 0), ("Pistol", 25)]
    )


@pytest.mark.parametrize("free", [True, False])
def test_copies_have_independent_kit_and_prices(gang, guard, role, weapons, free):
    rifle, pistol = weapons
    with operation(gang, actor=gang.owner) as op:
        hires = hire_group(
            op,
            [GroupLine("guards", guard, 2)],
            [
                MemberChoice("guards", 2, (str(pistol.pk),)),
                MemberChoice("guards", 1, (str(rifle.pk),)),
            ],
            role=role if free else None,
            free=free,
        )
    for number, option in enumerate(weapons, start=1):
        fighter = hires["guards", number]
        assert fighter.membership.chosen_options.get().default_set == option.default_set
        assert fighter.assignments.get(weapon__isnull=False).weapon.name == option.name
        assert fighter.assignments.filter(pickable=role.pick).exists() == free
    gang.refresh_from_db()
    assert gang.credits == (250 if free else 25)
    assert gang.rating == (0 if free else 225)
    assert_reconciled(gang)


@pytest.mark.parametrize("invalid", [None, (1, ()), (3, ()), (2, ("missing",))])
def test_invalid_group_writes_nothing(gang, guard, weapons, invalid):
    choices = [MemberChoice("guards", 1, ())]
    if invalid:
        choices.append(MemberChoice("guards", *invalid))
    with operation(gang, actor=gang.owner) as op:
        with pytest.raises(UnavailableHire):
            hire_group(op, [GroupLine("guards", guard, 2)], choices)
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    assert_reconciled(gang)


def test_group_must_be_affordable_in_full(gang, guard):
    with pytest.raises(NotEnoughCredits):
        with operation(gang, actor=gang.owner) as op:
            hire_group(
                op,
                [GroupLine("patrol", guard, 3)],
                [MemberChoice("patrol", n, ()) for n in (1, 2, 3)],
            )
    gang.refresh_from_db()
    assert (gang.rating, gang.credits) == (0, 250)
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    assert_reconciled(gang)


def test_removing_the_source_retires_only_its_group(gang, guard, role):
    contract = a.create_rule("Temporary protection")
    lines = [GroupLine("escort", guard, 1)]
    choices = [MemberChoice("escort", 1, ())]
    with operation(gang, actor=gang.owner) as op:
        regular = op.hire(guard, "Recruit")
        source = op.assign(contract, gang=gang)
        hires = hire_group(
            op, lines, choices, source=source, role=role, free=True, temporary=True
        )
    escort = hires["escort", 1]
    assert escort.membership.caused_by_id == source.pk
    with operation(gang, actor=gang.owner) as op:
        op.remove(source)
        with pytest.raises(UnavailableHire):
            hire_group(
                op, lines, choices, source=source, role=role, free=True, temporary=True
            )
    escort.membership.refresh_from_db()
    assert regular.membership is not None
    regular.membership.refresh_from_db()
    assert escort.membership.archived
    assert not escort.assignments.filter(archived=False).exists()
    assert not regular.membership.archived
    assert_reconciled(gang)


def test_reordering_lines_preserves_choices_for_the_same_profile(gang, guard, weapons):
    rifle, pistol = weapons
    choices = [
        MemberChoice("front", 1, (str(pistol.pk),)),
        MemberChoice("rear", 1, (str(rifle.pk),)),
    ]
    with operation(gang, actor=gang.owner) as op:
        hires = hire_group(
            op,
            [GroupLine("rear", guard, 1), GroupLine("front", guard, 1)],
            choices,
        )
    assert list(hires) == [("rear", 1), ("front", 1)]
    for key, option in [("front", pistol), ("rear", rifle)]:
        membership = hires[key, 1].membership
        assert membership.chosen_options.get().default_set == option.default_set
    assert_reconciled(gang)


def test_a_paid_group_keeps_its_members_when_the_offer_ends(gang, guard):
    contract = a.create_rule("Recruitment offer")
    with operation(gang, actor=gang.owner) as op:
        source = op.assign(contract, gang=gang)
        hires = hire_group(
            op,
            [GroupLine("guards", guard, 1)],
            [MemberChoice("guards", 1, ())],
            source=source,
        )
    with operation(gang, actor=gang.owner) as op:
        op.remove(source)
    membership = hires["guards", 1].membership
    membership.refresh_from_db()
    assert not membership.archived
    assert membership.caused_by_id is None
    gang.refresh_from_db()
    assert gang.credits == 150
    assert gang.rating == 100
    assert_reconciled(gang)


@pytest.fixture
def escort(gang, guard, role, weapons):
    from types import SimpleNamespace
    from uuid import uuid4

    from gyrinx.site.models import Availability, FeatureFlag
    from n26.core.group_hire import GroupOffer, review_group
    from n26.flags import FIGHTER_GROUPS, GROUP_INTAKES

    for flag in (FIGHTER_GROUPS, GROUP_INTAKES):
        FeatureFlag.objects.create(slug=flag, availability=Availability.EVERYONE)
    group = a.create_fighter_group("Watch")
    line = a.add_fighter_group_line(group, guard, quantity=2)
    a.put_live(group)
    with operation(gang, actor=gang.owner) as op:
        source = op.assign(a.create_rule("Offer"), gang=gang)
    gang.refresh_from_db()
    choices = tuple(
        MemberChoice(str(line.pk), i, (str(option.pk),))
        for i, option in enumerate(weapons, 1)
    )
    offer = GroupOffer(group, role=role, free=True, temporary=True)
    review = review_group(gang, gang.owner, source, offer, choices)
    assert review.total == 0
    return SimpleNamespace(
        group=group,
        line=line,
        source=source,
        offer=offer,
        choices=choices,
        revision=review.revision,
        key=uuid4(),
    )


def recruit(gang, escort, **kwargs):
    from n26.core.group_hire import recruit_group

    fields = dict(
        actor=gang.owner,
        source_key=escort.source.pk,
        request_key=escort.key,
        choices=escort.choices,
        revision=escort.revision,
        resolve_offer=lambda source: escort.offer,
    )
    return recruit_group(gang, **(fields | kwargs))


def test_intake_counts_temporary_fighters_once(gang, escort, settings):
    from gyrinx.accounts.models import CreationFact

    settings.AUDIENCE_WRITES_ENABLED = True
    receipt = recruit(gang, escort)
    assert recruit(gang, escort) == receipt
    facts = CreationFact.objects.filter(user=gang.owner, metric="fighters_n26")
    assert set(facts.values_list("object_id", flat=True)) == {
        member.membership.member.pk.to_uuid() for member in receipt.members.all()
    }


def test_group_intake_receipt_survives_departure_and_rejects_a_second_key(
    gang, escort, weapons
):
    from uuid import uuid4

    from n26.core.models import LedgerEvent
    from n26.core.operations import Refusal

    receipt = recruit(gang, escort)
    first, second = receipt.members.order_by("ordinal")
    assert first.membership_id != second.membership_id
    assert first.starting_kit["sets"][0]["id"] == str(weapons[0].default_set.pk)
    assert second.starting_kit["sets"][0]["id"] == str(weapons[1].default_set.pk)
    assert any(item["kind"] == "weapon" for item in first.starting_kit["assignments"])
    assert recruit(gang, escort, choices=tuple(reversed(escort.choices))) == receipt
    with pytest.raises(Refusal, match="already recruited"):
        recruit(gang, escort, request_key=uuid4())
    with pytest.raises(Refusal, match="different hire"):
        recruit(gang, escort, choices=escort.choices[:1])
    with operation(gang, actor=gang.owner) as op:
        op.remove(escort.source)
    gang.refresh_from_db()
    before = gang.modified, LedgerEvent.objects.filter(gang=gang).count()
    assert (
        recruit(
            gang, escort, resolve_offer=lambda source: pytest.fail("Replayed the offer")
        )
        == receipt
    )
    gang.refresh_from_db()
    assert before == (gang.modified, LedgerEvent.objects.filter(gang=gang).count())
    assert_reconciled(gang)


@pytest.mark.parametrize(
    "stale", ["quantity", "withdrawn", "terms", "permission", "revision"]
)
def test_group_intake_refuses_stale_or_unauthorised_requests(gang, escort, stale):
    from django.contrib.auth.models import User

    from n26.core.group_hire import GroupOffer
    from n26.core.models import GroupIntake
    from n26.core.operations import Refusal

    kwargs = {}
    if stale == "quantity":
        a.revise(escort.line, quantity=1)
    if stale == "withdrawn":
        a.stage(escort.group)
    if stale == "terms":
        kwargs["resolve_offer"] = lambda source: GroupOffer(escort.group)
    if stale == "permission":
        kwargs["actor"] = User.objects.create_user("other")
    if stale == "revision":
        kwargs["revision"] = "invalid"
    with pytest.raises((Refusal, UnavailableHire)):
        recruit(gang, escort, **kwargs)
    assert not GroupIntake.objects.filter(gang=gang).exists()
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_paid_hires_settle_one_group(gang, escort, same_key):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from uuid import uuid4

    from django.db import close_old_connections, connections

    from n26.core.group_hire import GroupOffer, review_group
    from n26.core.models import Gang, GroupIntake
    from n26.core.operations import Refusal

    escort.offer = GroupOffer(escort.group)
    review = review_group(gang, gang.owner, escort.source, escort.offer, escort.choices)
    assert review.total == 225
    escort.revision = review.revision
    barrier = Barrier(2)

    def submit(key):
        close_old_connections()
        try:
            fresh = Gang.objects.select_related("owner").get(pk=gang.pk)
            barrier.wait(timeout=10)
            return recruit(fresh, escort, request_key=key).pk
        except Refusal as error:
            assert "already recruited" in error.public_message
            return None
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(submit, [escort.key, escort.key if same_key else uuid4()])
        )
    intake = GroupIntake.objects.get(gang=gang)
    assert results.count(intake.pk) == (2 if same_key else 1)
    assert intake.members.count() == 2
    gang.refresh_from_db()
    assert gang.credits == 25 and gang.rating == 225
    assert_reconciled(gang)


def test_failed_payment_leaves_no_group_or_receipt(gang, escort):
    from n26.core.group_hire import GroupOffer, review_group
    from n26.core.models import GroupIntake

    with operation(gang, actor=gang.owner) as op:
        op.hire(escort.line.profile, "Other", paid=100)
    gang.refresh_from_db()
    escort.offer = GroupOffer(escort.group)
    escort.revision = review_group(
        gang, gang.owner, escort.source, escort.offer, escort.choices
    ).revision
    with pytest.raises(NotEnoughCredits):
        recruit(gang, escort)
    assert not GroupIntake.objects.filter(gang=gang).exists()
    assert Miniature.objects.filter(membership__gang=gang).count() == 1
    gang.refresh_from_db()
    assert gang.credits == 150
    assert_reconciled(gang)


@pytest.mark.parametrize("change", ["contents", "withdraw_role", "default", "policy"])
def test_a_review_cannot_silently_issue_different_kit(gang, escort, weapons, change):
    from gyrinx.site.models import Availability, FeatureFlag
    from n26.core.group_hire import review_group
    from n26.core.operations import Refusal
    from n26.flags import HIRE_POLICIES

    rifle, pistol = weapons
    if change == "contents":
        a.add_default_member(rifle.default_set, a.create_weapon("Extra gun"))
    elif change == "withdraw_role":
        a.stage(escort.offer.role.pick)
    elif change == "policy":
        FeatureFlag.objects.create(
            slug=HIRE_POLICIES, availability=Availability.EVERYONE
        )
        a.hire_policy(escort.offer.role.pick, prevent_equipment_changes=True)
    else:
        a.revise(pistol.default_set, price=0)
        a.revise(rifle, position=0)
        a.revise(pistol, position=1)
        escort.choices = tuple(
            MemberChoice(choice.line, choice.ordinal, ()) for choice in escort.choices
        )
        escort.revision = review_group(
            gang, gang.owner, escort.source, escort.offer, escort.choices
        ).revision
        a.revise(rifle, position=2)
    with pytest.raises((Refusal, UnavailableHire)):
        recruit(gang, escort)
    assert not Miniature.objects.filter(membership__gang=gang).exists()


def test_a_change_while_issuing_kit_rolls_back_the_whole_group(
    gang, escort, weapons, monkeypatch
):
    from n26.core.models import GroupIntake
    from n26.core.operations import Operation, Refusal

    extra = a.create_wargear("Spare filter")
    original = Operation.reconcile_defaults
    changed = False

    def issue(op, carrier, *args, **kwargs):
        nonlocal changed
        if not changed:
            changed = True
            a.add_default_member(weapons[1].default_set, extra)
        return original(op, carrier, *args, **kwargs)

    monkeypatch.setattr(Operation, "reconcile_defaults", issue)
    with pytest.raises((UnavailableHire, Refusal)):
        recruit(gang, escort)
    assert changed
    assert not GroupIntake.objects.filter(gang=gang).exists()
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_two_starting_items_cannot_grant_the_same_nested_pick(gang, guard):
    from n26.core.group_hire import exclusive_options

    kind = a.create_slot_type("Badge", allows_repeats=False)
    badge = a.create_pickable("Red", kind)
    listed = a.create_picklist("Badges", kind, members=[badge])
    slot = a.create_slot("Badge colour", kind, listed, hidden=True)
    clasp = a.create_wargear("Clasp")
    a.add_built_in(clasp, slot, default_pickable=badge)
    options = []
    for name in ("Coat", "Hat"):
        item = a.create_wargear(name)
        a.add_built_in(item, clasp)
        group = a.create_option_group(guard, name)
        options.append(a.offer_option(guard, name, group=group, thing=item))
    lines = [GroupLine("guards", guard, 1)]
    assert exclusive_options(lines) == {
        str(option.pk): [str(badge.pk)] for option in options
    }
    with operation(gang, actor=gang.owner) as op:
        with pytest.raises(UnavailableHire, match="different"):
            hire_group(op, lines, [MemberChoice("guards", 1, ())])
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    assert_reconciled(gang)


@pytest.mark.parametrize("withdrawal", ["archived", "staged"])
def test_only_available_free_weapon_profiles_can_be_issued(
    gang, escort, weapons, withdrawal
):
    from n26.core.group_hire import review_group

    profile = weapons[0].default_set.members.get().weapon.profiles.get(price=0)
    a.revise(profile, **{withdrawal: True})

    def review():
        return review_group(
            gang, gang.owner, escort.source, escort.offer, escort.choices
        )

    with pytest.raises(UnavailableHire):
        review()
    gang.owner.is_staff = True
    if withdrawal == "staged":
        assert review().revision
    else:
        with pytest.raises(UnavailableHire):
            review()


@pytest.mark.parametrize("implicit", [False, True])
@pytest.mark.parametrize("target", ["option", "group"])
@pytest.mark.parametrize("withdrawal", ["archived", "staged"])
def test_withdrawn_choices_invalidate_the_review(
    gang, escort, guard, weapons, implicit, target, withdrawal
):
    from n26.core.group_hire import review_group
    from n26.core.operations import Refusal

    group = a.create_option_group(guard, "Starting weapon")
    for option in weapons:
        a.revise(option, group=group)
    if implicit:
        escort.choices = tuple(
            MemberChoice(choice.line, choice.ordinal, ()) for choice in escort.choices
        )
    escort.revision = review_group(
        gang, gang.owner, escort.source, escort.offer, escort.choices
    ).revision
    a.revise(group if target == "group" else weapons[0], **{withdrawal: True})
    with pytest.raises((UnavailableHire, Refusal)):
        recruit(gang, escort)
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    assert_reconciled(gang)


def test_a_live_only_offer_uses_the_same_default_for_staff_and_players(
    gang, escort, weapons
):
    from dataclasses import replace

    from n26.core.group_hire import review_group

    rifle, pistol = weapons
    a.stage(rifle)
    gang.owner.is_staff = True
    escort.offer = replace(escort.offer, allow_staged=False)
    escort.choices = tuple(
        MemberChoice(choice.line, choice.ordinal, ()) for choice in escort.choices
    )
    escort.revision = review_group(
        gang, gang.owner, escort.source, escort.offer, escort.choices
    ).revision
    receipt = recruit(gang, escort)
    for member in receipt.members.all():
        assert member.starting_kit["sets"][0]["id"] == str(pistol.default_set_id)
    assert_reconciled(gang)


def test_tied_options_keep_the_same_default_in_the_list_and_review(
    gang, escort, weapons, monkeypatch
):
    from n26.core.alliances import _delegations
    from n26.core.group_hire import review_group
    from n26.library.models import Option

    first, second = sorted(weapons, key=lambda option: option.pk)
    a.revise(second, position=first.position)
    # Two query plans may return tied positions in either order. Simulate
    # both without depending on PostgreSQL's choice of index.
    results = []
    choices = tuple(
        MemberChoice(choice.line, choice.ordinal, ()) for choice in escort.choices
    )
    for tie in ("pk", "-pk"):
        monkeypatch.setattr(Option._meta, "ordering", ["position", tie])
        fighters = _delegations(gang, [escort.group.pk])[escort.group.pk]
        review = review_group(gang, gang.owner, escort.source, escort.offer, choices)
        results.append((fighters, review.revision))
    assert results[0] == results[1]
    fighters, _ = results[0]
    options = fighters[0]["groups"][0]["options"]
    assert [row["key"] for row in options if row["default"]] == [str(first.pk)]


def test_review_cost_does_not_scale_with_copies(gang, escort):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.core.group_hire import review_group

    def cost(choices):
        with CaptureQueriesContext(connection) as captured:
            review_group(gang, gang.owner, escort.source, escort.offer, choices)
        return len(captured)

    cost(escort.choices)
    two = cost(escort.choices)
    a.revise(escort.line, quantity=8)
    eight = tuple(
        MemberChoice(str(escort.line.pk), i, escort.choices[i % 2].options)
        for i in range(1, 9)
    )
    assert cost(eight) == two


def test_intake_gate_rolls_back_members_and_kit(gang, escort):
    from gyrinx.site.models import FeatureFlag
    from n26.core.models import GroupIntake
    from n26.core.operations import Refusal
    from n26.flags import GROUP_INTAKES

    FeatureFlag.objects.filter(slug=GROUP_INTAKES).delete()
    with pytest.raises(Refusal, match="not available"):
        recruit(gang, escort)
    assert not GroupIntake.objects.filter(gang=gang).exists()
    assert not Miniature.objects.filter(membership__gang=gang).exists()
    gang.refresh_from_db()
    assert_reconciled(gang)
