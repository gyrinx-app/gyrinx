import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core import weapon_improvements
from n26.core.models import ActionRecord
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.weapon_profile_actions import undo_snapshot
from n26.library import authoring, enhance_weapon
from n26.library.models import Action, Category, StatlineType, Trait
from n26.library.standard_content import WEAPON_STATLINE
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


@pytest.mark.parametrize("stashed", [False, True])
def test_a_paid_improvement_advances_each_profile_of_one_copy(
    ended_sequence, player, client, stashed
):
    gang, fighter, start = ended_sequence
    enhance_weapon.create()
    enhance_weapon.create()
    action = Action.objects.get(name="Enhance Weapon")
    rule = action.outcomes.get().outcome.improve_weapon
    category = Category.objects.get(
        name__iexact="Primitive weapons", section__name__iexact="Close combat weapons"
    )
    weapon = authoring.create_weapon(
        "Forge test hammer",
        category=category,
        statline_type=StatlineType.objects.get(name=WEAPON_STATLINE),
    )
    ranks = list(Trait.objects.filter(name="Concussive").order_by("annotation"))
    authoring.add_weapon_profile(weapon, "")
    for name, trait in [("Swing", ranks[1]), ("Strike", ranks[2])]:
        profile = authoring.add_weapon_profile(weapon, name)
        profile.traits.set([trait])
        authoring.set_statline(profile, strength="4")
    with operation(gang, actor=player) as op:
        op.assign(action, miniature=fighter)
        chosen = op.give_weapon(fighter, weapon, paid=25)
        if stashed:
            gear = authoring.create_wargear("Loose stash equipment")
            heavy = Trait.objects.get(name="Heavy")
            authoring.modifier(
                "Heavy while equipped",
                authoring.targets_weapons(),
                authoring.ef_adds(heavy),
                attach_to=gear,
            )
            op.assign(gear, stash=gang.stash)
            op.move(chosen, gang.stash)
    sample = ActionRecord(gang=gang, fighter=fighter, action=action)
    assert all(
        p["name"]
        for row, _ in weapon_improvements.roster(sample, rule)
        for p in row["profileDetails"]
    )
    with CaptureQueriesContext(connection) as one:
        assert len(list(weapon_improvements.roster(sample, rule))) == 5
    with operation(gang, actor=player) as op:
        copy = op.give_weapon(fighter, weapon, paid=25)
        if stashed:
            op.move(copy, gang.stash)
    with CaptureQueriesContext(connection) as two:
        assert len(list(weapon_improvements.roster(sample, rule))) == 10
    assert len(one) == len(two)
    balance = gang.recompute_credits()
    page = start(action)
    assert page["facts"]["wholeWeapons"]
    if stashed:
        strength = next(
            row
            for row in page["facts"]["weaponProfiles"]
            if row["profile"] == "Improve Strength"
        )
        assert not strength["reason"]
        assert all("Heavy" not in p["traits"] for p in strength["profileDetails"])
    option = next(
        x
        for x in page["facts"]["weaponProfiles"]
        if x["weaponKey"] == str(chosen.pk) and x["profile"] == "Concussive"
    )
    assert {
        p["name"]: (p["traits"], p["changes"]) for p in option["profileDetails"]
    } == {
        "Swing": (["Concussive (5+)"], [{"label": "Concussive", "value": "5+ → 4+"}]),
        "Strike": (["Concussive (6+)"], [{"label": "Concussive", "value": "6+ → 5+"}]),
    }
    response = client.post(
        page["commandHref"], {**page["values"], "selection": option["value"]}
    )
    assert response.status_code == 200, response.content
    review = client.get(response.json()["nextUrl"], follow=True).context["action_props"]
    assert review["facts"]["stage"] == "review"
    done = client.post(review["commandHref"], review["values"])
    assert done.status_code == 200, done.content
    assert client.post(review["commandHref"], review["values"]).json()["replayed"]
    record = ActionRecord.objects.get(action=action)
    assert record.profile_changes.count() == 4
    assert gang.recompute_credits() == balance - 10
    chosen.ledger_entry.refresh_from_db()
    copy.ledger_entry.refresh_from_db()
    assert chosen.ledger_entry.rating_contribution == 30
    assert copy.ledger_entry.rating_contribution == 25
    target = record.review["target"]
    assert {r["value"] for r in target["stat_changes"]} == {
        "5+ → 4+",
        "6+ → 5+",
    }
    from n26.core import select
    from n26.core.effects import compute
    from n26.core.models.action_record import WeaponProfileChange

    _, _, profiles, _, _, host, index = next(
        entry
        for entry in weapon_improvements.owned_weapons(record, rule)
        if entry[0].key == chosen.pk
    )
    swing = next(p for p in profiles if p.node.assignable.name == "Swing")
    assert select.key(ranks[1]) not in swing.matchable().assignables
    restored = compute(
        host,
        index,
        proposed_profile=swing.node.key,
        proposed_changes=[
            WeaponProfileChange(trait=ranks[1], source="Restore earlier rank"),
        ],
    ).weapon(swing.node)
    assert select.key(ranks[1]) in restored.matchable().assignables
    assert str(ranks[1]) in restored.trait_names
    only_swing = authoring.weapon_improvement(
        rule,
        "Requires top rank",
        10,
        required_traits=[ranks[0]],
        modifiers=list(rule.improvements.get(name="Improve Strength").modifiers.all()),
    )
    mixed = next(
        row
        for row, _ in weapon_improvements.roster(record, rule)
        if row["weaponKey"] == str(chosen.pk) and row["profile"] == only_swing.name
    )
    assert mixed["reason"] == "Strike: Requires Concussive (4+)."
    next_choice = weapon_improvements.preview(record, rule, record.terms)
    assert len(next_choice["stat_changes"]) == 1
    with operation(gang, actor=player) as op:
        op.undo_action(record, expected=undo_snapshot(record))
    chosen.ledger_entry.refresh_from_db()
    assert chosen.ledger_entry.rating_contribution == 25
    assert gang.recompute_credits() == balance
    assert_reconciled(gang)


