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


@pytest.mark.parametrize("override", [None, 35])
def test_a_role_never_increases_the_hire_rating(gang, guard, role, override):
    a.revise(role.pick, rating_contribution=25)
    a.revise(role.slot, pick_rating_override=override)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", role=role)
    chosen = visitor.assignments.get(pickable=role.pick)
    assert chosen.ledger_entry.rating_contribution == 0
    visitor.refresh_from_db()
    gang.refresh_from_db()
    assert visitor.rating == gang.rating == guard.price
    assert_reconciled(gang)


@pytest.mark.usefixtures("counter_tracking")
def test_role_effects_change_the_profiles_existing_counter(gang, guard, role):
    counter = a.create_counter("XP")
    a.add_built_in(guard, counter, amount=3)
    a.modifier(
        "Starting experience",
        a.targets_model(),
        a.op_changes_counter(counter, "add", 2),
        attach_to=role.pick,
    )
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", role=role)
    held = Assignment.objects.get(miniature=visitor, counter=counter)
    assert held.counter_value.value == 5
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


@pytest.fixture
def policies(db):
    from gyrinx.site.models import Availability, FeatureFlag
    from n26.flags import HIRE_POLICIES

    return FeatureFlag.objects.create(
        slug=HIRE_POLICIES, availability=Availability.EVERYONE
    )


def test_policy_creation_waits_for_rollout(client, owner, role):
    from django.core.exceptions import ValidationError

    owner.is_staff = True
    owner.save(update_fields=["is_staff"])
    client.force_login(owner)
    assert client.get("/n26/authoring/hire-policy/new/").status_code == 404
    with pytest.raises(ValidationError, match="not available"):
        a.hire_policy(role.pick, prevent_departure=True)


@pytest.mark.usefixtures("policies")
@pytest.mark.parametrize("kind", ["delete", "refund"])
def test_a_role_can_protect_the_shared_purchase(
    client, gang, guard, role, kind, make_statline
):
    from django.urls import reverse

    from n26.core.card_departures import review_selection
    from n26.core.departure import departure_for
    from n26.core.operations import Refusal
    from n26.core.render import roster
    from n26.tests.test_react_helpers import fighter_edit_props, island_props

    make_statline(guard)
    a.hire_policy(role.pick, prevent_departure=True)
    contract = a.create_rule("Contract")
    with operation(gang, actor=gang.owner) as op:
        source = op.assign(contract, gang=gang, paid=50)
        fighters = [
            op.hire(
                guard,
                name,
                role=role if name == "One" else None,
                caused_by=source,
                paid=0,
            )
            for name in ("One", "Two")
        ]
        regular = op.hire(guard, "Three")
    fighter = fighters[0]
    client.force_login(gang.owner)
    client.post(reverse(f"n26-{kind}-fighter", args=[fighter.pk]), {"kit": "stash"})
    source.refresh_from_db()
    gang.refresh_from_db()
    assert not source.archived
    assert gang.credits == 100
    assert (
        Miniature.objects.filter(
            membership__gang=gang, membership__archived=False
        ).count()
        == 3
    )
    assert not Assignment.objects.filter(stash=gang.stash, archived=False).exists()
    assert_reconciled(gang)
    with pytest.raises(Refusal):
        departure_for(fighter)
    assert departure_for(regular).anchor == regular.membership

    sheet = reverse("n26-gang", args=[gang.pk])
    props = island_props(client.get(sheet), "gang-sheet")
    cards = props["members"]
    layout = props["layout"]
    assert set(layout["protected"]) == {str(member.pk) for member in fighters}
    assert layout["refundable"] == [str(regular.pk)]
    with pytest.raises(Refusal, match="recruitment role"):
        review_selection(
            gang,
            roster(gang),
            [(str(member.pk), kind, "with") for member in (regular, fighter)],
        )
    links = {item["href"] for card in cards for item in card["menu"]["items"]}
    assert f"{sheet}?{kind}={regular.pk}" in links
    for member in fighters:
        assert f"{sheet}?{kind}={member.pk}" not in links
        edit = client.get(reverse("n26-edit-fighter", args=[member.pk]))
        assert f"{sheet}?{kind}={member.pk}" not in {
            item["href"] for item in fighter_edit_props(edit)["menu"]
        }


