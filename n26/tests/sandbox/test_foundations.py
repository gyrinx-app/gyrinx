"""Foundation seeds report missing, incomplete and complete state; safely top up partial
content; share stat definitions; and produce content usable by authoring and rendering.
"""

import pytest
from django.contrib.auth.models import User

from n26.library.models import ProfileType, Stat, StatlineType, Subtype
from n26.library.standard_content import (
    MODEL_CHARACTERISTICS,
    MODEL_STATLINE,
    STANDARD_CONTENT,
    WEAPON_STATLINE,
)

pytestmark = [pytest.mark.django_db, pytest.mark.core]


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


@pytest.mark.django_db(transaction=True)
def test_two_staff_can_install_ritual_focus_together(default_pack):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections

    from n26.library import authoring, ritual_focus
    from n26.library.models import Action, Modifier

    authoring.create_pickable(
        ritual_focus.VARIANT, authoring.create_slot_type("Variant")
    )
    ready = Barrier(2)

    def install():
        try:
            ready.wait(timeout=10)
            ritual_focus.create()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(install) for _ in range(2)]
        for future in futures:
            future.result(timeout=20)
    assert ritual_focus.check() == (3, 3)
    action = Action.objects.get(foundation_key=ritual_focus.KEY)
    assert Modifier.objects.filter(adds_assignable__action=action).count() == 2


def test_foundation_adopts_an_existing_compatible_action(default_pack):
    from n26.library import authoring, ritual_focus

    outcome = authoring.create_outcome("Volunteer", authoring.record_action())
    action = authoring.create_action(
        ritual_focus.NAME,
        "post_cycle",
        outcomes=[outcome],
        requires_ended_cycle=True,
        cycle_fighter_limit=2,
    )
    ritual_focus.create()
    action.refresh_from_db()
    assert action.foundation_key == ritual_focus.KEY
    assert action.cycle_fighter_limit == 2
    authoring.revise(action, name="Volunteer")
    ritual_focus.create()
    assert ritual_focus.check() == (2, 3)


def test_previous_writer_can_create_fixed_rewards(default_pack):
    from gyrinx.historical_state import historical_state
    from n26.library import authoring
    from n26.library.models import ApplyChange, Outcome

    previous = historical_state([("library", "0147_action_foundation_key")]).apps
    effects = authoring.apply_changes()
    reward = authoring.give_gang_credits(5)
    old = previous.get_model("library", "ApplyChange").objects.create(
        pack_id=default_pack.pk,
        apply_changes_id=effects.pk,
        give_gang_credits_id=reward.pk,
    )
    outcome = previous.get_model("library", "Outcome").objects.create(
        name="Fixed reward", pack_id=default_pack.pk, apply_changes_id=effects.pk
    )
    assert ApplyChange.objects.get(pk=old.pk).reward_dice == ""
    assert Outcome.objects.get(pk=outcome.pk).roll_for_result_id is None


def test_previous_revision_can_still_create_an_outcome(default_pack):
    from gyrinx.historical_state import historical_state
    from n26.library import authoring
    from n26.library.models import Outcome

    previous = historical_state(
        [("library", "0145_action_selected_fighter_warning")]
    ).apps
    old_outcomes = previous.get_model("library", "Outcome").objects
    configured = authoring.generate_gang_tactic()
    old = old_outcomes.create(
        name="Previous writer",
        pack_id=default_pack.pk,
        generate_gang_tactic_id=configured.pk,
    )
    assert Outcome.objects.get(pk=old.pk).record_action_id is None
    assert old_outcomes.get(pk=old.pk).generate_gang_tactic_id == configured.pk


def test_ritual_focus_completes_after_variant_creation_and_preserves_edits(
    default_pack,
):
    from django.core.exceptions import ValidationError

    from n26.library import authoring, ritual_focus
    from n26.library.models import Action

    ritual_focus.create()
    assert ritual_focus.check() == (2, 3)
    action = Action.objects.get(name=ritual_focus.NAME)
    authoring.revise(action, cycle_fighter_limit=2)
    lookalike = authoring.create_pickable(
        ritual_focus.VARIANT, authoring.create_slot_type("Skill")
    )
    ritual_focus.create()
    assert not lookalike.modifiers.exists()
    authoring.revise(lookalike, name="Other skill")
    variant = authoring.create_pickable(
        ritual_focus.VARIANT, authoring.create_slot_type("Variant"), qualifier="Test"
    )
    ritual_focus.create()
    assert ritual_focus.check() == (2, 3)
    authoring.revise(variant, qualifier="")
    ritual_focus.create()
    ritual_focus.create()
    assert ritual_focus.check() == (3, 3)
    assert variant.modifiers.filter(adds_assignable__action=action).count() == 1
    assert action.foundation_key == ritual_focus.KEY
    authoring.revise(action, name="Stand watch")
    lookalike_action = authoring.create_action(ritual_focus.NAME, "post_cycle")
    ritual_focus.create()
    assert ritual_focus.check() == (3, 3)
    assert not variant.modifiers.filter(
        adds_assignable__action=lookalike_action
    ).exists()
    grant = variant.modifiers.get(adds_assignable__action=action)
    for edits in (
        {"staged": True},
        {"name": "Author's grant", "staged": False, "archived": True},
    ):
        authoring.revise(grant, **edits)
        ritual_focus.create()
        assert ritual_focus.check() == (2, 3)
        assert (
            variant.modifiers.filter(ritual_focus.foundation_modifiers()).get() == grant
        )
    authoring.revise(grant, archived=False)
    assert ritual_focus.check() == (3, 3)
    action.refresh_from_db()
    assert action.cycle_fighter_limit == 2
    fighter = ProfileType.objects.get(name="Fighter")
    authoring.revise(fighter, staged=True)
    assert ritual_focus.check() == (1, 3)
    with pytest.raises(ValidationError, match="Fighter profile type"):
        ritual_focus.create()
    authoring.revise(fighter, staged=False)
    authoring.revise(action, staged=True)
    assert ritual_focus.check() == (0, 3)
    with pytest.raises(ValidationError, match="different definition"):
        ritual_focus.create()