def test_trait_prerequisites_caps_and_library_edits(ended_sequence, player):
    from n26.core.operations import Refusal
    from n26.library.action_builder import build_improvements
    from n26.library.action_builder_views import _improvement_draft

    gang, fighter, _ = ended_sequence
    enhance_weapon.create()
    action = Action.objects.get(name="Enhance Weapon")
    rule = action.outcomes.get().outcome.improve_weapon
    section = "Close combat weapons"
    category = Category.objects.get(
        name__iexact="Repurposed tools", section__name__iexact=section
    )
    hammer = authoring.create_weapon(
        "Heavy test hammer",
        category=category,
        statline_type=StatlineType.objects.get(name=WEAPON_STATLINE),
    )
    traits = {
        name: Trait.objects.get(name=name)
        for name in ["Melee", "Heavy", "Paired", "Unwieldy"]
    }
    held = authoring.add_weapon_profile(
        hammer, "", traits=[traits["Melee"], traits["Heavy"]]
    )
    authoring.set_statline(held, strength="4", armour_piercing="-2", lethality="1")
    with operation(gang, actor=player) as op:
        op.give_weapon(fighter, hammer, paid=15)
    sample = ActionRecord(gang=gang, fighter=fighter, action=action)

    def choices():
        return {
            row["profile"]: row for row, _ in weapon_improvements.roster(sample, rule)
        }

    rows = choices()
    assert rows["Improve Strength"]["reason"] == "Already has Heavy."
    assert rows["Improve Armour Piercing"]["reason"]
    assert rows["Knockback"]["stat_changes"] == [
        {"label": "Add trait", "value": "Knockback (6+)"}
    ]
    assert not rows["Improve Lethality"]["reason"]
    terms = {"profile": rows["Knockback"]["value"]}
    held.traits.set([traits["Melee"], traits["Paired"]])
    rows = choices()
    assert rows["Improve Strength"]["reason"] == "Already has Paired."
    assert rows["Knockback"]["reason"] == "Adding Knockback (6+) requires Heavy."
    with pytest.raises(Refusal):
        weapon_improvements.preview(sample, rule, terms)
    held.traits.add(Trait.objects.get(name="Knockback", annotation="5+"))
    assert choices()["Knockback"]["stat_changes"] == [
        {"label": "Knockback", "value": "5+ → 4+"}
    ]
    held.traits.set([traits["Melee"], authoring.create_trait("Paired", "2")])
    assert choices()["Improve Strength"]["reason"] == "Already has Paired."
    spec = _improvement_draft(rule)
    next(x for x in spec["improvements"] if x["name"] == "Improve Strength")[
        "excluded"
    ] = [str(traits["Heavy"].pk)]
    build_improvements(rule.name, spec, rule=rule)
    assert choices()["Improve Strength"]["stat_changes"]
    authoring.set_statline(held, strength="S+3", armour_piercing="-", lethality="1")
    assert {"label": "Strength", "value": "S+3 → S+4"} in choices()["Improve Strength"][
        "stat_changes"
    ]
    assert {"label": "Armour Piercing", "value": "- → -1"} in choices()[
        "Improve Armour Piercing"
    ]["stat_changes"]
    strength = rule.improvements.get(name="Improve Strength")
    stat = strength.modifiers.get(changes_stat__isnull=False).changes_stat.stat
    strength.minimum_stat = stat
    strength.minimum_value = 3
    strength.save()
    authoring.modifier(
        "Heavy strength bonus",
        authoring.targets_weapons(authoring.has_traits(traits["Heavy"])),
        authoring.ef_changes_stat(stat, "improve", 1),
        attach_to=fighter.membership.profile,
    )
    assert {"label": "Strength", "value": "S+3 → S+5"} in choices()["Improve Strength"][
        "stat_changes"
    ]
    authoring.set_statline(held, strength="4")
    strength.minimum_value = 4
    strength.save()
    assert {"label": "Strength", "value": "4 → 6"} in choices()["Improve Strength"][
        "stat_changes"
    ]
    annotated = authoring.create_trait("Heavy", "2")
    held.traits.add(annotated)
    assert choices()["Improve Strength"]["reason"] == "Already has Heavy."
    held.traits.remove(traits["Melee"])
    assert not choices()