@pytest.mark.usefixtures("policies")
def test_a_carrier_cannot_remove_a_protected_hire_with_their_kit(gang, guard, role):
    from n26.core.departure import departure_for, protected_model_ids
    from n26.core.operations import Refusal

    a.hire_policy(role.pick, prevent_departure=True)
    with operation(gang, actor=gang.owner) as op:
        carrier = op.hire(guard, "Carrier")
        item = op.buy(carrier, thing=a.create_wargear("Beacon"), paid=10)
        visitor = op.hire(guard, "Visitor", role=role, caused_by=item, paid=0)
    with pytest.raises(Refusal, match="recruitment role"):
        departure_for(carrier)
    assert protected_model_ids(gang) == {str(carrier.pk), str(visitor.pk)}


def test_staff_can_set_the_departure_rule(client, role, owner, policies):
    from n26.library.models import HirePolicy

    path = "/n26/authoring/hire-policy/"
    data = {"role": str(role.pick.pk), "prevent_departure": "on"}
    client.force_login(owner)
    client.post(f"{path}new/", data)
    assert not HirePolicy.objects.exists()
    owner.is_staff = True
    owner.save(update_fields=["is_staff"])
    client.force_login(owner)
    assert client.get(f"{path}new/").status_code == 200
    assert client.post(f"{path}new/", data).status_code == 302
    policy = HirePolicy.objects.get(role=role.pick)
    assert policy.prevent_departure
    assert role.pick.name in client.get(path).content.decode()
    detail = f"{path}{policy.pk}/"
    assert client.get(detail).status_code == 200
    assert client.post(detail, {"act": "edit"}).status_code == 302
    policy.refresh_from_db()
    assert not policy.prevent_departure


@pytest.mark.usefixtures("policies")
def test_departure_lookup_batches_the_roster(
    gang, guard, role, django_assert_num_queries
):
    from n26.core.departure import protected_model_ids

    a.hire_policy(role.pick, prevent_departure=True)
    with operation(gang, actor=gang.owner) as op:
        visitors = [op.hire(guard, str(n), paid=0, role=role) for n in range(5)]
        op.hire(guard, "Regular")
    with django_assert_num_queries(3):
        assert protected_model_ids(gang) == {str(model.pk) for model in visitors}


def test_a_builtin_choice_does_not_make_the_model_a_delegate(
    gang, guard, role, policies
):
    from n26.core.departure import protected_model_ids

    a.hire_policy(role.pick, prevent_departure=True)
    a.add_built_in(guard, role.slot, default_pickable=role.pick)
    with operation(gang, actor=gang.owner) as op:
        regular = op.hire(guard, "Regular")
        visitor = op.hire(guard, "Visitor", role=role, paid=0)
    assert Assignment.objects.filter(miniature=regular, pickable=role.pick).exists()
    assert protected_model_ids(gang) == {str(visitor.pk)}


@pytest.mark.usefixtures("policies", "counter_tracking")
def test_role_blocks_earned_xp_even_with_a_profile_counter(
    gang, guard, role, make_statline
):
    from uuid import uuid4

    from n26.core.model_card_commands import tally_step
    from n26.core.post_battle import preview_report, start_report

    make_statline(guard)
    xp = a.create_counter("XP")
    a.add_built_in(guard, xp)
    a.hire_policy(role.pick, prevent_xp=True)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", paid=0, role=role)
        regular = op.hire(guard, "Regular")
    report = start_report(gang, actor=gang.owner, request_key=uuid4())
    payload = {
        "participation_confirmed": True,
        "models": [
            {"id": str(model.pk), "participated": True, "xp": 2}
            for model in (visitor, regular)
        ],
    }
    plan = preview_report(report, actor=gang.owner, payload=payload)
    results = {result.id: result for result in plan.models}
    assert not results[str(visitor.pk)].xp_available
    assert results[str(regular.pk)].xp_available
    assert not plan.valid
    payload["models"][0]["xp"] = 0
    assert preview_report(report, actor=gang.owner, payload=payload).valid
    for model in (visitor, regular):
        held = Assignment.objects.get(miniature=model, counter=xp)
        outcome = tally_step(gang, gang.owner, str(held.pk), {"change": "1"})
        assert bool(outcome.refused) == (model == visitor)
    assert_reconciled(gang)