class TestTheSeedsThemselves:
    def test_there_is_something_to_check(self):
        assert {"model-characteristics", "weapon-characteristics"} <= set(
            STANDARD_CONTENT
        )

    @pytest.mark.parametrize("key", sorted(STANDARD_CONTENT), ids=str)
    def test_an_empty_library_reports_missing(self, key, default_pack):
        seed = STANDARD_CONTENT[key]
        present, total = seed.check()
        assert (present, seed.status()) == (0, "missing")
        assert total > 0

    @pytest.mark.parametrize("key", sorted(STANDARD_CONTENT), ids=str)
    def test_creating_makes_it_complete(self, key, default_pack, request):
        if key == "medical-escort":
            make_profile = request.getfixturevalue("make_profile")
            for name in ("Rogue Doc", "Escher Chem Wytch", "Chem Dealer"):
                make_profile(name)
        elif key in {"enhance-weapon", "modify-mount"}:
            from n26.library import authoring

            slot_type = authoring.create_slot_type("Gang Archetype")
            authoring.create_pickable(
                "Outrider" if key == "modify-mount" else "Furnace Brutes", slot_type
            )
        elif key == "overcharge":
            request.getfixturevalue("make_profile")("Ammo-jack")
        elif key == "boon-actions":
            from django.apps import apps

            from n26.library.core_campaign import seed_core_campaign

            seed_core_campaign(apps)
            request.getfixturevalue("make_profile")("Claim Jumper")
        elif key == "lead-ritual":
            from n26.library import authoring, ritual_focus
            from n26.library.models import ProfileType

            ritual_focus.create()
            cult, _ = ritual_focus._carriers()
            authoring.create_profile(
                "Chaos Spawn", ProfileType.objects.get(name="Fighter"), cult
            )
            authoring.create_pickable(
                "Chaos Corrupted", authoring.create_slot_type("Variant")
            )
            authoring.create_slot_type("Chaos God")
        elif key == "ritual-focus":
            from n26.library import authoring

            authoring.create_pickable(
                "Chaos Corrupted", authoring.create_slot_type("Variant")
            )
        elif key == "death-rites":
            from n26.library import authoring

            request.getfixturevalue("make_profile")("Death-Maiden")
            slot = authoring.create_slot_type("Gang Archetype")
            authoring.create_pickable(
                "Chymist Cult", slot, qualifier="Escher archetype"
            )
        elif key == "auguries":
            request.getfixturevalue("make_profile")("Shivver")
        elif key == "territory-credit-actions":
            make_profile = request.getfixturevalue("make_profile")
            for name in ("Ambot", "Agitator", "Slopper"):
                make_profile(name)
            STANDARD_CONTENT["core-subtypes"].create()
        elif key == "tend-arthromite":
            from n26.library.standard_content import ARTHROMITE_PROFILES, HERDER

            make_profile = request.getfixturevalue("make_profile")
            for name in (*ARTHROMITE_PROFILES, HERDER):
                make_profile(name)
        elif key == "post-cycle-trading-post":
            from n26.library import authoring

            request.getfixturevalue("make_profile")("Underhive Trader")
            authoring.create_skill("Connected")
        elif key == "fit-bionics":
            request.getfixturevalue("make_profile")("Rogue Doc")
        seed = STANDARD_CONTENT[key]
        seed.create()
        present, total = seed.check()
        assert present == total
        assert seed.status() == "complete"

    @pytest.mark.parametrize(
        "key,name,qualifier,total",
        [
            ("modify-mount", "Outrider", "Orlock archetype", 6),
            ("enhance-weapon", "Furnace Brutes", "Goliath archetype", 2),
        ],
    )
    def test_rerunning_grants_the_existing_action_once_to_the_house_archetype(
        self, default_pack, key, name, qualifier, total
    ):
        from n26.library import authoring
        from n26.library.models import Action

        slot = authoring.create_slot_type("Gang Archetype")
        other = authoring.create_pickable(name, slot, qualifier="Escher archetype")
        seed = STANDARD_CONTENT[key]
        seed.create()
        assert seed.check() == (total - 1, total)
        action = Action.objects.get()

        archetype = authoring.create_pickable(name, slot, qualifier=qualifier)
        seed.create()
        seed.create()
        assert seed.check() == (total, total)
        assert archetype.modifiers.filter(adds_assignable__action=action).count() == 1
        assert not other.modifiers.exists()

    def test_a_half_built_library_is_topped_up(self, default_pack):
        """Preserve existing definitions while completing the seed."""
        from n26.library.authoring import create_stat

        create_stat("M", "Movement", is_inches=True)
        seed = STANDARD_CONTENT["model-characteristics"]
        assert seed.status() == "incomplete"

        seed.create()

        assert seed.status() == "complete"
        assert Stat.objects.filter(full_name="Movement").count() == 1

    def test_a_characteristic_made_without_limits_is_given_the_books(
        self, default_pack
    ):
        """The model-characteristics seed fills missing shared-stat limits."""
        from n26.library.authoring import create_stat

        create_stat("S", "Strength")
        STANDARD_CONTENT["model-characteristics"].create()

        strength = Stat.objects.get(full_name="Strength")
        assert (strength.minimum, strength.maximum) == (1, 10)

    def test_a_limit_an_author_set_is_kept(self, default_pack):
        from n26.library.authoring import create_stat

        create_stat("S", "Strength", minimum=2, maximum=8)
        STANDARD_CONTENT["model-characteristics"].create()

        strength = Stat.objects.get(full_name="Strength")
        assert (strength.minimum, strength.maximum) == (2, 8)