def test_staff_can_edit_seeded_improvements_and_stale_edits_keep_the_newer_rule(
    default_pack, client
):
    import json

    from django.contrib.auth import get_user_model
    from django.urls import reverse

    from n26.library.models import Outcome

    enhance_weapon.create()
    outcome = Outcome.objects.get(name="Improve a weapon")
    path = reverse("authoring-detail", args=["outcome", outcome.pk])
    assert client.get(path).status_code == 302
    client.force_login(
        get_user_model().objects.create_user("weapon-author", is_staff=True)
    )
    category = Category.objects.get(
        name__iexact="Primitive weapons", section__name__iexact="Close combat weapons"
    )
    weapon = authoring.create_weapon(
        "Preview axe",
        category=category,
        statline_type=StatlineType.objects.get(name=WEAPON_STATLINE),
    )
    profile = authoring.add_weapon_profile(weapon, "")
    authoring.set_statline(profile, strength="S+1")
    compared = client.get(path, {"preview_weapon": weapon.pk}).json()
    strength = next(
        row for row in compared["rows"] if row["name"] == "Improve Strength"
    )
    assert {"label": "Strength", "value": "S+1 → S+2"} in strength["lines"]
    assert client.get(path, {"preview_weapon": "invalid"}).status_code == 404
    rule = outcome.improve_weapon
    restricted = authoring.targets_weapons(
        authoring.in_categories(category), authoring.is_one_of(weapon)
    )
    rule.selectors.add(restricted)
    current = client.get(path).context["weapon_improvements"]
    assert current["fixedScopes"]
    tampered = {
        **json.loads(current["draft"]),
        "weaponGroups": [{"category": str(category.pk), "trait": ""}],
    }
    refused = client.post(
        path,
        {
            "act": "weapon-improvements",
            "draft": json.dumps(tampered),
            "version": current["version"],
        },
    )
    assert "restrictions" in refused.context["weapon_improvements"]["error"]
    values = json.loads(current["draft"])
    values["ratingGain"] = "8"
    payload = {
        "act": "weapon-improvements",
        "version": current["version"],
        "draft": json.dumps(values),
    }
    assert client.post(path, payload).status_code == 302
    outcome.improve_weapon.refresh_from_db()
    assert outcome.improve_weapon.rating_gain == 8
    assert rule.selectors.filter(pk=restricted.pk).exists()
    values["ratingGain"] = "9"
    response = client.post(path, {**payload, "draft": json.dumps(values)})
    assert "changed" in response.context["weapon_improvements"]["error"]
    outcome.improve_weapon.refresh_from_db()
    assert outcome.improve_weapon.rating_gain == 8