@pytest.mark.usefixtures("policies", "counter_tracking")
@pytest.mark.parametrize("prior", ["award", "loss", "gain"])
def test_a_new_restriction_still_allows_reversing_prior_xp(
    gang, guard, role, make_statline, prior
):
    from uuid import uuid4

    from n26.core.post_battle import (
        apply_report,
        preview_report,
        save_draft,
        start_correction,
        start_report,
    )

    make_statline(guard)
    xp = a.create_counter("XP")
    a.add_built_in(guard, xp, amount=3)
    kind = a.create_slot_type("XP result", is_lasting_effect=True)
    picks = {
        name: a.create_pickable(
            name,
            kind,
            effects=[(a.targets_model(), a.op_changes_counter(xp, mode, amount))],
        )
        for name, mode, amount in [
            ("loss", "subtract", 1),
            ("gain", "add", 2),
            ("replacement", "add", 1),
        ]
    }
    table = a.create_picklist("Results", kind, members=list(picks.values()))
    slot = a.create_slot("Result", kind, table, min_picks=0, max_picks=10)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", paid=0, role=role)
        op.assign(slot, miniature=visitor)
    report = start_report(gang, actor=gang.owner, request_key=uuid4())
    offered = preview_report(report, actor=gang.owner).models[0].effect_slots[0]

    def award(value, effect=None):
        effects = []
        if effect:
            effects.append(
                {
                    "id": str(uuid4()),
                    "slot": offered.key,
                    "pick": str(picks[effect].pk),
                    "choices": {},
                }
            )
        return {
            "participation_confirmed": True,
            "models": [
                {
                    "id": str(visitor.pk),
                    "participated": True,
                    "xp": value,
                    "effects": effects,
                }
            ],
        }

    def apply(draft, value, effect=None):
        saved = save_draft(
            draft,
            actor=gang.owner,
            generation=draft.generation,
            revision=draft.draft_revision,
            payload=award(value, effect),
        )
        preview = preview_report(saved, actor=gang.owner)
        assert preview.valid, preview.errors
        apply_report(
            saved,
            actor=gang.owner,
            generation=saved.generation,
            revision=saved.draft_revision,
            submission_key=uuid4(),
            review=preview.review,
        )

    if prior == "award":
        apply(report, 2)
    else:
        apply(report, 0, prior)
    a.hire_policy(role.pick, prevent_xp=True)
    correction = start_correction(report, actor=gang.owner)
    assert not preview_report(correction, actor=gang.owner, payload=award(3)).valid
    assert not preview_report(
        correction, actor=gang.owner, payload=award(0, "replacement")
    ).valid
    apply(correction, 0)
    held = Assignment.objects.get(miniature=visitor, counter=xp)
    assert held.counter_value.value == 3
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.usefixtures("policies", "counter_tracking")
def test_clear_picks_action_keeps_the_recruitment_role(gang, guard, role):
    from uuid import uuid4

    from n26.core.hire_policy import xp_restricted_ids

    a.hire_policy(role.pick, prevent_xp=True)
    kind = role.slot.slot_type
    other = a.create_pickable("Temporary role", kind)
    menu = a.create_picklist("Temporary roles", kind, members=[other])
    slot = a.create_slot("Temporary assignment", kind, menu)
    outcome = a.create_outcome("Clear roles", a.apply_changes(a.remove_picks(kind)))
    action = a.create_action(
        "Report for duty",
        "recruitment",
        outcomes=[outcome],
        allowance_rule=a.recruitment_allowance_rule(),
    )
    a.add_built_in(guard, action)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", role=role)
        anchor = op.assign(slot, miniature=visitor)
        picked = op.choose(anchor, other, slot=slot)
        record = op.start_action(visitor, action, uuid4())
        record = op.review_action(record, outcome=outcome)
        assert record.review["target"][0]["removed_count"] == 1
        assert record.review["target"][0]["assignments"] == [str(picked.pk)]
        op.complete_action(
            record, revision=record.revision, review=record.review, outcome=outcome
        )
    picked.refresh_from_db()
    assert picked.archived
    assert xp_restricted_ids(gang) == {str(visitor.pk)}