def test_core_post_cycle_baseline_preserves_authored_actions(
    author, client, default_pack
):
    from n26.library.models import Action

    expected = {
        "Medical Escort",
        "Fit Bionics",
        "Develop Tactics",
        "Visit Chop Shop",
        "Work Territory",
        "Visit Trading Post",
        "Train",
    }
    train = Action.objects.create(
        name="TRAIN", timing=Action.Timing.RECRUITMENT, staged=True
    )
    train_id = train.pk
    seed = STANDARD_CONTENT["core-post-cycle-actions"]
    assert seed.check() == (1, 7)
    response = client.post("/n26/authoring/foundations/", {"create": seed.key})
    assert response.status_code == 302
    assert seed.check() == (7, 7)
    actions = Action.objects.in_default_pack()
    assert {a.name.lower() for a in actions} == {name.lower() for name in expected}
    assert (
        actions.exclude(pk=train_id).filter(timing=Action.Timing.POST_CYCLE).count()
        == 6
    )
    tactics = actions.get(name="Develop Tactics")
    for rank in ("Leader", "Champion"):
        grant = Subtype.objects.get(name=rank).modifiers.get(
            adds_assignable__action=tactics
        )
        condition = grant.targets_miniature.has_subtypes.get()
        assert condition.negate and condition.subtypes.get().name == "Spyrer"
    identities = set(actions.values_list("pk", flat=True))
    seed.create()
    assert set(actions.values_list("pk", flat=True)) == identities
    train.refresh_from_db()
    assert train.timing == Action.Timing.RECRUITMENT
    assert train.pk == train_id and train.staged and not train.outcomes.exists()


def test_post_cycle_grants_follow_published_specialist_names(
    default_pack, make_profile
):
    from n26.library.models import Action
    from n26.library.standard_content import grant_imported_escort, grant_imported_tend

    STANDARD_CONTENT["medical-escort"].create()
    STANDARD_CONTENT["tend-arthromite"].create()
    herder = make_profile("Nomad Arthromite Herder")
    wytch = make_profile("Chem Wytch")
    apprentice = make_profile("Apprentice Chem Wytch")
    other = make_profile("Chem Wytch", qualifier="Tutorial")
    imported = [herder, wytch, apprentice, other]
    for _ in range(2):
        grant_imported_escort(imported)
        grant_imported_tend(imported)
    escort = Action.objects.get(name="Medical Escort")
    tend = Action.objects.get(name="Tend Arthromite")
    assert herder.modifiers.filter(adds_assignable__action=tend).count() == 1
    assert wytch.modifiers.filter(adds_assignable__action=escort).count() == 1
    assert wytch.modifiers.filter(contributes_to_counter__amount=20).count() == 1
    for profile in (apprentice, other):
        assert not profile.modifiers.filter(adds_assignable__action=escort).exists()


class TestWhatTheSeedsCreate:
    def test_the_model_characteristics_are_the_thirteen(self, default_pack):
        STANDARD_CONTENT["model-characteristics"].create()

        shape = StatlineType.objects.get(name=MODEL_STATLINE)
        printed = [type_stat.short_name for type_stat in shape.stats.all()]
        assert printed == [short for short, _, _, _ in MODEL_CHARACTERISTICS]
        assert printed[:3] == ["M", "WS", "BS"]
        assert printed[-4:] == ["Ld", "Cl", "Wil", "Int"]

        # Psychology characteristics use plain numbers.
        for short in ("Ld", "Cl", "Wil", "Int"):
            assert not Stat.objects.get(short_name=short).is_target

    def test_both_profile_types_are_created(self, default_pack):
        STANDARD_CONTENT["model-characteristics"].create()

        fighter = ProfileType.objects.get(name="Fighter")
        vehicle = ProfileType.objects.get(name="Vehicle")
        # Both profile types share the model statline.
        assert fighter.statline_type == vehicle.statline_type

    def test_the_weapon_shape_reuses_the_fighters_strength(self, default_pack):
        """Model and weapon statlines share one Strength definition."""
        STANDARD_CONTENT["model-characteristics"].create()
        STANDARD_CONTENT["weapon-characteristics"].create()

        assert Stat.objects.filter(full_name="Strength").count() == 1
        weapon = StatlineType.objects.get(name=WEAPON_STATLINE)
        printed = [t.short_name for t in weapon.stats.all()]
        # The weapon statline displays shared Strength as Str rather than S.
        assert printed == ["SR", "LR", "Str", "AP", "L"]
        assert weapon.stats.get(stat__full_name="Strength").stat.short_name == "S"

    def test_either_shape_may_be_seeded_first(self, default_pack):
        """Seed order must preserve shared definitions and statline-specific headings."""
        STANDARD_CONTENT["weapon-characteristics"].create()
        STANDARD_CONTENT["model-characteristics"].create()

        assert Stat.objects.filter(full_name="Strength").count() == 1
        model = StatlineType.objects.get(name=MODEL_STATLINE)
        weapon = StatlineType.objects.get(name=WEAPON_STATLINE)
        assert model.stats.get(stat__full_name="Strength").short_name == "S"
        assert weapon.stats.get(stat__full_name="Strength").short_name == "Str"

    def test_the_core_subtypes_arrive_named(self, default_pack):
        STANDARD_CONTENT["core-subtypes"].create()
        names = set(Subtype.objects.values_list("name", flat=True))
        assert {"Leader", "Champion", "Ganger", "Wyrd", "Mounted"} <= names
        assert {"Walker", "Wheeled", "Skimmer"} <= names  # vehicles too

    def test_the_gang_types_arrive_named_and_nothing_more(self, default_pack):
        """Gang-type seeds create names without authored budgets, profiles or rules."""
        from n26.library.models import GangType

        STANDARD_CONTENT["gang-types"].create()
        names = set(GangType.objects.values_list("name", flat=True))
        assert {"Escher", "Goliath", "Ash Waste Nomads", "Venators"} <= names
        assert GangType.objects.count() == 17
        assert GangType.objects.get(name="Escher").starting_credits is None