def test_clear_cannot_broaden_a_named_weapon_selector(default_pack):
    from django.db.models import ProtectedError

    from n26.library.ingest import clear_imported

    enhance_weapon.create()
    rule = (
        Action.objects.get(name="Enhance Weapon").outcomes.get().outcome.improve_weapon
    )
    weapon = authoring.create_weapon(
        "Named axe", statline_type=StatlineType.objects.get(name=WEAPON_STATLINE)
    )
    selector = authoring.targets_weapons(authoring.is_one_of(weapon))
    rule.selectors.add(selector)
    with pytest.raises(ProtectedError):
        clear_imported(pack=weapon.pack)
    assert selector.is_one_of.get().weapons.get() == weapon


@pytest.mark.parametrize("single_choice", [False, True])
def test_counter_payment_projects_weapon_strength_through_confirmation(
    ended_sequence, player, client, single_choice
):
    gang, fighter, start = ended_sequence
    enhance_weapon.create()
    action = Action.objects.get(name="Enhance Weapon")
    rule = action.outcomes.get().outcome.improve_weapon
    counter = authoring.create_counter("Forge charge")
    authoring.add_action_price_component(
        action, "counter", "fighter", 1, counter=counter
    )
    category = Category.objects.get(
        name__iexact="Primitive weapons", section__name__iexact="Close combat weapons"
    )
    weapon = authoring.create_weapon(
        "Charged hammer",
        category=category,
        statline_type=StatlineType.objects.get(name=WEAPON_STATLINE),
    )
    profile = authoring.add_weapon_profile(weapon, "")
    authoring.set_statline(profile, strength="4")
    bonus = authoring.create_wargear("Charged grip")
    strength = (
        rule.improvements.get(name="Improve Strength")
        .modifiers.get(changes_stat__isnull=False)
        .changes_stat.stat
    )
    authoring.modifier(
        "Grip strength",
        authoring.targets_weapons(),
        authoring.ef_changes_stat(strength, "improve", 2),
        attach_to=bonus,
    )
    if single_choice:
        rule.improvements.exclude(name__in=["Improve Strength", "Knockback"]).delete()
        authoring.modifier(
            "Grip weight",
            authoring.targets_weapons(),
            authoring.ef_adds(Trait.objects.get(name="Heavy")),
            attach_to=bonus,
        )
    authoring.modifier(
        "Powered grip",
        authoring.targets_model(authoring.counter_at_least(counter, 1)),
        authoring.ef_adds(bonus),
        attach_to=fighter.membership.profile,
    )
    with operation(gang, actor=player) as op:
        charge = op.assign(counter, miniature=fighter)
        op.tally(charge, 1)
        op.assign(action, miniature=fighter)
        op.give_weapon(fighter, weapon)

    sample = ActionRecord(gang=gang, fighter=fighter, action=action)

    def current_strength():
        return next(
            weapon_improvements.cells(profiles[0])["Strength"]
            for _, name, profiles, *_ in weapon_improvements.owned_weapons(sample, rule)
            if name == weapon.name
        )

    assert current_strength() == "6"
    page = start(action)
    expected = {"label": "Strength", "value": "4 → 5"}
    if single_choice:
        assert page["facts"]["stage"] == "review"
        review = page
    else:
        row = next(
            r
            for r in page["facts"]["weaponProfiles"]
            if r["profile"] == "Improve Strength" and r["weapon"] == weapon.name
        )
        assert expected in row["stat_changes"]
        response = client.post(
            page["commandHref"], {**page["values"], "selection": row["value"]}
        )
        assert response.status_code == 200, response.content
        review = client.get(response.json()["nextUrl"], follow=True).context[
            "action_props"
        ]
    assert (
        expected
        in ActionRecord.objects.get(action=action).review["target"]["stat_changes"]
    )
    assert current_strength() == "6"
    done = client.post(review["commandHref"], review["values"])
    assert done.status_code == 200, done.content
    assert current_strength() == "5"