@pytest.mark.usefixtures("policies", "counter_tracking")
def test_post_cycle_restriction_applies_to_resumed_and_new_actions(
    gang, guard, role, make_statline, client
):
    from uuid import uuid4

    from django.urls import reverse

    from n26.core.action_flow import available_action_names
    from n26.core.hire_policy import POST_CYCLE_HOLD
    from n26.core.models import ActionRecord
    from n26.core.operations import Refusal
    from n26.core.render import build_model_card
    from n26.tests.test_react_helpers import fighter_edit_props

    make_statline(guard)
    counter = a.create_counter("Favours")
    outcome = a.create_outcome("Call in a favour", a.record_action())
    action = a.create_action(
        "Contact patron",
        "post_cycle",
        outcomes=[outcome],
        use_price=[
            {"resource": "counter", "payer": "fighter", "counter": counter, "amount": 1}
        ],
    )
    a.add_built_in(guard, counter, amount=2)
    a.add_built_in(guard, action)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", paid=0, role=role)
        regular = op.hire(guard, "Regular")
        key = uuid4()
        draft = op.start_action(visitor, action, key)
        op.start_action(regular, action, uuid4())
        reviewed = op.review_action(draft, outcome=outcome)
    policy = a.hire_policy(role.pick, prevent_post_cycle_actions=True)
    cards = [build_model_card(model) for model in (visitor, regular)]
    offers = available_action_names(gang, cards)
    assert action.name in offers[str(regular.pk)]
    assert not offers.get(str(visitor.pk))
    client.force_login(gang.owner)
    page = client.get(reverse("n26-edit-fighter", args=[visitor.pk]))

    assert str(fighter_edit_props(page)).count(POST_CYCLE_HOLD) == 1
    for request_key in (key, uuid4()):
        with pytest.raises(Refusal, match="post-cycle"):
            with operation(gang, actor=gang.owner) as op:
                op.start_action(visitor, action, request_key)
    with pytest.raises(Refusal, match="post-cycle"):
        with operation(gang, actor=gang.owner) as op:
            op.complete_action(
                reviewed,
                revision=reviewed.revision,
                review=reviewed.review,
                outcome=outcome,
            )
    reviewed.refresh_from_db()
    assert reviewed.state == ActionRecord.State.STARTED
    a.revise(policy, prevent_post_cycle_actions=False)
    with operation(gang, actor=gang.owner) as op:
        resumed = op.start_action(visitor, action, key)
        assert resumed.pk == reviewed.pk
        result = op.complete_action(
            resumed, revision=resumed.revision, review=resumed.review, outcome=outcome
        )
    assert result.state == ActionRecord.State.COMPLETED
    assert_reconciled(gang)