class TestThePage:
    def test_it_shows_status_before_and_after(self, author, client, default_pack):
        url = "/n26/authoring/foundations/"
        before = client.get(url)
        entry = next(
            item
            for item in before.context["entries"]
            if item["key"] == "model-characteristics"
        )
        assert entry["status"] == "missing"
        assert entry["present"] == 0

        posted = client.post(url, {"create": "model-characteristics"})
        assert posted.status_code == 302
        after = client.get(url)
        entry = next(
            item
            for item in after.context["entries"]
            if item["key"] == "model-characteristics"
        )
        assert entry["status"] == "complete"
        assert entry["present"] == entry["total"] > 0
        from n26.tests.test_react_helpers import island_props

        props = island_props(after, "authoring-foundations")
        row = next(
            item for item in props["entries"] if item["name"] == "Model characteristics"
        )
        assert row["status"] == "complete"
        assert ProfileType.objects.filter(name="Fighter").exists()

    def test_creating_needs_a_real_seed(self, author, client, default_pack):
        assert (
            client.post(
                "/n26/authoring/foundations/", {"do": "seed:nonsense"}
            ).status_code
            == 404
        )

    def test_it_shows_the_types_it_created(self, author, client, default_pack):
        """Foundations lists the two seeded profile types."""
        from n26.tests.test_react_helpers import island_props

        STANDARD_CONTENT["model-characteristics"].create()
        props = island_props(
            client.get("/n26/authoring/foundations/"), "authoring-foundations"
        )
        names = {row["name"] for row in props["profileTypes"]}
        assert "Fighter" in names and "Vehicle" in names
        for profile_type in ProfileType.objects.in_default_pack():
            assert any(
                row["url"] == f"/n26/authoring/profile-type/{profile_type.pk}/"
                for row in props["profileTypes"]
            )

    def test_it_links_to_each_kinds_own_page(self, author, client, default_pack):
        from n26.tests.test_react_helpers import island_props

        props = island_props(
            client.get("/n26/authoring/foundations/"), "authoring-foundations"
        )
        urls = {kind["url"] for kind in props["kinds"]}
        for kind in ("stat", "statline-type"):
            assert f"/n26/authoring/{kind}/" in urls


