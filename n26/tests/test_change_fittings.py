import json

import pytest

from n26.core import fitting_actions
from n26.core.models import ActionRecord, Assignment
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.library import authoring, modify_mount
from n26.library.models import Action
from n26.tests.test_campaign_cycles import (
    campaign as campaign,
)
from n26.tests.test_campaign_cycles import (
    configured as configured,
)
from n26.tests.test_campaign_cycles import (
    ended_sequence as ended_sequence,
)
from n26.tests.test_campaign_cycles import (
    opened as opened,
)
from n26.tests.test_campaign_cycles import (
    owner as owner,
)
from n26.tests.test_campaign_cycles import (
    player as player,
)
from n26.tests.test_campaign_cycles import (
    post_cycle_flag as post_cycle_flag,
)
from n26.tests.test_campaign_cycles import (
    template as template,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def workshop(ended_sequence, player):
    gang, fighter, start = ended_sequence
    modify_mount.create()
    modify_mount.create()
    action = Action.objects.get(name=modify_mount.NAME)
    rule = action.outcomes.get().outcome.change_fittings
    mount = authoring.create_wargear("Test mount", category=rule.host_category)
    part = authoring.create_wargear(
        "Test fitting", price=30, category=rule.fitting_category
    )
    authoring.add_entry(rule.collection, part, price_override=15)
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        host = op.assign(mount, miniature=fighter)
        fixed = op.assign(part, parent=host, caused_by=host)
        removable = op.assign(part, parent=host, paid=10)
        spare = op.assign(part, stash=gang.stash, paid=5)
    return action, rule, host, fixed, removable, spare


@pytest.mark.parametrize("purchase", [False, True])
def test_cycle_fitting_swap(ended_sequence, workshop, client, purchase):
    gang, fighter, start = ended_sequence
    action, rule, host, fixed, removable, spare = workshop
    page = start(action)
    options = page["facts"]["fittings"]["hosts"][0]
    picked = next(
        p
        for p in options["options"]
        if p["source"] == ("Purchase" if purchase else "Gang stash")
        and p["name"] == "Test fitting"
    )
    selected = {"host": str(host.pk), "remove": str(removable.pk), "fit": picked["key"]}
    before = gang.recompute_credits()
    rating = fighter.recompute_rating()
    response = client.post(
        page["commandHref"], {**page["values"], "selection": json.dumps(selected)}
    )
    assert response.status_code == 200, response.content
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert review["facts"]["stage"] == "review"
    assert gang.recompute_credits() == before
    done = client.post(review["commandHref"], review["values"])
    assert done.status_code == 200, done.content
    assert (
        client.get(done.json()["nextUrl"], follow=True).context["action_props"][
            "facts"
        ]["stage"]
        == "done"
    )
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    assert gang.recompute_credits() == before - (15 if purchase else 0)
    assert fighter.recompute_rating() == rating - 10 + (15 if purchase else 5)
    for row in [fixed, removable, spare]:
        row.refresh_from_db()
    assert fixed.parent_id == host.pk
    assert removable.stash_id == gang.stash.pk
    assert bool(spare.parent_id) == (not purchase)
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_final_count_override_and_invalid_sources(ended_sequence, workshop, player):
    gang, fighter, _ = ended_sequence
    action, rule, host, fixed, removable, spare = workshop
    record = ActionRecord(action=action, gang=gang, fighter=fighter)
    selection = {"host": str(host.pk), "fit": "stash:" + str(spare.pk)}

    def preview(**changes):
        return fitting_actions.preview(
            record, rule, {"fittings": {**selection, **changes}}, None
        )

    with pytest.raises(Refusal, match="exception"):
        preview()
    assert len(preview(override=True)["after"]) == 3
    with operation(gang, actor=player) as op:
        for _ in range(2):
            op.assign(spare.assignable, parent=host)
    assert len(preview(remove=str(removable.pk), fit="")["after"]) == 3
    with pytest.raises(Refusal):
        preview(host=str(spare.pk), override=True)
    with pytest.raises(Refusal):
        preview(remove=str(fixed.pk))
    with pytest.raises(Refusal):
        preview(fit="", remove="")
    with pytest.raises(Refusal):
        preview(fit="stash:" + str(removable.pk), override=True)


def test_purchased_mount_counts_its_own_supplied_fittings(
    ended_sequence, workshop, player
):
    gang, fighter, _ = ended_sequence
    action, rule, original, _, _, spare = workshop
    mount = authoring.create_wargear("Factory mount", category=rule.host_category)
    for name in ("Factory rack", "Factory harness"):
        authoring.add_built_in(
            mount, authoring.create_wargear(name, category=rule.fitting_category)
        )
    with operation(gang, actor=player) as op:
        purchased = op.buy(fighter, thing=mount, paid=0)
    record = ActionRecord(gang=gang, fighter=fighter, action=action)
    hosts = {h["key"]: h for h in fitting_actions.choices(record, rule)["hosts"]}
    assert {p["name"] for p in hosts[str(original.pk)]["parts"]} == {"Test fitting"}
    parts = hosts[str(purchased.pk)]["parts"]
    assert sorted((p["name"], p["source"]) for p in parts) == [
        ("Factory harness", "Built in"),
        ("Factory rack", "Built in"),
    ]
    selection = {"host": str(purchased.pk), "fit": f"stash:{spare.pk}"}
    with pytest.raises(Refusal, match="exception"):
        fitting_actions.preview(record, rule, {"fittings": selection}, None)
    with pytest.raises(Refusal, match="available fittings changed"):
        fitting_actions.preview(
            record, rule, {"fittings": {**selection, "remove": parts[0]["key"]}}, None
        )


def test_earned_fitting_stays_with_its_bearer(ended_sequence, workshop, player):
    from n26.core.test_action_augmentations import ladder

    gang, fighter, _ = ended_sequence
    action, rule, host, _, _, _ = workshop
    kit = authoring.create_wargear("Augmented rack", category=rule.fitting_category)
    (tier,) = ladder(
        kit, authoring.create_slot_type("Rack tiers"), [1], effective=False
    )
    with operation(gang, actor=player) as op:
        fitted = op.buy(host, thing=kit, paid=0)
        slot = Assignment.objects.get(caused_by=fitted, slot__isnull=False)
        op.choose(slot, tier, miniature=fighter)
    record = ActionRecord(gang=gang, fighter=fighter, action=action)
    (row,) = fitting_actions.choices(record, rule)["hosts"]
    assert (
        next(p for p in row["parts"] if p["key"] == str(fitted.pk))["source"]
        == "Bound to fighter"
    )
    with pytest.raises(Refusal, match="available fittings changed"):
        fitting_actions.preview(
            record,
            rule,
            {"fittings": {"host": row["key"], "remove": str(fitted.pk)}},
            None,
        )
    with operation(gang, actor=player) as op:
        # Lifecycle moves can leave earned equipment in the stash.
        op.move(fitted, gang.stash)
    (row,) = fitting_actions.choices(record, rule)["hosts"]
    assert f"stash:{fitted.pk}" not in {p["key"] for p in row["options"]}


def test_weapon_rule_uses_accessory_compatibility_without_a_purchase_list(
    ended_sequence, player
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    gang, fighter, _ = ended_sequence
    group = authoring.create_section("Workshop weapons")
    rifle = authoring.create_category(group, "Rifles")
    other = authoring.create_category(group, "Pistols")
    gear = authoring.create_weapon("Workshop rifle", category=rifle)
    sight = authoring.create_weapon_accessory("Rifle sight", fits_category=rifle)
    wrong = authoring.create_weapon_accessory("Pistol sight", fits_category=other)
    rule = authoring.change_fittings("Fit a sight")
    action = authoring.create_action(
        "Fit a sight",
        "post_cycle",
        outcomes=[authoring.create_outcome("Fit sight", rule)],
    )
    with operation(gang, actor=player) as op:
        op.give_weapon(fighter, gear)
        op.assign(sight, stash=gang.stash)
        op.assign(wrong, stash=gang.stash)
    record = ActionRecord(gang=gang, fighter=fighter, action=action)

    def rows():
        return fitting_actions.choices(record, rule)["hosts"]

    with CaptureQueriesContext(connection) as one:
        assert [p["name"] for p in rows()[0]["options"]] == ["Rifle sight"]
    with operation(gang, actor=player) as op:
        op.give_weapon(fighter, gear)
        for i in range(4):
            extra = authoring.create_weapon_accessory(
                f"Accessory {i}", fits_category=rifle if i % 2 else other
            )
            op.assign(extra, stash=gang.stash)
    with CaptureQueriesContext(connection) as two:
        both = rows()
        assert len(both) == 2
        assert all(len(h["options"]) == 3 for h in both)
    assert len(one) == len(two)


def test_repricing_between_review_and_confirmation_leaves_inventory_intact(
    ended_sequence, workshop, client
):
    gang, fighter, start = ended_sequence
    action, rule, host, _, old, _ = workshop
    page = start(action)
    purchase = next(
        p
        for p in page["facts"]["fittings"]["hosts"][0]["options"]
        if p["source"] == "Purchase"
    )
    selection = {"host": str(host.pk), "remove": str(old.pk), "fit": purchase["key"]}
    url = client.post(
        page["commandHref"], {**page["values"], "selection": json.dumps(selection)}
    ).json()["nextUrl"]
    review = client.get(url, follow=True).context["action_props"]
    before = gang.recompute_credits()
    rule.collection.entries.update(price_override=22)
    refused = client.post(review["commandHref"], review["values"])
    assert refused.status_code in (409, 422), refused.content
    old.refresh_from_db()
    assert old.parent_id == host.pk and gang.recompute_credits() == before


@pytest.mark.parametrize("source", ["Purchase", "Gang stash", "Fitted"])
def test_fitting_receipt_includes_the_value_of_a_supplied_pick(
    ended_sequence, workshop, player, client, source
):
    gang, fighter, start = ended_sequence
    action, rule, host, _, _, _ = workshop
    kit = authoring.create_wargear(
        "Custom rack", price=30, category=rule.fitting_category
    )
    slot_type = authoring.create_slot_type("Rack rewards")
    pick = authoring.create_pickable(
        "Extra capacity", slot_type, rating_contribution=20
    )
    table = authoring.create_picklist("Rack options", slot_type, members=[pick])
    slot = authoring.create_slot("Rack option", slot_type, table)
    authoring.add_built_in(kit, slot, default_pickable=pick)
    authoring.add_entry(rule.collection, kit)
    with operation(gang, actor=player) as op:
        if source == "Gang stash":
            op.buy(gang.stash, thing=kit)
        if source == "Fitted":
            op.buy(host, thing=kit)
    before = fighter.recompute_rating()
    page = start(action)
    (mount,) = page["facts"]["fittings"]["hosts"]
    rows = mount["parts"] if source == "Fitted" else mount["options"]
    key = next(
        row["key"]
        for row in rows
        if row["name"] == "Custom rack" and row["source"] == source
    )
    selection = {
        "host": str(host.pk),
        "remove" if source == "Fitted" else "fit": key,
        "override": True,
    }
    response = client.post(
        page["commandHref"], {**page["values"], "selection": json.dumps(selection)}
    )
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    delta = -50 if source == "Fitted" else 50
    receipt = {line["label"]: line["value"] for line in review["facts"]["receipt"]}
    assert receipt["Fighter rating"] == f"{delta:+}¢"
    assert client.post(review["commandHref"], review["values"]).status_code == 200
    assert fighter.recompute_rating() == before + delta


def test_staged_fittings_follow_the_current_actor_through_confirmation(
    ended_sequence, workshop, player, client
):
    gang, fighter, start = ended_sequence
    action, rule, host, _, removable, _ = workshop
    rule.collection.staged = True
    rule.collection.save()
    record = ActionRecord(gang=gang, fighter=fighter, action=action)
    options = fitting_actions.choices(record, rule, actor=player)["hosts"][0]["options"]
    assert all(p["source"] != "Purchase" for p in options)
    player.is_staff = True
    player.save()
    page = start(action)
    options = page["facts"]["fittings"]["hosts"][0]["options"]
    fit = next(p["key"] for p in options if p["source"] == "Purchase")
    selection = {"host": str(host.pk), "fit": fit, "remove": str(removable.pk)}
    saved = client.post(
        page["commandHref"], {**page["values"], "selection": json.dumps(selection)}
    )
    review = client.get(saved.json()["nextUrl"], follow=True).context["action_props"]
    assert review["facts"]["stage"] == "review"
    player.is_staff = False
    player.save()
    assert client.post(review["commandHref"], review["values"]).status_code in (
        409,
        422,
    )
    removable.refresh_from_db()
    assert removable.parent_id == host.pk


def test_stash_only_rules_exclude_suppressed_hosts(ended_sequence, workshop, player):
    from n26.tests.sandbox.actions import modifier, removes, targets_model

    gang, fighter, _ = ended_sequence
    action, rule, _, _, _, _ = workshop
    rule.collection = None
    empty_mount = authoring.create_wargear("Hidden mount", category=rule.host_category)
    remover = authoring.create_rule("Mount unavailable")
    modifier("Hide mount", targets_model(), removes(empty_mount), carried_by=remover)
    with operation(gang, actor=player) as op:
        op.assign(empty_mount, miniature=fighter)
        op.assign(remover, miniature=fighter)
    record = ActionRecord(gang=gang, fighter=fighter, action=action)
    assert [h["name"] for h in fitting_actions.choices(record, rule)["hosts"]] == [
        "Test mount"
    ]


def test_fitting_outcome_from_the_action_builder(default_pack):
    from django.core.exceptions import ValidationError

    from n26.library.action_builder import create_from_draft
    from n26.library.test_action_builder import draft

    section = authoring.create_section("Workshop")
    host = authoring.create_category(section, "Mounts")
    fits = authoring.create_category(section, "Accessories")
    collection = authoring.create_collection("Workshop list")
    spec = {
        "operation": "change_fittings",
        "name": "Adjust fittings",
        "hostCategory": str(host.pk),
        "fittingCategory": str(fits.pk),
        "purchaseCollection": str(collection.pk),
        "fittingLimit": "2",
    }
    action = create_from_draft(
        draft(name="Workshop visit", useMode="free", outcomes=[spec])
    )
    rule = action.outcomes.get().outcome.change_fittings
    assert (
        rule.host_category,
        rule.fitting_category,
        rule.collection,
        rule.maximum,
    ) == (host, fits, collection, 2)
    with pytest.raises(ValidationError):
        create_from_draft(
            draft(
                name="Invalid workshop",
                useMode="free",
                outcomes=[{**spec, "fittingCategory": ""}],
            )
        )
    assert not Action.objects.filter(name="Invalid workshop").exists()


def test_archetype_import_after_foundations_preserves_authored_rule(default_pack):
    from n26.library.models import SlotType

    modify_mount.create()
    slot = SlotType.objects.filter(
        name="Gang Archetype"
    ).first() or authoring.create_slot_type("Gang Archetype")
    archetype = authoring.create_pickable("Outrider", slot)
    modify_mount.grant_imported([archetype])
    rule = (
        Action.objects.get(name=modify_mount.NAME)
        .outcomes.get()
        .outcome.change_fittings
    )
    rule.maximum = 3
    rule.save()
    modify_mount.create()
    assert modify_mount.foundation_grants().count() == 1
    rule.refresh_from_db()
    assert rule.maximum == 3


def test_published_upgrade_list_repairs_partial_foundations_and_preserves_edits(
    default_pack,
):
    from n26.library.models import Wargear

    unrelated = authoring.create_wargear("Smoke Launcher", price=90)
    modify_mount.create()
    action = Action.objects.get(name=modify_mount.NAME)
    rule = action.outcomes.get().outcome.change_fittings
    entries = rule.collection.entries
    expected = {
        "Glys Injector": 20,
        "Gun Harness": 30,
        "Smoke Launcher": 20,
        "Wheel Scythes": 20,
    }
    assert dict(entries.values_list("wargear__name", "wargear__price")) == expected
    assert not entries.filter(wargear=unrelated).exists()
    assert modify_mount.check() == (5, 6)
    entries.filter(wargear__name="Gun Harness").update(price_override=35)
    harness = entries.get(wargear__name="Gun Harness")
    harness.archive()
    harness.wargear.archive()
    entries.filter(wargear__name="Wheel Scythes").delete()
    assert modify_mount.check() == (3, 6)
    modify_mount.create()
    assert entries.count() == 4
    assert entries.get(wargear__name="Gun Harness").price_override == 35
    assert Wargear.objects.filter(name="Wheel Scythes").count() == 1

    from n26.library.ingest import clear_imported

    clear_imported(pack=rule.pack)
    assert entries.count() == 4
    assert entries.get(wargear__name="Gun Harness").price_override == 35


def test_seed_reuses_existing_fitting_with_a_different_catalogue_price(default_pack):
    section = authoring.create_section("Wargear")
    parts = authoring.create_category(section, "Mount upgrades")
    kit = authoring.create_wargear("Gun Harness", price=40, category=parts)
    modify_mount.create()
    entry = modify_mount.foundation_entries().get(wargear=kit)
    assert entry.price_override == 30
    kit.refresh_from_db()
    assert kit.price == 40


def test_archived_foundation_definitions_restore_the_same_records(default_pack):
    modify_mount.create()
    action = Action.objects.get(name=modify_mount.NAME)
    rule = action.outcomes.get().outcome.change_fittings
    originals = [
        action,
        rule.collection,
        rule.fitting_category,
        rule.host_category,
        rule.host_category.section,
    ]
    for row in originals:
        row.archive()
    modify_mount.create()
    for row in originals:
        row.refresh_from_db()
        assert not row.archived
    assert modify_mount.check() == (5, 6)