@pytest.mark.usefixtures("policies", "counter_tracking")
def test_paused_rank_draft_cannot_be_filled_through_ordinary_slot(
    gang, guard, role, make_statline, client, monkeypatch
):
    from types import SimpleNamespace

    from django.urls import reverse

    from n26.core.operations import Refusal
    from n26.core.progression import progression_for
    from n26.library.models import Skill
    from n26.tests.sandbox.test_action_workflow import issued
    from n26.tests.sandbox.test_advancement_action_flows import (
        _load_rolls,
        _post_roll,
        _start,
    )

    make_statline(guard)
    kind = a.create_slot_type("Advancement")
    skill = a.create_skill("Dodge")
    result = a.create_pickable(
        "Advance",
        kind,
        effects=[(a.targets_model(), a.ef_offers_choice(Skill, label="Skill"))],
    )
    table = a.create_picklist("Results", kind, dice="2d6", roll_selects="threshold")
    a.add_picklist_member(table, result, position=0, roll_low=2)
    slot = a.create_slot("Advancement", kind, table)
    outcome = a.create_outcome("Advance", a.resolve_advancement(slot))
    xp = a.create_counter("XP")
    ranks = a.create_rank_table("Ranks", xp, thresholds=[4])
    action = a.create_action(
        "Advance",
        "post_cycle",
        outcomes=[outcome],
        allowance_rule=a.rank_allowance_rule(xp),
    )
    with operation(gang, actor=gang.owner) as op:
        fighter = op.hire(guard, "Visitor", paid=0, role=role)
        op.assign(action, miniature=fighter)
        op.assign(ranks, miniature=fighter)
        counter = op.assign(xp, miniature=fighter)
        op.open_counter(counter, 0)
        op.tally(counter, 4)
    use = SimpleNamespace(
        owner=gang.owner,
        gang=gang,
        fighter=fighter,
        action=action,
        outcome=outcome,
        allowance=ActionAllowance.objects.get(fighter=fighter, threshold=4),
    )
    _load_rolls(monkeypatch, 12)
    client.force_login(gang.owner)
    policy = a.hire_policy(role.pick, prevent_post_cycle_actions=False)
    start = reverse("n26-action-start", args=[fighter.pk, action.pk])
    props, body = issued(client, start)
    a.revise(policy, prevent_post_cycle_actions=True)
    assert "cannot take post-cycle" in str(
        client.post(props["commandHref"], body).json()["errors"]
    )
    a.revise(policy, prevent_post_cycle_actions=False)
    record = _start(client, use)
    select = reverse("n26-action-flow", args=[fighter.pk, record.pk, "choose"])
    props, body = issued(client, select)
    a.revise(policy, prevent_post_cycle_actions=True)
    assert "cannot take post-cycle" in str(
        client.post(props["commandHref"], body).json()["errors"]
    )
    a.revise(policy, prevent_post_cycle_actions=False)
    _post_roll(client, use, record)
    anchor = record.advancement_selection.slot_assignment
    a.revise(policy, prevent_post_cycle_actions=True)
    with pytest.raises(Refusal, match="cannot take post-cycle"):
        with operation(gang, actor=gang.owner) as op:
            op.choose(anchor, result)
    assert progression_for(fighter).history[0].state == "on_hold"
    a.revise(policy, prevent_post_cycle_actions=False)
    with operation(gang, actor=gang.owner) as op:
        pick = op.choose(anchor, result)
    a.revise(policy, prevent_post_cycle_actions=True)
    with pytest.raises(Refusal, match="cannot take post-cycle"):
        with operation(gang, actor=gang.owner) as op:
            op.choose(pick, skill)
    a.revise(policy, prevent_post_cycle_actions=False)
    with operation(gang, actor=gang.owner) as op:
        op.choose(pick, skill)
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.usefixtures("policies")
def test_role_keeps_starting_kit_and_blocks_later_changes(
    gang, guard, role, make_statline, client
):
    from django.urls import reverse

    from n26.core.operations import Refusal
    from n26.tests.test_react_helpers import island_props

    make_statline(guard)
    rifle = a.create_weapon("Rifle", profiles=[("Attack", 0)])
    pistol = a.create_weapon("Pistol", profiles=[("Attack", 0)])
    first = a.offer_option(guard, "Rifle", price=0, thing=rifle)
    second = a.offer_option(guard, "Pistol", price=0, thing=pistol)
    policy = a.hire_policy(role.pick, prevent_equipment_changes=True)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", paid=0, role=role, option=first.default_set)
        regular = op.hire(guard, "Regular", option=first.default_set)
        spare = op.buy(regular, thing=pistol, paid=10)
    issued = visitor.assignments.get(weapon=rifle)
    for attempt in (
        lambda op: op.buy(visitor, thing=pistol, paid=10),
        lambda op: op.reassign(issued, gang.stash),
        lambda op: op.reassign(spare, visitor),
        lambda op: op.rechoose(visitor.membership, option=second.default_set),
        lambda op: op.refund(issued),
        lambda op: op.sell(issued),
    ):
        with pytest.raises(Refusal, match="equipment"):
            with operation(gang, actor=gang.owner) as op:
                attempt(op)
    issued.refresh_from_db()
    assert not issued.archived and issued.miniature_root_id == visitor.pk
    client.force_login(gang.owner)
    sheet = client.get(reverse("n26-gang", args=[gang.pk]))
    members = island_props(sheet, "gang-sheet")["members"]
    assert [row["equipHref"] for row in members if row["equipHref"]] == [
        reverse("n26-equip", args=[regular.pk])
    ]
    assert reverse("n26-equip", args=[visitor.pk]) not in sheet.content.decode()
    assert reverse("n26-equip", args=[regular.pk]) in sheet.content.decode()
    for page in ("n26-equip", "n26-fighter-options"):
        assert client.get(reverse(page, args=[visitor.pk])).status_code == 404
        assert client.get(reverse(page, args=[regular.pk])).status_code == 200
    for view in ("n26-equip", "n26-equip-fighter-display", "n26-fighter-options"):
        address = reverse(view, args=[visitor.pk])
        response = client.get(address, {"recover": "1"})
        assert response.status_code == 200
        props = (
            response.json()["page"]
            if view.endswith("display")
            else island_props(response, "fighter-edit")
        )
        assert props["csrfToken"] and props["recoveryKey"]
        if view == "n26-fighter-options":
            assert props["recoveryOnly"] and props["equipmentFixed"]
            assert props["groups"] == []
        else:
            assert props["sections"] == props["scopeTabs"] == []
            assert not props["dialog"]
    a.revise(policy, prevent_equipment_changes=False)
    with operation(gang, actor=gang.owner) as op:
        op.reassign(spare, visitor)
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.usefixtures("policies")
def test_live_equipment_policy_preserves_receipts_and_blocks_accessory_transfers(
    gang, guard, role
):
    from uuid import uuid4

    from django.http import QueryDict

    from n26.core.models import LedgerEvent
    from n26.core.owned_actions import change

    gun = a.create_weapon("Autogun", price=35)
    sight = a.create_weapon_accessory("Sight", price=10, staged=False)
    with operation(gang, actor=gang.owner) as op:
        visitor = op.hire(guard, "Visitor", role=role, paid=0)
        weapon = op.buy(visitor, thing=gun)
        spare = op.buy(gang.stash, thing=sight)
    data = QueryDict(mutable=True)
    data.update({"request_key": str(uuid4()), "accessory": str(sight.pk)})
    args = gang, gang.owner, "accessorise", str(weapon.pk)
    assert change(*args, data, require_key=True).changed
    count = LedgerEvent.objects.filter(gang=gang).count()
    a.hire_policy(role.pick, prevent_equipment_changes=True)
    assert change(*args, data, require_key=True).replayed
    data["request_key"] = str(uuid4())
    assert "equipment" in change(*args, data, require_key=True).refused
    transfer = QueryDict(mutable=True)
    transfer.update(
        {"request_key": str(uuid4()), "to": "weapon", "weapon": str(weapon.pk)}
    )
    refused = change(
        gang, gang.owner, "reassign", str(spare.pk), transfer, require_key=True
    )
    assert "equipment" in refused.refused
    for action in ("sell", "refund", "remove"):
        request = QueryDict(mutable=True)
        request["request_key"] = str(uuid4())
        result = change(
            gang, gang.owner, action, str(weapon.pk), request, require_key=True
        )
        assert "equipment" in result.refused
    assert LedgerEvent.objects.filter(gang=gang).count() == count
    assert Assignment.objects.filter(parent=weapon, weapon_accessory=sight).count() == 1
    gang.refresh_from_db()
    assert_reconciled(gang)