class TestTheFoundationPages:
    """Foundation pages expose stat and statline authoring."""

    def test_a_stat_has_its_own_page(self, author, client, default_pack):
        client.post(
            "/n26/authoring/stat/new/",
            {"short_name": "Ht", "full_name": "Heat"},
        )
        assert Stat.objects.get(full_name="Heat").short_name == "Ht"

    def test_a_type_cannot_be_invented(self, author, client, default_pack):
        """Profile types are limited to Fighter and Vehicle; no authoring page creates
        another.
        """
        assert client.get("/n26/authoring/profile-type/").status_code == 404
        assert set(ProfileType.objects.values_list("name", flat=True)) == set()

        STANDARD_CONTENT["model-characteristics"].create()
        assert set(ProfileType.objects.values_list("name", flat=True)) == {
            "Fighter",
            "Vehicle",
        }

    def test_a_statline_shape_is_built_a_stat_at_a_time_in_order(
        self, author, client, default_pack
    ):
        """Add statline columns individually, appending them in display order."""
        response = client.post("/n26/authoring/statline-type/new/", {"name": "Vehicle"})
        shape = StatlineType.objects.get(name="Vehicle")
        assert response["Location"] == f"/n26/authoring/statline-type/{shape.pk}/"

        from n26.library.authoring import create_stat

        for short, full in (("T", "Toughness"), ("W", "Wounds"), ("Sv", "Save")):
            client.post(
                f"/n26/authoring/statline-type/{shape.pk}/",
                {"stat": str(create_stat(short, full).pk)},
            )

        assert [t.short_name for t in shape.stats.all()] == ["T", "W", "Sv"]

    def test_the_shape_shows_its_columns_as_it_prints_them(
        self, author, client, default_pack
    ):
        """Display each column’s group-start and highlight flags without repeating the
        statline name.
        """
        from n26.library.authoring import create_stat

        client.post("/n26/authoring/statline-type/new/", {"name": "Model"})
        shape = StatlineType.objects.get(name="Model")
        client.post(
            f"/n26/authoring/statline-type/{shape.pk}/",
            {"stat": str(create_stat("M", "Movement", is_inches=True).pk)},
        )
        client.post(
            f"/n26/authoring/statline-type/{shape.pk}/",
            {
                "stat": str(create_stat("Ld", "Leadership").pk),
                "is_highlighted": "on",
                "is_first_of_group": "on",
            },
        )

        body = client.get(f"/n26/authoring/statline-type/{shape.pk}/").content.decode()
        assert "M (Movement)" in body
        assert "starts a group" in body
        assert "highlighted" in body
        assert "Model — Ld" not in body  # no redundant prefix

    def test_a_shape_can_head_a_column_its_own_way(self, author, client, default_pack):
        """Statline-specific headings override display without changing the shared Stat."""
        from n26.library.authoring import create_stat

        client.post("/n26/authoring/statline-type/new/", {"name": "Weapon"})
        shape = StatlineType.objects.get(name="Weapon")
        client.post(
            f"/n26/authoring/statline-type/{shape.pk}/",
            {
                "stat": str(create_stat("S", "Strength").pk),
                "short_name_override": "Str",
            },
        )

        (row,) = shape.stats.all()
        assert (row.short_name, row.stat.short_name) == ("Str", "S")

        body = client.get(f"/n26/authoring/statline-type/{shape.pk}/").content.decode()
        assert "S (Strength)" in body
        assert "prints as Str" in body

    def test_a_column_that_says_nothing_keeps_the_stats_own_name(
        self, author, client, default_pack
    ):
        from n26.library.authoring import create_stat

        client.post("/n26/authoring/statline-type/new/", {"name": "Model"})
        shape = StatlineType.objects.get(name="Model")
        client.post(
            f"/n26/authoring/statline-type/{shape.pk}/",
            {"stat": str(create_stat("S", "Strength").pk), "short_name_override": ""},
        )

        (row,) = shape.stats.all()
        assert row.short_name == "S"
        body = client.get(f"/n26/authoring/statline-type/{shape.pk}/").content.decode()
        assert "prints as" not in body

    def test_a_shape_can_mark_where_a_group_starts(self, author, client, default_pack):
        from n26.library.authoring import create_stat

        client.post("/n26/authoring/statline-type/new/", {"name": "Fighter"})
        shape = StatlineType.objects.get(name="Fighter")
        client.post(
            f"/n26/authoring/statline-type/{shape.pk}/",
            {
                "stat": str(create_stat("Ld", "Leadership").pk),
                "is_highlighted": "on",
                "is_first_of_group": "on",
            },
        )
        (row,) = shape.stats.all()
        assert row.is_highlighted and row.is_first_of_group

    def test_staff_only(self, client, default_pack):
        assert client.get("/n26/authoring/foundations/").status_code == 302


class TestSeededContentIsUsable:
    def test_a_weapon_authored_on_seeded_stats_renders(
        self, author, client, default_pack
    ):
        """Seed characteristics, author a weapon through pages and render it on a hired
        fighter.
        """
        from n26.core.render import render_gang
        from n26.library.authoring import create_profile, create_trait, set_statline
        from n26.library.models import Weapon
        from n26.tests.sandbox.actions import found_gang, give_weapon, hire

        STANDARD_CONTENT["model-characteristics"].create()
        STANDARD_CONTENT["weapon-characteristics"].create()

        weapon_shape = StatlineType.objects.get(name=WEAPON_STATLINE)
        client.post(
            "/n26/authoring/weapon/new/",
            {
                "name": "Lasgun",
                "slots": "1",
                "statline_type": str(weapon_shape.pk),
                "price": "15",
                "trade_point_price": "0",
            },
        )
        lasgun = Weapon.objects.get(name="Lasgun")
        client.post(
            f"/n26/authoring/weapons/{lasgun.pk}/add-profile/",
            {
                "name": "Standard",
                "price": "0",
                "trade_point_price": "0",
                "traits": [str(create_trait("Plentiful").pk)],
                "short_range": "12",
                "long_range": "24",
                "strength": "3",
                "armour_piercing": "-",
                "lethality": "1",
            },
        )

        # Use the seeded fighter statline with the authored weapon.
        from n26.library.models import GangType

        gang_type = GangType.objects.create(name="Escher")
        ganger = create_profile(
            "Gang Sister", ProfileType.objects.get(name="Fighter"), gang_type, price=50
        )
        set_statline(
            ganger,
            movement=5,
            weapon_skill=4,
            ballistic_skill=4,
            strength=3,
            toughness=3,
            wounds=1,
            initiative=4,
            attacks=1,
            save=6,
            leadership=6,
            cool=6,
            willpower=6,
            intelligence=6,
        )
        gang = found_gang(
            "The Seeded",
            gang_type,
            owner=User.objects.create_user("seeder"),
            budget=500,
        )
        fighter = hire(gang, ganger, "Yolanda", paid=50)
        give_weapon(fighter, lasgun, paid=15)

        from n26.core.render_text import render_model_card

        (card,) = render_gang(gang).models
        text = "\n".join(render_model_card(card))
        print("\n" + text)
        assert "Ld" in text and "6" in text  # head stats, plain numbers
        assert "Lasgun" in text
        assert '12"' in text  # the seeded stat's own formatting


