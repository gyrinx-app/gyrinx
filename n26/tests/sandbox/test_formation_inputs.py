"""A purchase and its required choices stand or fail together."""

from dataclasses import replace

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core.campaigns import campaign_operation
from n26.core.card import build_card, build_modifier_index, carriers
from n26.core.effects import compute
from n26.core.formation_inputs import (
    FighterTargets,
    FormationInput,
    HoldingTargets,
    apply_formation,
    review_formation,
)
from n26.core.models import Assignment, LedgerEvent, Reason
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.library import authoring as a
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import (
    add_asset,
    assign,
    assign_asset,
    found_campaign,
    found_gang,
    hire,
    join_campaign,
    remove,
    unassign_asset,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("Lookouts", gang_type, owner=owner, budget=300)


@pytest.fixture
@library_setup
def offer(gang):
    kind = a.create_slot_type("Patron")
    patron = a.create_pickable("Harbour master", kind)
    choices = a.create_picklist("Patrons", kind, members=[patron])
    slot = a.create_slot("Patron", kind, choices, assigned_to="gang")
    anchor = assign(slot, gang=gang)
    return (anchor, patron)


@pytest.fixture
@library_setup
def relic(offer):
    kind = a.create_slot_type("Relic")
    first = a.create_pickable("Lens", kind, summary="Use before the battle.")
    second = a.create_pickable("Sigil", kind)
    staged = a.create_pickable("Cloak", kind, staged=True)
    choices = a.create_picklist(
        "Relics", kind, members=[second, (first, "Glass lens"), staged]
    )
    slot = a.create_slot("Relic", kind, choices, assigned_to="gang")
    grant = a.modifier(
        "Pick a relic", a.targets_gang(), a.ef_adds(slot), attach_to=offer[1]
    )
    return FormationInput("relic", "Which relic?", slot), first, second, grant


def _purchase(gang, offer, inputs, selections, revision, *, actor=None):
    anchor, pick = offer
    with operation(gang, actor=actor or gang.owner) as op:
        bought = op.assign(
            pick,
            gang=gang,
            caused_by=anchor,
            chosen_for=anchor,
            chosen_for_slot=anchor.slot,
            paid=100,
            reason=Reason.BOUGHT,
        )
        return apply_formation(op, bought, inputs, selections, revision)


def _unchanged(gang):
    gang.refresh_from_db()
    assert gang.credits == 300
    assert not Assignment.objects.filter(
        gang_root=gang, pickable__isnull=False
    ).exists()
    assert_reconciled(gang)


class TestFixedChoices:
    """Offer only live members of the granted slot, in list order."""

    def test_record_only_picks_cannot_fill_a_required_slot(self, gang, offer, relic):
        question, first, _, _ = relic
        a.revise(first, record_only=True)
        with pytest.raises(Refusal, match="available options"):
            review_formation(
                gang, gang.owner, offer[1], [question], {"relic": [str(first.pk)]}
            )
        _unchanged(gang)

    def test_only_repeatable_slots_can_select_one_option_twice(
        self, gang, offer, relic
    ):
        question, first, _, _ = relic
        slot = question.source
        a.revise(slot.slot_type, allows_repeats=False)
        a.revise(slot, min_picks=2, max_picks=2)
        choices = {"relic": [str(first.pk)] * 2}
        with pytest.raises(Refusal, match="available options"):
            review_formation(gang, gang.owner, offer[1], [question], choices)
        a.revise(slot.slot_type, allows_repeats=True)
        result = review_formation(gang, gang.owner, offer[1], [question], choices)
        assert result.complete
        selected = _purchase(gang, offer, [question], choices, result.revision)
        assert [row.pickable_id for row in selected["relic"]] == [first.pk, first.pk]
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_preview_and_cancellation_leave_the_journal_alone(self, gang, offer, relic):
        question, first, second, _ = relic
        before = LedgerEvent.objects.filter(gang=gang).count()
        review = review_formation(gang, gang.owner, offer[1], [question], {})
        assert not review.complete
        assert [(x.key, x.label) for x in review.questions[0].options] == [
            (str(second.pk), "Sigil"),
            (str(first.pk), "Glass lens"),
        ]
        assert review.questions[0].options[1].summary == "Use before the battle."
        with pytest.raises(Refusal, match="required"):
            review_formation(
                gang, gang.owner, offer[1], [question], {}, require_complete=True
            )
        with pytest.raises(Refusal):
            _purchase(gang, offer, [question], {}, review.revision)
        assert LedgerEvent.objects.filter(gang=gang).count() == before
        _unchanged(gang)

    def test_the_pick_leaves_with_its_paid_source(self, gang, offer, relic):
        question, first, _, _ = relic
        chosen = {"relic": [str(first.pk)]}
        review = review_formation(
            gang, gang.owner, offer[1], [question], chosen, require_complete=True
        )
        resolved = _purchase(gang, offer, [question], chosen, review.revision)
        (picked,) = resolved["relic"]
        assert picked.pickable == first
        assert picked.chosen_for_slot == question.source
        assert picked.chosen_for == picked.caused_by
        assert picked.caused_by.pickable == offer[1]
        assert picked.gang == gang
        gang.refresh_from_db()
        assert gang.credits == 200
        assert_reconciled(gang)
        remove(picked.caused_by)
        picked.refresh_from_db()
        gang.refresh_from_db()
        assert picked.archived
        assert gang.rating == 0
        assert_reconciled(gang)

    def test_an_off_list_pick_and_a_reused_revision_cannot_be_submitted(
        self, gang, offer, relic
    ):
        question, first, second, _ = relic
        chosen = {"relic": [str(first.pk)]}
        review = review_formation(gang, gang.owner, offer[1], [question], chosen)
        off_list = a.create_pickable("Coin", first.slot_type)
        for invalid in (
            {"relic": [str(off_list.pk)]},
            {"relic": [str(second.pk)]},
            {"relic": [str(first.pk)] * 2},
            {"unknown": []},
            {"relic": str(first.pk)},
        ):
            with pytest.raises(Refusal):
                _purchase(gang, offer, [question], invalid, review.revision)
        _unchanged(gang)

    def test_only_the_gang_owner_can_confirm(self, gang, offer, relic):
        question, first, _, _ = relic
        chosen = {"relic": [str(first.pk)]}
        review = review_formation(gang, gang.owner, offer[1], [question], chosen)
        with pytest.raises(Refusal, match="owner"):
            _purchase(
                gang,
                offer,
                [question],
                chosen,
                review.revision,
                actor=User.objects.create_user("visitor"),
            )
        _unchanged(gang)

    @pytest.mark.parametrize("change", ["withdraw", "stage", "wrong_pack", "edit"])
    def test_changed_choices_cancel_the_purchase(
        self, gang, offer, relic, change, other_pack
    ):
        question, first, _, grant = relic
        chosen = {"relic": [str(first.pk)]}
        review = review_formation(gang, gang.owner, offer[1], [question], chosen)
        if change == "withdraw":
            a.detach_modifier(offer[1], grant)
        elif change == "stage":
            a.revise(first, staged=True)
        elif change == "wrong_pack":
            a.revise(first, pack=other_pack)
        else:
            a.revise(first, summary="Use after the battle.")
        with pytest.raises(Refusal):
            _purchase(gang, offer, [question], chosen, review.revision)
        _unchanged(gang)


@pytest.fixture
@library_setup
def power_offer(offer, gang_type, person_type):
    wyrd = a.create_subtype("Wyrd")
    reader = a.create_profile("Reader", person_type, gang_type)
    a.modifier("Reader subtype", a.targets_model(), a.ef_adds(wyrd), attach_to=reader)
    rival = a.create_profile("Rival", person_type, gang_type)
    known = a.create_power("Sight")
    extra = a.create_power("Echo", usable_by_subtypes=[wyrd])
    unavailable = a.create_power("Vortex", usable_by_profiles=[rival])
    kind = a.create_slot_type("Extra power")
    options = [
        a.create_pickable(
            power.name, kind, effects=[(a.targets_model(), a.ef_adds(power))]
        )
        for power in (known, extra, unavailable)
    ]
    choices = a.create_picklist("Powers", kind, members=options)
    slot = a.create_slot("Power", kind, choices)
    a.modifier(
        "Extra power",
        a.targets_every_model(a.has_subtypes(wyrd)),
        a.ef_adds(slot),
        attach_to=offer[1],
    )
    inputs = (
        FormationInput("who", "Which fighter?", FighterTargets(wyrd)),
        FormationInput("power", "Which power?", slot, target_key="who"),
    )
    return inputs, reader, rival, known, extra, options[1]


class TestLiveFighters:
    """Use current roster facts and bind each grant to the selected model."""

    def test_recomposed_power_invalidates_the_accepted_review(
        self, gang, offer, power_offer
    ):
        inputs, reader, _, _, _, pick = power_offer
        fighter = hire(gang, reader, "Ash")
        choice = {"who": [str(fighter.pk)], "power": [str(pick.pk)]}
        review = review_formation(gang, gang.owner, offer[1], inputs, choice)
        modifier = pick.modifiers.get()
        a.recompose_modifier(
            modifier,
            modifier.name,
            a.targets_model(),
            a.ef_adds(a.create_power("Mirror")),
        )
        with pytest.raises(Refusal, match="changed"):
            _purchase(gang, offer, inputs, choice, review.revision)
        _unchanged(gang)

    def test_only_powers_in_a_fighters_placed_sets_are_available(
        self, gang, offer, power_offer
    ):
        inputs, reader, _, blocked, extra, pick = power_offer
        core = a.create_category("Disciplines", "Core")
        other = a.create_category("Disciplines", "Other")
        a.revise(extra, category=core, position=1)
        a.revise(blocked, category=other, position=1)
        section = a.add_section(a.create_collection("Training"), "Secondary")
        grant = a.modifier(
            "Reader training",
            a.targets_model(),
            a.ef_places(core, section),
            attach_to=reader,
        )
        fighter = hire(gang, reader, "Ash")
        choice = {"who": [str(fighter.pk)], "power": [str(pick.pk)]}
        review = review_formation(gang, gang.owner, offer[1], inputs, choice)
        assert [option.label for option in review.questions[1].options] == ["Echo"]
        forbidden = (
            inputs[1]
            .source.picklist.available_members()
            .get(pickable__name=blocked.name)
        )
        with pytest.raises(Refusal):
            review_formation(
                gang,
                gang.owner,
                offer[1],
                inputs,
                choice | {"power": [str(forbidden.pickable_id)]},
            )
        a.detach_modifier(reader, grant)
        with pytest.raises(Refusal):
            _purchase(gang, offer, inputs, choice, review.revision)
        _unchanged(gang)

    def test_the_selected_fighter_keeps_their_own_power_on_removal(
        self, gang, offer, power_offer
    ):
        inputs, reader, rival, known, extra, pick = power_offer
        fighter = hire(gang, reader, "Ash")
        hire(gang, rival, "Joss")
        permanent = assign(known, miniature=fighter)
        chosen = {"who": [str(fighter.pk)], "power": [str(pick.pk)]}
        review = review_formation(gang, gang.owner, offer[1], inputs, chosen)
        assert [
            [o.label for o in question.options] for question in review.questions
        ] == [["Ash"], ["Echo"]]
        resolved = _purchase(gang, offer, inputs, chosen, review.revision)
        assert resolved["who"] == (fighter,)
        (granted,) = resolved["power"]
        assert granted.miniature == fighter
        assert granted.ledger_entry.rating_contribution == 0
        card = build_card(fighter)
        assert [
            c.thing for c in compute(card, build_modifier_index(carriers(card))).powers
        ] == [extra]
        remove(granted.caused_by)
        permanent.refresh_from_db()
        gang.refresh_from_db()
        assert not permanent.archived
        card = build_card(fighter)
        assert not compute(card, build_modifier_index(carriers(card))).powers
        assert_reconciled(gang)

    def test_no_eligible_fighter_means_no_charge(self, gang, offer, power_offer):
        inputs, reader, rival, _, _, pick = power_offer
        outsider = hire(gang, rival, "Joss")
        dead = hire(gang, reader, "Ash")
        with operation(gang, actor=gang.owner) as op:
            op.set_status(dead, Status.DEAD)
        review = review_formation(gang, gang.owner, offer[1], inputs, {})
        assert not review.complete
        assert not review.questions[0].options
        for model in (dead, outsider):
            with pytest.raises(Refusal):
                _purchase(
                    gang,
                    offer,
                    inputs,
                    {"who": [str(model.pk)], "power": [str(pick.pk)]},
                    review.revision,
                )
        _unchanged(gang)

    def test_a_dependent_slot_requires_an_earlier_required_target(
        self, gang, offer, power_offer
    ):
        (who, power), *_ = power_offer
        for invalid in (
            (power, who),
            (who, who),
            (replace(who, required=False), power),
            (who, power, replace(power, key="again")),
        ):
            with pytest.raises(ValueError):
                review_formation(gang, gang.owner, offer[1], invalid, {})
        _unchanged(gang)

    def test_a_newly_known_power_invalidates_the_review(self, gang, offer, power_offer):
        inputs, reader, _, _, extra, pick = power_offer
        fighter = hire(gang, reader, "Ash")
        chosen = {"who": [str(fighter.pk)], "power": [str(pick.pk)]}
        review = review_formation(gang, gang.owner, offer[1], inputs, chosen)
        assign(extra, miniature=fighter)
        with pytest.raises(Refusal):
            _purchase(gang, offer, inputs, chosen, review.revision)
        _unchanged(gang)

    def test_more_fighters_do_not_add_queries(self, gang, offer, power_offer):
        inputs, reader, *_ = power_offer
        fighter = hire(gang, reader, "Ash")
        chosen = {"who": [str(fighter.pk)]}

        def queries():
            with CaptureQueriesContext(connection) as captured:
                review_formation(gang, gang.owner, offer[1], inputs, chosen)
            return len(captured)

        queries()
        small = queries()
        for index in range(5):
            hire(gang, reader, f"Reader {index}")
        assert queries() == small


class TestHolding:
    """A selection belongs to one ownership period, even after a return."""

    @pytest.mark.parametrize("skip", [False, True])
    def test_holding_revision_and_optional_omission(self, gang, offer, skip):
        kind = a.create_campaign_type("Trading routes")
        territory = a.add_asset_type(kind, "Territory", "pooled")
        asset = a.create_asset("Warehouse", territory)
        campaign = found_campaign("Market", kind, owner=User.objects.create_user("arb"))
        join_campaign(gang, campaign)
        holding = add_asset(campaign, asset)
        assign_asset(holding, gang)
        inputs = [
            FormationInput(
                "site", "Which territory?", HoldingTargets(territory), required=False
            )
        ]
        chosen = {} if skip else {"site": [str(holding.pk)]}
        review = review_formation(gang, gang.owner, offer[1], inputs, chosen)
        assert review.complete
        assert review.questions[0].options[0].label == "Warehouse"
        if not skip:
            unassign_asset(holding)
            assign_asset(holding, gang)
            with pytest.raises(Refusal), campaign_operation(campaign, actor=gang.owner):
                _purchase(gang, offer, inputs, chosen, review.revision)
            _unchanged(gang)
            review = review_formation(gang, gang.owner, offer[1], inputs, chosen)
        with campaign_operation(campaign, actor=gang.owner):
            result = _purchase(gang, offer, inputs, chosen, review.revision)
        holding.refresh_from_db()
        assert result["site"] == (() if skip else (holding,))
        if not skip:
            assert result["site"][0].ownership_revision == holding.ownership_revision
        assert_reconciled(gang)