class TestTheSkills:
    """Seed skill names, categories and roll positions without modelling their rulebook
    effects.
    """

    def test_the_six_sets_and_the_inherent_one(self, default_pack):
        from n26.library.models import Category, Section

        STANDARD_CONTENT["skills"].create()

        section = Section.objects.get(name="Skills")
        sets = list(
            Category.objects.filter(section=section).values_list("name", flat=True)
        )
        assert sets == [
            "Agility",
            "Brawn",
            "Combat",
            "Cunning",
            "Savant",
            "Shooting",
            "Inherent",
        ]

    def test_a_skill_knows_its_set_and_its_d6_number(self, default_pack):
        from n26.library.models import Skill

        STANDARD_CONTENT["skills"].create()

        catfall = Skill.objects.get(name="Catfall")
        assert catfall.category.name == "Agility"
        assert catfall.position == 1  # rolled on a 1
        assert Skill.objects.get(name="Sprint").position == 6

        # Skill positions preserve roll-table order.
        agility = Skill.objects.filter(category__name="Agility").order_by("position")
        assert [skill.name for skill in agility] == [
            "Catfall",
            "Clamber",
            "Dodge",
            "Mighty Leap",
            "Spring Up",
            "Sprint",
        ]

    def test_the_inherent_skills_are_rolled_for_on_no_table(self, default_pack):
        """Inherent skills have no D6 position."""
        from n26.library.models import Skill

        STANDARD_CONTENT["skills"].create()

        juggernaut = Skill.objects.get(name="Juggernaut")
        assert juggernaut.category.name == "Inherent"
        assert juggernaut.position == 0

    def test_all_thirty_nine(self, default_pack):
        from n26.library.models import Skill

        STANDARD_CONTENT["skills"].create()
        assert Skill.objects.count() == 39  # 6 sets of 6, plus 3 inherent

    def test_it_reports_and_tops_up_like_the_rest(self, default_pack):
        from n26.library.authoring import create_skill

        item = STANDARD_CONTENT["skills"]
        assert item.status() == "missing"

        create_skill("Catfall")  # Existing partial content.
        assert item.status() == "incomplete"

        item.create()
        assert item.status() == "complete"
        item.create()
        assert item.status() == "complete"


@pytest.mark.parametrize("kind", ["skill", "power"])
def test_skill_foundations_reject_an_occupied_result_without_partial_seeding(
    default_pack, kind
):
    from django.core.exceptions import ValidationError

    from n26.library import authoring as a
    from n26.library.models import Category, Skill

    category = a.create_category("Skills", "Agility")
    getattr(a, f"create_{kind}")("Authored result", category=category, position=3)
    skill_count = Skill.objects.count()
    with pytest.raises(ValidationError, match="already uses D6 result 3"):
        STANDARD_CONTENT["skills"].create()
    assert Skill.objects.count() == skill_count
    assert not Skill.objects.filter(name="Catfall").exists()
    assert Category.objects.count() == 1


def test_foundations_page_reports_a_number_collision_to_the_author(
    client, author, default_pack
):
    from n26.library import authoring as a
    from n26.library.models import Skill

    category = a.create_category("Skills", "Agility")
    a.create_power("Authored result", category=category, position=3)
    response = client.post(
        "/n26/authoring/foundations/", {"create": "skills"}, follow=True
    )
    assert response.status_code == 200
    assert "already uses D6 result 3" in response.content.decode()
    assert not Skill.objects.exists()


def test_foundations_page_reports_an_existing_conflicting_train(
    client, author, default_pack
):
    from n26.library import authoring
    from n26.library.models import Action, Counter

    existing = authoring.create_action("Train", "post_cycle")
    counters = Counter.objects.count()
    response = client.post(
        "/n26/authoring/foundations/", {"create": "train-action"}, follow=True
    )

    assert response.status_code == 200
    assert (
        "Another Train action in the default pack conflicts"
        in response.content.decode()
    )
    assert Action.objects.get(name="Train") == existing
    assert Counter.objects.count() == counters


def test_death_rites_finishes_after_import_and_keeps_authored_changes(
    default_pack, make_profile
):
    from n26.library import authoring, death_rites
    from n26.library.models import Action

    death_rites.create()
    assert death_rites.check() == (1, 3)
    profile = make_profile("Death-Maiden")
    death_rites.grant_imported([profile])
    assert death_rites.check() == (2, 3)
    slot = authoring.create_slot_type("Gang Archetype")
    cult = authoring.create_pickable("Chymist Cult", slot, qualifier="Escher archetype")
    death_rites.grant_imported([cult])
    rule = Action.objects.get(name="Death Rites").outcomes.get().outcome.model_check
    modifier = rule.pass_result.effects.modifiers.get().changes_stat
    modifier.amount = 2
    modifier.save()
    death_rites.create()
    modifier.refresh_from_db()
    assert modifier.amount == 2
    assert death_rites.check() == (3, 3)
    assert (
        cult.modifiers.filter(adds_assignable__action__name="Death Rites").count() == 1
    )


def test_migrate_selected_fighter_warning_preserves_shared_and_mixed_outcomes(
    default_pack, make_profile
):
    from importlib import import_module
    from types import SimpleNamespace

    from django.db import connection

    from gyrinx.historical_state import historical_state
    from n26.library import authoring
    from n26.library.forms import generate_form
    from n26.library.models import Action, SlotType
    from n26.library.specs import specs

    person_type = make_profile("Fighter").profile_type
    injuries = SlotType.objects.create(name="Injuries", is_lasting_effect=True)

    def outcome(name, enabled):
        config = authoring.remove_selected_effects(
            injuries, 10, other_model_type=person_type
        )
        config.warn_patient_action = enabled
        config.save(update_fields=["warn_patient_action"])
        return authoring.create_outcome(name, config)

    flagged, ordinary = (
        outcome("Other fighter rests", True),
        outcome("Other fighter acts", False),
    )

    def action(name, outcomes):
        return authoring.create_action(
            name, "post_cycle", requires_ended_cycle=True, outcomes=outcomes
        )

    first = action("First", [flagged])
    shared = action("Shared", [flagged])
    mixed = action("Mixed", [ordinary, flagged])
    unflagged = action("Unflagged", [ordinary])
    outside_sequence = authoring.create_action(
        "After a cycle", "post_cycle", outcomes=[flagged]
    )
    node = "0145_action_selected_fighter_warning"
    migration = import_module(f"n26.library.migrations.{node}")
    migration.move_warnings(
        historical_state([("library", node)]).apps,
        SimpleNamespace(connection=connection),
    )
    for row, expected in [
        (first, True),
        (shared, True),
        (mixed, None),
        (unflagged, False),
        (outside_sequence, None),
    ]:
        row.refresh_from_db()
        assert row.warn_selected_fighter_action is expected
    # A worker still running the previous release can insert an Action after migration.
    old_action = historical_state(
        [("library", "0144_fighter_check_results")]
    ).apps.get_model("library", "Action")
    old_row = old_action.objects.get(pk=first.pk)
    old_row.pk = None
    old_row.name = "During rollout"
    old_row.save(force_insert=True)
    inserted = Action.objects.get(pk=old_row.pk)
    assert inserted.warn_selected_fighter_action is None
    assert inserted.foundation_key is None
    form = generate_form(specs()["create_action"]).opened_on(mixed)
    field = form.fields["warn_selected_fighter_action"]
    assert field.clean("") is None and field.clean("False") is False


def test_repeat_migration_only_matches_the_previous_exception(homebrew):
    from importlib import import_module
    from types import SimpleNamespace

    from django.db import connection

    from gyrinx.historical_state import historical_state
    from n26.library import authoring
    from n26.library.models import Action

    name = "Suit Evolution"
    ordinary = authoring.create_action(name.lower(), "post_cycle")
    custom = authoring.create_action(name, "post_cycle", pack=homebrew)
    qualified = authoring.create_action(name, "post_cycle", qualifier="Other")
    node = "0153_cycle_repeat_use"
    migration = import_module(f"n26.library.migrations.{node}")
    apps = historical_state([("library", node)]).apps
    for _ in range(2):
        migration.configure_repeat_use(apps, SimpleNamespace(connection=connection))
    ordinary.refresh_from_db()
    assert ordinary.allow_repeat_in_cycle
    assert not ordinary.requires_ended_cycle
    assert not Action.objects.filter(
        pk__in=[custom.pk, qualified.pk], allow_repeat_in_cycle=True
    ).exists()

    Action.objects.filter(pk=ordinary.pk).update(
        allow_repeat_in_cycle=False, foundation_key="other"
    )
    migration.configure_repeat_use(apps, SimpleNamespace(connection=connection))
    ordinary.refresh_from_db()
    assert not ordinary.allow_repeat_in_cycle

    previous = historical_state([("library", "0152_train_cycle_entry")]).apps
    old = previous.get_model("library", "Action").objects.get(pk=custom.pk)
    old.pk = None
    old.name = "Old writer"
    old.save(force_insert=True)
    assert not Action.objects.get(pk=old.pk).allow_repeat_in_cycle


def test_ritual_verdict_migration_leaves_custom_results_alone(
    default_pack, homebrew, make_profile
):
    from importlib import import_module
    from types import SimpleNamespace

    from django.db import connection

    from gyrinx.historical_state import historical_state
    from n26.library import authoring

    replacement = make_profile("Spawn")

    def roll(name, pack, key):
        table = authoring.roll_for_result(
            "2d6",
            [],
            [
                ("Unworthy", [{"low": None, "high": 2}], [], "clear", replacement, []),
                ("No answer", [{"low": 3, "high": 8}], [], "", None, []),
                ("Heeded", [{"low": 9, "high": None}], [], "set", None, []),
            ],
            pack=pack,
        )
        action = authoring.create_action(
            name,
            "post_cycle",
            pack=pack,
            outcomes=[authoring.create_outcome(name, table, pack=pack)],
        )
        if key:
            authoring.revise(action, foundation_key=key)
        return table

    standard = roll("Call the gods", default_pack, "lead-ritual")
    unrelated = roll("Lead Ritual", default_pack, None)
    custom = roll("Lead Ritual", homebrew, "lead-ritual")
    node = "0154_roll_result_verdict"
    migration = import_module(f"n26.library.migrations.{node}")
    apps = historical_state([("library", node)]).apps
    migration.label_ritual_results(apps, SimpleNamespace(connection=connection))
    assert dict(standard.results.values_list("name", "verdict")) == {
        "Unworthy": "failure",
        "No answer": "",
        "Heeded": "success",
    }
    authoring.revise(standard.results.get(name="Heeded"), verdict="failure")
    migration.label_ritual_results(apps, SimpleNamespace(connection=connection))
    assert standard.results.get(name="Heeded").verdict == "failure"
    assert not custom.results.exclude(verdict="").exists()
    assert not unrelated.results.exclude(verdict="").exists()


def test_existing_bionics_and_unseeded_death_rites_with_catalogue(
    default_pack, make_profile
):
    from importlib import import_module
    from types import SimpleNamespace

    from django.db import connection

    from gyrinx.historical_state import historical_state
    from n26.library import authoring
    from n26.library.models import Action

    make_profile("Rogue Doc")
    make_profile("Death-Maiden")
    slot = authoring.create_slot_type("Gang Archetype")
    cult = authoring.create_pickable("Chymist Cult", slot, qualifier="Escher archetype")
    STANDARD_CONTENT["medical-escort"].create()
    bionics, rites = STANDARD_CONTENT["fit-bionics"], STANDARD_CONTENT["death-rites"]
    bionics.create()
    action = Action.objects.get(name="Fit Bionics")
    outcome = action.outcomes.get().outcome
    config = outcome.remove_selected_effects
    assert config.warn_patient_action is True
    Action.objects.filter(pk=action.pk).update(warn_selected_fighter_action=False)

    node = "0145_action_selected_fighter_warning"
    import_module(f"n26.library.migrations.{node}").move_warnings(
        historical_state([("library", node)]).apps,
        SimpleNamespace(connection=connection),
    )
    action.refresh_from_db()
    assert action.warn_selected_fighter_action is True
    assert bionics.status() == "complete" and rites.status() == "missing"

    for _ in range(2):
        bionics.create()
        rites.create()
    assert bionics.status() == rites.status() == "complete"
    assert action.outcomes.get().outcome == outcome
    conversion = Action.objects.get(name="Death Rites")
    assert conversion.warn_selected_fighter_action is True
    assert conversion.outcomes.get().outcome.model_check.warn_patient_action is True
    assert conversion.use_price.get().amount == 60
    assert cult.modifiers.filter(adds_assignable__action=conversion).count() == 1

    for item in (action, conversion):
        authoring.revise(item, warn_selected_fighter_action=False)
    bionics.create()
    rites.create()
    assert bionics.status() == rites.status() == "complete"
    for item in (action, conversion):
        item.refresh_from_db()
        assert item.warn_selected_fighter_action is False


def test_lead_ritual_waits_for_cult_profile_and_resumes_after_variant_import(
    default_pack,
):
    from n26.library import authoring, lead_ritual, ritual_focus
    from n26.library.models import Action, ProfileType

    lead_ritual.create()
    assert lead_ritual.check() == (0, 3)
    cult, _ = ritual_focus._carriers()
    fighter = ProfileType.objects.get(name="Fighter")
    authoring.create_profile(
        "Chaos Spawn",
        fighter,
        authoring.create_gang_type("Other cult"),
        qualifier="Other",
    )
    lead_ritual.create()
    assert not Action.objects.filter(foundation_key=lead_ritual.KEY).exists()
    spawn = authoring.create_profile("Chaos Spawn", fighter, cult, price=130)
    lead_ritual.create()
    assert lead_ritual.check() == (2, 3)
    ritual = Action.objects.get(foundation_key=lead_ritual.KEY)
    authoring.revise(ritual, name="Invoke")
    variant = authoring.create_pickable(
        "Chaos Corrupted", authoring.create_slot_type("Variant")
    )
    slot = authoring.create_slot_type("Chaos God")
    authoring.create_pickable("Blood God", slot)
    lead_ritual.create()
    lead_ritual.create()
    assert lead_ritual.check() == (3, 3)
    ritual.refresh_from_db()
    assert ritual.name == "Invoke"
    table = ritual.outcomes.get().outcome.roll_for_result
    assert table.match_when == variant
    assert table.match_slot_type == slot
    assert table.gang_picklist.members.count() == 4
    assert table.results.get(name="Unworthy").replacement_profile == spawn
    assert len(table.results.get(name="Unworthy").replacement_rolls) == 7


def test_boon_grants_follow_the_alliance_and_resume_after_profile_import(
    default_pack, make_profile, owner
):
    from django.apps import apps

    from n26.core.access import actions_for
    from n26.core.models import Assignment
    from n26.core.operations import operation
    from n26.library import asset_actions as seed
    from n26.library import authoring
    from n26.library.alliance_slot import HOUSE
    from n26.library.core_campaign import seed_core_campaign
    from n26.library.models import Action, Pickable, Slot
    from n26.tests.sandbox.actions import (
        found_campaign,
        found_gang,
        hire,
        join_campaign,
    )

    seed.create()
    assert seed.check() == (0, 4)
    seed_core_campaign(apps)
    seed.create()
    assert seed.check() == (3, 4)
    tithe = Action.objects.get(foundation_key=seed.TITHE)
    authoring.revise(tithe, name="Second harvest")
    jumper = make_profile(seed.JUMPER)
    seed.create()
    seed.create()
    assert seed.check() == (4, 4)
    campaign = found_campaign("Sunrise", seed._territory().campaign_type, owner=owner)
    gang = found_gang("Pilgrims", jumper.gang_type, owner=owner, budget=500)
    join_campaign(gang, campaign, actor=owner)
    specialist = hire(gang, jumper, "Soot", actor=owner)
    assert "Claim Jump" in [o.action.name for o in actions_for(specialist)]
    fighter = hire(gang, make_profile("Watch"), "Ward", actor=owner)
    with operation(gang, actor=owner) as op:
        op.assign(Subtype.objects.get(name="Champion"), miniature=fighter)
    assert tithe.pk not in [o.action.pk for o in actions_for(fighter)]
    with operation(gang, actor=owner) as op:
        op.choose(
            Assignment.objects.get(gang=gang, campaign_type=campaign.campaign_type),
            Pickable.objects.get(name=HOUSE),
            slot=Slot.objects.get(name=seed.ALLIANCE),
        )
    assert "Second harvest" in [o.action.name for o in actions_for(fighter)]
    assert tithe.pk not in [o.action.pk for o in actions_for(specialist)]
