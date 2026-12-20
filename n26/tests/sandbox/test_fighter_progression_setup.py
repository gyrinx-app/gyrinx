"""Foundation setup is opt-in, repeatable, and resolves promotions at earned ranks."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import transaction
from django.urls import reverse

from n26.core.card import build_card, build_modifier_index, carriers
from n26.core.effects import compute
from n26.core.models import (
    ActionAllowance,
    ActionRecord,
    Assignment,
    LedgerEvent,
)
from n26.core.operations import Refusal, operation
from n26.core.rating import read_rating_receipt
from n26.core.reconcile import assert_reconciled
from n26.core.render import build_model_card
from n26.library import authoring as a
from n26.library.fighter_action_setup import (
    ProgressionSetupConflict,
    attach_fighter_progression,
    prepare_fighter_progression,
    progression_plan,
)
from n26.library.models import (
    Action,
    AdvancementPromotion,
    Category,
    CollectionSection,
    Counter,
    Dice,
    Hidden,
    Modifier,
    Pickable,
    ProfileType,
    Rule,
    Skill,
    Stat,
    Subtype,
    Trait,
)
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import found_gang, give_weapon, hire
from n26.tests.sandbox.test_action_client import post_action
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


def _errors(response):
    return (
        response.context["form"].errors
        if response.context and "form" in response.context
        else response.content.decode()[:800]
    )


def _prepare_progression_content(
    make_profile, make_statline, opening_xp, *, prepared_catalogue=False
):
    profile = make_profile("Test prospect", staged=True, price=100)
    make_statline(profile)
    if not prepared_catalogue:
        prepare_fighter_progression()
    a.add_built_in(profile, Counter.objects.get(name="XP"), amount=opening_xp)
    prospect = Subtype.objects.get(name="Prospect")
    a.modifier(
        "Prospect rank", a.targets_model(), a.ef_adds(prospect), attach_to=profile
    )
    attach_fighter_progression()
    profile.refresh_from_db()
    owner = User.objects.create_user("progression-player")
    action = Action.objects.get(name="Advancement")
    outcome = action.outcomes.get().outcome
    return SimpleNamespace(profile=profile, owner=owner, action=action, outcome=outcome)


def _found_progression(content, gang_type):
    gang = found_gang("The Climbers", gang_type, owner=content.owner, budget=1000)
    fighter = hire(gang, content.profile, "Kara")
    xp = Assignment.objects.get(miniature_root=fighter, counter__name="XP")
    return SimpleNamespace(**vars(content), gang=gang, fighter=fighter, xp=xp)


@pytest.fixture(scope="class")
def _prepared_promotion_catalogue(django_db_setup, django_db_blocker):
    """Promotion cases start from one prepared catalogue, isolated by rollback."""
    with django_db_blocker.unblock(), transaction.atomic():
        prepare_fighter_progression()
        try:
            yield
        finally:
            transaction.set_rollback(True)


@pytest.fixture
@library_setup
def progression_content(default_pack, make_profile, make_statline):
    return _prepare_progression_content(make_profile, make_statline, 12)


@pytest.fixture
@library_setup
def progression(
    default_pack, make_profile, make_statline, gang_type, counter_tracking, request
):
    content = _prepare_progression_content(
        make_profile, make_statline, getattr(request, "param", 12)
    )
    return _found_progression(content, gang_type)


def _computed(fighter):
    card = build_card(fighter)
    return compute(card, build_modifier_index(carriers(card)))


def _earned(progression, threshold):
    with operation(progression.gang, actor=progression.owner) as op:
        # Opening XP is not earned XP: only this crossing grants an allowance.
        assert progression.xp.counter_value.value == threshold - 1
        op.tally(progression.xp, 1)
    return ActionAllowance.objects.get(fighter=progression.fighter, threshold=threshold)


def _start(client, progression, allowance):
    client.force_login(progression.owner)
    with operation(progression.gang, actor=progression.owner) as op:
        record = op.start_action(
            progression.fighter, progression.action, uuid4(), allowance=allowance
        )
        record = op.save_action_choices(record, outcome=progression.outcome, terms={})
    return record, reverse(
        "n26-action-flow", args=[progression.fighter.pk, record.pk, "choose"]
    )


class TestFoundationSetup:
    """Test preparation cannot attach progression to an existing live profile."""

    @pytest.mark.parametrize(
        "kind,name",
        [
            ("pickable", "Ganger specialist: Scout"),
            ("pickable", "Scout"),
            ("picklist", "Prospect promotion"),
            ("slot", "Prospect promotion"),
        ],
    )
    def test_preparation_refuses_another_slot_types_content_without_changes(
        self, default_pack, kind, name
    ):
        slot_type = a.create_slot_type("Unrelated choice")
        if kind == "slot":
            table = a.create_picklist("Unrelated results", slot_type)
            existing = a.create_slot(name, slot_type, picklist=table)
        else:
            existing = getattr(a, f"create_{kind}")(name, slot_type)
        before = existing.modified
        counts = (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )
        with pytest.raises(
            ProgressionSetupConflict, match="already uses another slot type"
        ):
            prepare_fighter_progression()
        existing.refresh_from_db()
        assert existing.slot_type == slot_type
        assert existing.modified == before
        assert counts == (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )
        assert not AdvancementPromotion.objects.exists()

    @pytest.mark.parametrize("mode", ["prepare", "staged", "live"])
    def test_foundations_reports_setup_conflicts_without_changing_content(
        self, client, default_pack, mode
    ):
        owner = User.objects.create_user("content-author", is_staff=True)
        client.force_login(owner)
        kind = a.create_slot_type("Unrelated choice")
        pick = a.create_pickable("Scout", kind)
        counts = (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )
        url = reverse("authoring-foundations")
        page = client.get(url + "?progression=live")
        response = post_action(
            client,
            url,
            {"progression": mode, "plan": page.context["progression_token"]},
            follow=True,
        )
        assert response.status_code == 200
        assert response.redirect_chain == [(url, 302)]
        assert "already uses another slot type" in response.content.decode()
        pick.refresh_from_db()
        assert pick.slot_type == kind
        assert counts == (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )

    @pytest.mark.parametrize("state", ["live", "archived"])
    def test_preparation_preserves_incompatible_marker_states(
        self, default_pack, state
    ):
        marker = a.create_hidden(
            "Promotion", staged=state != "live", archived=state == "archived"
        )
        before = marker.staged, marker.archived, marker.modified
        counts = (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )
        with pytest.raises(
            ProgressionSetupConflict, match="must be staged and unarchived"
        ):
            prepare_fighter_progression()
        marker.refresh_from_db()
        assert (marker.staged, marker.archived, marker.modified) == before
        assert counts == (
            Modifier.objects.count(),
            Pickable.objects.count(),
            Action.objects.count(),
        )
        assert not AdvancementPromotion.objects.exists()

    def test_preparation_is_repeatable_and_live_profiles_are_untouched(
        self, default_pack, make_profile
    ):
        profile = make_profile("Live ganger")
        assert not Action.objects.filter(name="Advancement").exists()
        rule = prepare_fighter_progression()
        counts = Modifier.objects.count(), Pickable.objects.count()
        assert prepare_fighter_progression() == rule
        assert counts == (Modifier.objects.count(), Pickable.objects.count())
        assert Hidden.objects.get(name="Promotion") == rule
        assert not Rule.objects.filter(
            name__in=["Fighter progression", "Outcast leader progression", "Promotion"]
        ).exists()
        assert not profile.modifiers.exists()
        assert attach_fighter_progression() == 0
        profile.refresh_from_db()
        assert profile.built_ins_id is None

    def test_progression_access_has_no_internal_special_rule_lines(self, progression):
        from n26.core.access import actions_for

        computed = _computed(progression.fighter)
        card = build_model_card(
            progression.fighter, card=computed.card, computed=computed
        )
        assert not card.rules
        assert progression.action in {
            access.action for access in actions_for(progression.fighter)
        }
        assert AdvancementPromotion.objects.get(threshold=13).requires_hidden_id

    def test_live_setup_preserves_starting_xp_and_excludes_hired_guns_and_delegations(
        self, default_pack, make_profile
    ):
        ordinary = make_profile("Ganger")
        hired = make_profile(
            "Mercenary",
            category=a.create_category("Supplementary profiles", "Hired Guns"),
        )
        ally = make_profile("Envoy", category=a.create_category("Allies", "Delegation"))
        persona = make_profile(
            "Named mercenary", category=a.create_category("Dramatis Personae", "Named")
        )
        prepare_fighter_progression()
        xp = Counter.objects.get(name="XP")
        a.add_built_in(ordinary, xp, amount=7)
        assert attach_fighter_progression(staged_only=False) == 1
        assert attach_fighter_progression(staged_only=False) == 0
        ordinary.refresh_from_db()
        assert ordinary.built_ins.members.get(counter=xp).amount == 7
        for profile in (hired, ally, persona):
            assert not profile.modifiers.exists()
        assert sum(bool(row.excluded) for row in progression_plan()) == 3

    def test_preparing_content_does_not_invalidate_a_pending_review(
        self, client, progression
    ):
        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(response.url)
        token = page.context["form"]["review"].value()
        prepare_fighter_progression()
        response = post_action(client, response.url, {"review": token})
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED

    def test_the_live_rollout_requires_a_current_signed_preview(
        self, client, progression_content, make_profile
    ):
        progression_content.owner.is_staff = True
        progression_content.owner.save()
        client.force_login(progression_content.owner)
        live = make_profile("Live recruit")
        address = reverse("authoring-foundations")
        assert post_action(client, address, {"progression": "live"}).status_code == 302
        assert not live.modifiers.exists()
        page = client.get(address + "?progression=live")
        token = page.context["progression_token"]
        new = make_profile("Imported after review")
        assert (
            post_action(
                client, address, {"progression": "live", "plan": token}
            ).status_code
            == 302
        )
        assert not live.modifiers.exists()
        page = client.get(address + "?progression=live")
        assert (
            post_action(
                client,
                address,
                {"progression": "live", "plan": page.context["progression_token"]},
            ).status_code
            == 302
        )
        assert live.modifiers.exists()
        assert new.modifiers.exists()

    def test_only_the_elevated_leader_gets_the_outcast_exception(
        self,
        client,
        progression,
        make_profile,
        make_statline,
        monkeypatch,
        endpoint_result,
    ):
        from n26.core.access import actions_for

        outcast = a.create_gang_type("Outcast")
        profile = make_profile(
            "Hired gun", category=a.create_category("Dramatis Personae", "Named")
        )
        make_statline(profile, strength=3, toughness=3)
        attach_fighter_progression(staged_only=False)
        gang = found_gang("Elevated", outcast, owner=progression.owner, budget=1000)
        leader = hire(gang, profile, "Leader")
        guest = hire(gang, profile, "Guest")
        with operation(gang, actor=progression.owner) as op:
            op.assign(Subtype.objects.get(name="Leader"), miniature=leader)
        assert progression.action.pk in {row.action.pk for row in actions_for(leader)}
        assert not actions_for(guest)
        client.force_login(progression.owner)
        address = reverse("n26-edit-fighter", args=[leader.pk])
        xp = Counter.objects.get(name="XP")
        page = island_props(client.get(address), "fighter-edit")
        assert page["activity"]["missingCounters"] == [{"id": str(xp.pk), "name": "XP"}]
        started = client.post(
            address,
            {
                "act": "track-progression",
                "counter": str(xp.pk),
                "revision": page["editRevisions"]["details"],
            },
            HTTP_ACCEPT="application/json",
        )
        assert started.status_code == 200
        assert endpoint_result(started)["outcome"] == "completed"
        refreshed = client.get(address, HTTP_ACCEPT="application/json").json()["page"]
        assert not refreshed["activity"]["missingCounters"]
        counter = Assignment.objects.get(miniature_root=leader, counter=xp)
        assert counter.counter_value.value == 0
        assert (
            post_action(
                client, address, {"act": "track-progression", "counter": str(xp.pk)}
            ).status_code
            == 302
        )
        assert Assignment.objects.filter(miniature_root=leader, counter=xp).count() == 1
        guest_address = reverse("n26-edit-fighter", args=[guest.pk])
        assert not island_props(client.get(guest_address), "fighter-edit")["activity"][
            "missingCounters"
        ]
        post_action(
            client, guest_address, {"act": "track-progression", "counter": str(xp.pk)}
        )
        assert not Assignment.objects.filter(miniature_root=guest, counter=xp).exists()
        with operation(gang, actor=progression.owner) as op:
            op.tally(counter, 4)
        test = SimpleNamespace(
            **{**vars(progression), "gang": gang, "fighter": leader, "xp": counter}
        )
        allowance = ActionAllowance.objects.get(fighter=leader, threshold=4)
        record, url = _start(client, test, allowance)
        monkeypatch.setattr(Dice, "roll", classmethod(lambda cls, dice, rng=None: 10))
        page = client.get(url)
        response = post_action(
            client,
            url,
            {
                "request_key": page.context["form"]["request_key"].value(),
                "roll_mode": "roll",
            },
        )
        assert response.status_code == 302, _errors(response)
        page = client.get(url)
        pick = next(
            row["option"]
            for row in page.context["advancement_options"]
            if not row["option"].needs_skill
        )
        response = post_action(client, url, {"pickable_id": pick.id})
        page = client.get(response.url)
        response = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED

    def test_the_imported_initiate_name_receives_both_exceptions(
        self, default_pack, make_profile
    ):
        cults = a.create_gang_type("Corpse Grinder Cults")
        initiate = make_profile(
            "Initiate", gang_type=cults, qualifier="Corpse Grinder Cults"
        )
        prepare_fighter_progression()
        promotion = AdvancementPromotion.objects.get(threshold=13)
        assert promotion.optional_profiles.filter(pk=initiate.pk).exists()
        assert promotion.stash_weapons_for.filter(pk=initiate.pk).exists()

    @pytest.mark.parametrize("subtype", ["Champion", "Leader"])
    def test_starting_skills_remain_available_without_a_promotion_pick(
        self, progression, subtype
    ):
        from n26.library.models import Skill

        offer = a.modifier(
            "Offer Primary Skill to Leader/Champion",
            a.targets_model(a.has_subtypes(Subtype.objects.get(name=subtype))),
            a.ef_offers_choice(Skill),
            attach_to=progression.profile,
        )
        prepare_fighter_progression()
        with operation(progression.gang, actor=progression.owner) as op:
            op.assign(Subtype.objects.get(name=subtype), miniature=progression.fighter)
        assert any(
            choice.offer == offer.offers_choice
            for choice in _computed(progression.fighter).choices
        )

    @pytest.mark.parametrize("case", ["archived", "departed", "inactive", "invalid"])
    def test_tracking_refuses_unavailable_counters_without_writes(
        self, client, progression, counter_tracking, case
    ):
        counter_id = progression.xp.counter_id
        # Retain the caller's cached membership while changing its stored state.
        membership = progression.fighter.membership
        if case == "departed":
            Assignment.objects.filter(pk=membership.pk).update(archived=True)
        elif case == "inactive":
            counter_tracking.activated_at = None
            counter_tracking.activation_run = None
            counter_tracking.save()
        elif case == "archived":
            Assignment.objects.filter(pk=progression.xp.pk).update(archived=True)
            client.force_login(progression.owner)
            page = client.get(
                reverse("n26-edit-fighter", args=[progression.fighter.pk])
            )
            assert not island_props(page, "fighter-edit")["activity"]["missingCounters"]
        else:
            counter_id = "not-a-counter"
        before = Assignment.objects.count(), LedgerEvent.objects.count()
        with pytest.raises(Refusal):
            with operation(progression.gang, actor=progression.owner) as op:
                op.track_progression_counter(progression.fighter, counter_id)
        assert before == (Assignment.objects.count(), LedgerEvent.objects.count())

    @pytest.mark.parametrize("granted", [False, True])
    def test_more_rank_actions_do_not_grow_missing_counter_queries(
        self, client, progression, granted
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def add_rank_action(index):
            counter = a.create_counter(f"Progress {index}")
            table = a.create_rank_table(f"Progress ranks {index}", counter, [1])
            action = a.create_action(
                f"Progress action {index}",
                "post_cycle",
                rank_allowance_rule=a.rank_allowance_rule(counter),
            )
            for thing in (table, action):
                if granted:
                    a.modifier(
                        f"Give {thing}",
                        a.targets_model(),
                        a.ef_adds(thing),
                        attach_to=progression.profile,
                    )
                else:
                    with operation(progression.gang, actor=progression.owner) as op:
                        op.assign(thing, miniature=progression.fighter)

        client.force_login(progression.owner)
        url = reverse("n26-edit-fighter", args=[progression.fighter.pk])

        def query_count(expected):
            client.get(url)
            with CaptureQueriesContext(connection) as captured:
                page = client.get(url)
            assert page.status_code == 200
            assert (
                len(island_props(page, "fighter-edit")["activity"]["missingCounters"])
                == expected
            )
            return len(captured)

        add_rank_action(0)
        small = query_count(1)
        for index in range(1, 6):
            add_rank_action(index)
        assert query_count(6) == small

    def test_a_broken_shared_binding_is_reported_and_repaired(
        self, progression_content
    ):
        modifier = Modifier.objects.get(name="Fighter progression: Advancement")
        modifier.targets_miniature.reach = "every_model"
        modifier.targets_miniature.save()
        assert not next(
            row
            for row in progression_plan()
            if row.target == progression_content.profile
        ).attached
        attach_fighter_progression()
        assert next(
            row
            for row in progression_plan()
            if row.target == progression_content.profile
        ).attached

    def test_profile_count_does_not_grow_foundation_queries(
        self, client, progression_content, make_profile
    ):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        progression_content.owner.is_staff = True
        progression_content.owner.save()
        client.force_login(progression_content.owner)
        address = reverse("authoring-foundations") + "?progression=live"

        def queries():
            client.get(address)
            with CaptureQueriesContext(connection) as captured:
                assert client.get(address).status_code == 200
            return len(captured)

        small = queries()
        for index in range(12):
            make_profile(f"Extra prospect {index}", staged=True)
        attach_fighter_progression()
        assert queries() <= small


class TestHiddenProgressionMigration:
    """Existing Foundation content keeps its gates and grants after conversion."""

    def test_conversion_uses_the_configured_default_pack(self, default_pack):
        from importlib import import_module

        from django.apps import apps
        from django.db import connection
        from django.test import override_settings

        from n26.library.models.pack import ContentPack

        with override_settings(DEFAULT_CONTENT_PACK_SLUG="alternate"):
            pack = ContentPack.objects.create(name="Alternate", slug="alternate")
            rule = a.create_rule("Promotion", pack=pack, staged=True)
            migration = import_module(
                "n26.library.migrations.0118_hidden_promotion_gate"
            )
            schema_editor = SimpleNamespace(connection=connection)

            migration.move_internal_rules(apps, schema_editor)
            assert Hidden.objects.get(pack=pack, name="Promotion").staged
            rule.refresh_from_db()
            assert rule.archived

            migration.restore_internal_rules(apps, schema_editor)
            assert not Hidden.objects.filter(pack=pack, name="Promotion").exists()
            rule.refresh_from_db()
            assert not rule.archived

    def test_rule_carriers_become_hidden_without_losing_their_links(self, default_pack):
        from importlib import import_module

        from django.apps import apps
        from django.db import connection

        marker = prepare_fighter_progression()
        rule = a.create_rule("Promotion", staged=True)
        AdvancementPromotion.objects.filter(requires_hidden=marker).update(
            requires_hidden=None, requires_rule=rule
        )
        marker.delete()
        preview = a.create_rule("Fighter progression", staged=True)
        modifier = a.modifier(
            "Fighter progression preview: Promotion",
            a.targets_every_model(),
            a.ef_adds(rule),
            attach_to=preview,
        )

        migration = import_module("n26.library.migrations.0118_hidden_promotion_gate")
        migration.move_internal_rules(apps, SimpleNamespace(connection=connection))

        hidden_marker = Hidden.objects.get(name="Promotion")
        hidden_preview = Hidden.objects.get(name="Fighter progression")
        assert hidden_preview.modifiers.filter(pk=modifier.pk).exists()
        modifier.refresh_from_db()
        assert modifier.adds_assignable.hidden == hidden_marker
        assert modifier.adds_assignable.rule_id is None
        assert (
            list(
                AdvancementPromotion.objects.values_list(
                    "requires_hidden_id", "requires_rule_id"
                )
            )
            == [(hidden_marker.pk, None)] * 2
        )
        assert (
            Rule.objects.filter(
                name__in=["Fighter progression", "Promotion"], archived=True
            ).count()
            == 2
        )

        migration.restore_internal_rules(apps, SimpleNamespace(connection=connection))
        modifier.refresh_from_db()
        assert modifier.adds_assignable.rule == rule
        assert modifier.adds_assignable.hidden_id is None
        assert not Hidden.objects.filter(
            name__in=["Fighter progression", "Promotion"]
        ).exists()
        assert (
            list(
                AdvancementPromotion.objects.values_list(
                    "requires_rule_id", "requires_hidden_id"
                )
            )
            == [(rule.pk, None)] * 2
        )
        assert not Rule.objects.filter(
            name__in=["Fighter progression", "Promotion"], archived=True
        ).exists()


class TestPromotionAuthoring:
    def test_an_author_can_add_and_edit_a_promotion(self, client, progression_content):
        progression_content.owner.is_staff = True
        progression_content.owner.save()
        client.force_login(progression_content.owner)
        original = AdvancementPromotion.objects.get(threshold=13)
        address = reverse(
            "authoring-detail", args=["resolve-advancement", original.advancement_id]
        )
        page = client.get(address)
        assert page.status_code == 200
        payload = {
            "from_subtype": str(original.from_subtype_id),
            "threshold": "61",
            "slot": str(original.slot_id),
            "replaces_advancement": "on",
            "optional_profiles": [str(progression_content.profile.pk)],
            "requires_hidden": str(original.requires_hidden_id),
            "stash_weapons_for": [str(progression_content.profile.pk)],
            "keep_weapon_trait": str(original.keep_weapon_trait_id),
        }
        added = post_action(client, address, payload)
        assert added.status_code == 302, added.context["part_sections"][0][
            "form"
        ].errors
        promotion = AdvancementPromotion.objects.get(threshold=61)
        assert list(promotion.optional_profiles.all()) == [progression_content.profile]
        payload["threshold"] = "85"
        payload["optional_profiles"] = []
        edited = post_action(
            client,
            address,
            {
                "act": "edit-part",
                "part": str(promotion.pk),
                **{
                    f"part-{promotion.pk}-{key}": value
                    for key, value in payload.items()
                },
            },
        )
        assert edited.status_code == 302, edited.content.decode()[:800]
        promotion.refresh_from_db()
        assert promotion.threshold == 85
        assert not promotion.optional_profiles.exists()
        assert promotion.stash_weapons_for.filter(
            pk=progression_content.profile.pk
        ).exists()

        payload["keep_weapon_trait"] = ""
        refused = post_action(
            client,
            address,
            {
                "act": "edit-part",
                "part": str(promotion.pk),
                **{
                    f"part-{promotion.pk}-{key}": value
                    for key, value in payload.items()
                },
            },
        )
        assert refused.status_code == 200
        assert "Choose the trait" in refused.content.decode()
        promotion.refresh_from_db()
        assert promotion.keep_weapon_trait_id == original.keep_weapon_trait_id


@pytest.mark.usefixtures("_prepared_promotion_catalogue")
class TestPromotions:
    """A promotion is part of its earned advancement, not an additional use."""

    @pytest.fixture
    @library_setup
    def progression_content(self, default_pack, make_profile, make_statline):
        return _prepare_progression_content(
            make_profile, make_statline, 12, prepared_catalogue=True
        )

    @pytest.fixture
    @library_setup
    def progression(
        self,
        default_pack,
        make_profile,
        make_statline,
        gang_type,
        counter_tracking,
        request,
    ):
        content = _prepare_progression_content(
            make_profile,
            make_statline,
            getattr(request, "param", 12),
            prepared_catalogue=True,
        )
        return _found_progression(content, gang_type)

    @pytest.fixture
    def person_type(self, person_statline_type):
        """Each case uses its own Person shape on the prepared Fighter type."""
        kind = ProfileType.objects.get(
            name="Fighter", pack_id=person_statline_type.pack_id
        )
        kind.statline_type = person_statline_type
        kind.save(update_fields=["statline_type", "modified"])
        return kind

    @pytest.fixture
    def make_stat(self, default_pack):
        """The Person shape uses the catalogue's existing characteristic rows."""

        def make(short_name, full_name, **kwargs):
            if "pack" not in kwargs and "pack_id" not in kwargs:
                kwargs["pack_id"] = default_pack.pk
            return Stat.objects.get(
                short_name=short_name, full_name=full_name, **kwargs
            )

        return make

    @pytest.mark.parametrize("field", ["staged", "archived"])
    def test_withdrawn_results_preserve_the_earned_use_until_a_result_is_restored(
        self, client, progression, field
    ):
        promotion = AdvancementPromotion.objects.get(threshold=13)
        members = list(promotion.slot.picklist.members.all())
        for member in members:
            a.revise(member, **{field: True})
        record, url = _start(client, progression, _earned(progression, 13))
        for response in (
            client.get(url),
            post_action(client, url, {"pickable_id": str(members[0].pickable_id)}),
        ):
            assert response.status_code == 200
            assert "must make a result available" in response.content.decode()
            assert response.context["cancel_href"]
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert not hasattr(record, "advancement_selection")
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()

        a.revise(members[0], **{field: False})
        assert len(client.get(url).context["advancement_options"]) == 1
        response = post_action(
            client, url, {"pickable_id": str(members[0].pickable_id)}
        )
        assert response.status_code == 302, _errors(response)
        review = client.get(response.url)
        response = post_action(
            client, response.url, {"review": review.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        assert ActionAllowance.objects.filter(fighter=progression.fighter).count() == 1

    @pytest.mark.parametrize("field", ["staged", "archived"])
    def test_unavailable_promotions_are_not_discovered(
        self, client, progression, field
    ):
        promotion = AdvancementPromotion.objects.get(threshold=13)
        setattr(promotion, field, True)
        promotion.save()
        record, url = _start(client, progression, _earned(progression, 13))
        assert client.get(url).context["stage"] == "roll"

    @pytest.mark.parametrize("field", ["staged", "archived"])
    def test_recorded_promotions_survive_content_withdrawal(
        self, client, progression, field
    ):
        from n26.core.promotions import promotion_for

        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        assert (
            post_action(client, url, {"pickable_id": str(pick.pk)}).status_code == 302
        )
        promotion = AdvancementPromotion.objects.get(threshold=13)
        setattr(promotion, field, True)
        promotion.save()
        record.refresh_from_db()
        assert promotion_for(record, progression.outcome.operation) == promotion
        assert client.get(url).context["stage"] == "advancement"

    def test_a_stored_subtype_qualifies_only_when_the_model_receives_the_gate(
        self, progression
    ):
        from n26.core.promotions import promotion_for

        progression.profile.modifiers.remove(
            progression.profile.modifiers.get(name="Prospect rank")
        )
        with operation(progression.gang, actor=progression.owner) as op:
            op.assign(
                Subtype.objects.get(name="Prospect"), miniature=progression.fighter
            )

        gate = AdvancementPromotion.objects.get(threshold=13).requires_hidden
        progression.profile.modifiers.remove(
            progression.profile.modifiers.get(name="Fighter progression: Promotion")
        )
        with operation(progression.gang, actor=progression.owner) as op:
            op.assign(gate, gang=progression.gang)
        allowance = _earned(progression, 13)
        with operation(progression.gang, actor=progression.owner) as op:
            record = op.start_action(
                progression.fighter, progression.action, uuid4(), allowance=allowance
            )
        assert promotion_for(record, progression.outcome.operation) is None
        a.modifier(
            "Grant model promotion gate",
            a.targets_every_model(),
            a.ef_adds(gate),
            attach_to=gate,
        )
        assert promotion_for(record, progression.outcome.operation) is not None

    def test_an_authored_special_rule_can_still_gate_a_promotion(self, progression):
        from n26.core.promotions import promotion_for

        promotion = AdvancementPromotion.objects.get(threshold=13)
        printed_rule = a.create_rule("House promotion")
        promotion.requires_hidden = None
        promotion.requires_rule = printed_rule
        promotion.full_clean()
        promotion.save(update_fields=["requires_hidden", "requires_rule"])
        allowance = _earned(progression, 13)
        with operation(progression.gang, actor=progression.owner) as op:
            record = op.start_action(
                progression.fighter, progression.action, uuid4(), allowance=allowance
            )
        assert promotion_for(record, progression.outcome.operation) is None
        a.modifier(
            "Give House promotion",
            a.targets_model(),
            a.ef_adds(printed_rule),
            attach_to=progression.profile,
        )
        assert promotion_for(record, progression.outcome.operation) == promotion

    @pytest.mark.parametrize("decline", [False, True])
    def test_leaving_a_prepared_promotion_removes_its_unpicked_slot(
        self, client, progression, decline
    ):
        promotion = AdvancementPromotion.objects.get(threshold=13)
        promotion.optional_profiles.add(progression.profile)
        allowance = _earned(progression, 13)
        record, url = _start(client, progression, allowance)
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        assert (
            post_action(client, url, {"pickable_id": str(pick.pk)}).status_code == 302
        )
        record.refresh_from_db()
        anchor = record.advancement_selection.slot_assignment
        with operation(progression.gang, actor=progression.owner) as op:
            if decline:
                op.record_action_roll(
                    record,
                    progression.outcome.operation,
                    uuid4(),
                    decline_promotion=True,
                    rolled=12,
                )
            else:
                op.cancel_action(record)
        anchor.refresh_from_db()
        assert anchor.archived
        assert not Assignment.objects.filter(
            miniature_root=progression.fighter, slot=promotion.slot, archived=False
        ).exists()

    def test_a_prospect_chooses_a_specialisation_instead_of_rolling(
        self, client, progression
    ):
        allowance = _earned(progression, 13)
        client.force_login(progression.owner)
        start_url = reverse(
            "n26-action-start", args=[progression.fighter.pk, progression.action.pk]
        )
        choose_url = f"{start_url}?allowance={allowance.pk}"
        page = client.get(choose_url)
        assert page.status_code == 200
        assert page.context["stage"] == "advancement"
        assert not ActionRecord.objects.filter(allowance=allowance).exists()
        steps = page.context["steps"]
        assert steps[0].label == "Roll"
        assert steps[0].skipped
        assert steps[0].skip_reason == "This promotion replaces the 2D6 roll."
        assert steps[1].label == "Promotion"
        assert steps[1].current
        assert "Choose a promotion" in page.content.decode()
        assert len(page.context["advancement_options"]) == 8
        payload = {
            key: value
            for key, value in page.context["action_props"]["values"].items()
            if key != "pickable_id"
        }
        unselected = client.post(choose_url, payload)
        assert unselected.status_code == 200
        assert unselected.context["stage"] == "advancement"
        assert "pickable_id" in unselected.context["form"].errors
        unselected = client.post(page.context["action_props"]["commandHref"], payload)
        assert unselected.status_code == 422
        assert "pickable_id" in unselected.json()["errors"]
        assert not ActionRecord.objects.filter(allowance=allowance).exists()
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        response = client.post(
            choose_url,
            {**payload, "pickable_id": str(pick.pk)},
        )
        assert response.status_code == 302, _errors(response)
        review = client.get(response.url)
        assert review.status_code == 200
        record = ActionRecord.objects.get(allowance=allowance)
        response = post_action(
            client, response.url, {"review": review.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.state == ActionRecord.State.COMPLETED
        computed = _computed(progression.fighter)
        assert {str(row.thing) for row in computed.subtypes} >= {"Ganger", "Specialist"}
        assert "Prospect" not in {str(row.thing) for row in computed.subtypes}
        assert "Clamber" in {str(row.thing) for row in computed.skills}
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()
        assert record.advancement_selection.pick_assignment.rating == 15
        assert ActionAllowance.objects.filter(fighter=progression.fighter).count() == 1

        correction_url = reverse(
            "n26-action-flow", args=[progression.fighter.pk, record.pk, "correct"]
        )
        replacement = Pickable.objects.get(name="Ganger specialist: Medic")
        changed = post_action(
            client, correction_url, {"pickable_id": str(replacement.pk)}
        )
        assert changed.status_code == 302, _errors(changed)
        review = client.get(changed.url)
        changed = post_action(
            client, changed.url, {"review": review.context["form"]["review"].value()}
        )
        assert changed.status_code == 302, _errors(changed)
        skills = {str(row.thing) for row in _computed(progression.fighter).skills}
        assert "Medicate" in skills
        assert "Clamber" not in skills

    def test_undo_restores_the_prospect_and_refuses_a_later_dependent_advancement(
        self, client, progression
    ):
        from n26.core.advancements import advancement_undo_snapshot

        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(response.url)
        assert (
            post_action(
                client, response.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        record.refresh_from_db()
        expected = advancement_undo_snapshot(record)
        with operation(progression.gang, actor=progression.owner) as op:
            op.undo_action(record, expected=expected)
        assert {str(row.thing) for row in _computed(progression.fighter).subtypes} == {
            "Prospect"
        }
        assert "Clamber" not in {
            str(row.thing) for row in _computed(progression.fighter).skills
        }
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(response.url)
        assert (
            post_action(
                client, response.url, {"review": page.context["form"]["review"].value()}
            ).status_code
            == 302
        )
        record.refresh_from_db()
        with operation(progression.gang, actor=progression.owner) as op:
            op.tally(progression.xp, 6)
        later = ActionAllowance.objects.get(fighter=progression.fighter, threshold=19)
        with operation(progression.gang, actor=progression.owner) as op:
            op.start_action(
                progression.fighter, progression.action, uuid4(), allowance=later
            )
        with pytest.raises(Refusal, match="later advancement depends"):
            advancement_undo_snapshot(record)
        progression.gang.refresh_from_db()
        assert_reconciled(progression.gang)

    @pytest.mark.parametrize("reapply", [True, False], ids=["reapply", "correct"])
    def test_promotion_undo_checks_when_an_older_advancement_was_applied(
        self, client, progression, reapply
    ):
        def confirm(url):
            page = client.get(url)
            response = post_action(
                client, url, {"review": page.context["form"]["review"].value()}
            )
            assert response.status_code == 302, _errors(response)

        agility = Category.objects.get(name="Agility", section__name="Skills")
        primary = CollectionSection.objects.get(
            collection__name="Skills & Powers", name="Primary"
        )
        a.modifier(
            "Specialists learn Agility",
            a.targets_model(),
            a.ef_places(agility, primary),
            attach_to=Subtype.objects.get(name="Specialist"),
        )
        a.set_statline(progression.profile, toughness=3)
        promotion_allowance = _earned(progression, 13)
        earlier_allowance = ActionAllowance.objects.create(
            action=progression.action,
            fighter=progression.fighter,
            source=progression.fighter.membership,
            source_kind=ActionAllowance.Source.RANK,
            threshold=4,
            rank_table=promotion_allowance.rank_table,
        )
        earlier, earlier_url = _start(client, progression, earlier_allowance)
        with operation(progression.gang, actor=progression.owner) as op:
            op.record_action_roll(
                earlier, progression.outcome.operation, uuid4(), rolled=5
            )
        page = client.get(earlier_url)
        choices = [row["option"] for row in page.context["advancement_options"]]
        characteristic = next(
            option for option in choices if option.name.startswith("Toughness")
        )
        response = post_action(client, earlier_url, {"pickable_id": characteristic.id})
        assert response.status_code == 302, _errors(response)
        confirm(response.url)
        promoted, promotion_url = _start(client, progression, promotion_allowance)
        scout = Pickable.objects.get(name="Ganger specialist: Scout")
        response = post_action(client, promotion_url, {"pickable_id": str(scout.pk)})
        assert response.status_code == 302, _errors(response)
        confirm(response.url)
        promoted.refresh_from_db()
        undo_promotion = reverse(
            "n26-action-flow", args=[progression.fighter.pk, promoted.pk, "undo"]
        )
        token = client.get(undo_promotion).context["form"]["review"].value()
        if reapply:
            undo_earlier = reverse(
                "n26-action-flow", args=[progression.fighter.pk, earlier.pk, "undo"]
            )
            confirm(undo_earlier)
        else:
            earlier_url = reverse(
                "n26-action-flow", args=[progression.fighter.pk, earlier.pk, "correct"]
            )
        page = client.get(earlier_url)
        selected = next(
            row["option"]
            for row in page.context["advancement_options"]
            if row["option"].name.startswith("Select Primary skill")
        )
        response = post_action(client, earlier_url, {"pickable_id": selected.id})
        assert response.status_code == 302, _errors(response)
        skill = Skill.objects.filter(category=agility).exclude(name="Clamber").first()
        assert skill is not None
        response = post_action(client, response.url, {"skill_id": str(skill.pk)})
        assert response.status_code == 302, _errors(response)
        confirm(response.url)
        earlier.refresh_from_db()
        assert earlier.terms.get("skill_id") == str(skill.pk), earlier.terms
        assert earlier.skill_selection.skill_assignment.skill_id == skill.pk
        assert not earlier.skill_selection.skill_assignment.archived
        assert earlier.created < promoted.created
        assert earlier.ledger_events.filter(
            kind__in=[
                LedgerEvent.Kind.ACTION_USE_COMPLETED,
                LedgerEvent.Kind.ACTION_USE_CORRECTED,
            ],
            created__gt=promoted.completed_event.created,
        ).exists()
        blocked = post_action(client, undo_promotion, {"review": token})
        assert "later advancement depends on this promotion" in blocked.content.decode()
        promoted.refresh_from_db()
        assert promoted.state == ActionRecord.State.COMPLETED
        assert not promoted.advancement_selection.pick_assignment.archived
        earlier.skill_selection.skill_assignment.refresh_from_db()
        assert not earlier.skill_selection.skill_assignment.archived
        progression.gang.refresh_from_db()
        assert_reconciled(progression.gang)

    def test_promotion_resolves_the_imported_specialist_choice_once(
        self, client, progression
    ):
        from n26.library.models import SlotType

        kind = SlotType.objects.get(name="Specialisation")
        table = a.create_picklist("Specialisations", kind)
        slot = a.create_slot("Specialisation", kind, table)
        specialist = Subtype.objects.get(name="Specialist")
        a.modifier(
            "Specialist asks its specialisation",
            a.targets_model(),
            a.ef_adds(slot),
            attach_to=specialist,
        )
        independent = a.create_slot("Independent specialisation", kind, table)
        a.modifier(
            "Another choice",
            a.targets_model(),
            a.ef_adds(independent),
            attach_to=specialist,
        )
        canonical = Pickable.objects.get(name="Scout", slot_type=kind)
        marker = a.create_rule("Scout promotion marker")
        a.modifier(
            "Scout identity",
            a.targets_model(a.has_pickable(canonical)),
            a.ef_adds(marker),
            attach_to=progression.profile,
        )
        prepare_fighter_progression()
        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(response.url)
        response = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        computed = _computed(progression.fighter)
        assert "Clamber" in {str(row.thing) for row in computed.skills}
        assert not any(choice.slot == slot for choice in computed.choices)
        assert any(choice.slot == independent for choice in computed.choices)
        assert marker in {row.thing for row in computed.rules}

    @pytest.mark.parametrize("withdrawn_field", [None, "staged", "archived"])
    def test_an_initiate_can_keep_its_subtype_and_roll(
        self, client, monkeypatch, progression, withdrawn_field
    ):
        promotion = AdvancementPromotion.objects.get(threshold=13)
        promotion.optional_profiles.add(progression.profile)
        if withdrawn_field:
            for member in promotion.slot.picklist.members.all():
                a.revise(member, **{withdrawn_field: True})
        record, url = _start(client, progression, _earned(progression, 13))
        monkeypatch.setattr(Dice, "roll", classmethod(lambda cls, dice, rng=None: 12))
        page = client.get(url)
        assert page.context["decline_promotion"]
        response = post_action(
            client,
            url,
            {
                "decline_promotion": "1",
                "request_key": page.context["promotion_request_key"],
            },
        )
        assert response.status_code == 302
        page = client.get(url)
        assert page.context["roll_value"] == 12
        pick = next(
            item["option"]
            for item in page.context["advancement_options"]
            if not item["option"].needs_skill
        )
        response = post_action(client, url, {"pickable_id": pick.id})
        review = client.get(response.url)
        response = post_action(
            client, response.url, {"review": review.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        assert {str(row.thing) for row in _computed(progression.fighter).subtypes} == {
            "Prospect"
        }

    @pytest.mark.parametrize("progression", [36], indirect=True)
    def test_a_ganger_gets_the_advancement_and_champion_promotion(
        self, client, monkeypatch, progression
    ):
        from n26.library.models import Skill

        offer = a.modifier(
            "Offer Primary Skill to Leader/Champion",
            a.targets_model(a.has_subtypes(Subtype.objects.get(name="Champion"))),
            a.ef_offers_choice(Skill),
            attach_to=progression.profile,
        )
        prepare_fighter_progression()
        promotion = AdvancementPromotion.objects.get(threshold=37)
        for retired_result in (
            "member_archived",
            "member_staged",
            "pickable_archived",
            "pickable_staged",
        ):
            extra = a.create_pickable(
                f"Other promotion result: {retired_result}", promotion.slot.slot_type
            )
            member = a.add_picklist_member(promotion.slot.picklist, extra)
            target, field = retired_result.split("_")
            row = member if target == "member" else extra
            setattr(row, field, True)
            row.save()
        bonus_pick = promotion.slot.picklist.available_members().get().pickable
        a.revise(bonus_pick, rating_contribution=10)
        a.revise(promotion.slot, pick_rating_override=5)
        promotion.full_clean()
        existing_skill = Skill.objects.get(name="Clamber")
        with operation(progression.gang, actor=progression.owner) as op:
            held_skill = op.assign(existing_skill, miniature=progression.fighter)
        effect = progression.profile.modifiers.get(name="Prospect rank").adds_assignable
        effect.subtype = Subtype.objects.get(name="Ganger")
        effect.save()
        record, url = _start(client, progression, _earned(progression, 37))
        monkeypatch.setattr(Dice, "roll", classmethod(lambda cls, dice, rng=None: 12))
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
        assert response.status_code == 302, _errors(response)
        page = client.get(response.url)
        pick = next(
            item["option"]
            for item in page.context["advancement_options"]
            if not item["option"].needs_skill
        )
        main_rating = Pickable.objects.get(pk=pick.id).rating_contribution
        assert pick.rating == main_rating + 5
        response = post_action(client, url, {"pickable_id": pick.id})
        review = client.get(response.url)
        assert (
            review.context["action_props"]["facts"]["reviewChoice"]["meta"]
            == f"Rating +{main_rating + 5}¢"
        )
        response = post_action(
            client, response.url, {"review": review.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        assert {str(row.thing) for row in _computed(progression.fighter).subtypes} == {
            "Champion"
        }
        record.refresh_from_db()
        selection = record.advancement_selection
        assert selection.pick_assignment.rating == main_rating
        assert selection.promotion_assignment.rating == 5
        receipt = read_rating_receipt(progression.fighter)
        assert [(line.label, line.rating) for line in receipt.contributions] == [
            ("Advancements", selection.pick_assignment.rating + 5)
        ]
        progression.fighter.refresh_from_db()
        assert receipt.total == progression.fighter.rating
        assert build_model_card(progression.fighter).rating_receipt == receipt
        progression.gang.refresh_from_db()
        assert_reconciled(progression.gang)
        assert "Inspiring" in {
            str(row.thing) for row in _computed(progression.fighter).skills
        }
        assert not any(
            choice.offer == offer.offers_choice
            for choice in _computed(progression.fighter).choices
        )
        held_skill.refresh_from_db()
        assert not held_skill.archived
        assert any(
            node.assignable == existing_skill and not node.suppressed
            for node in build_card(progression.fighter).all_nodes()
        )

        a.revise(promotion.slot, pick_rating_override=7)
        url = reverse(
            "n26-action-flow", args=[progression.fighter.pk, record.pk, "correct"]
        )
        response = post_action(client, url, {"pickable_id": pick.id})
        assert response.status_code == 302, _errors(response)
        page = client.get(response.url)
        assert (
            page.context["action_props"]["facts"]["reviewChoice"]["meta"]
            == f"Rating +{main_rating + 5}¢"
        )
        response = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.advancement_selection.promotion_assignment.rating == 5
        assert {str(row.thing) for row in _computed(progression.fighter).subtypes} == {
            "Champion"
        }

        from n26.core.advancements import advancement_undo_snapshot

        record.refresh_from_db()
        with operation(progression.gang, actor=progression.owner) as op:
            op.undo_action(record, expected=advancement_undo_snapshot(record))
        assert {str(row.thing) for row in _computed(progression.fighter).subtypes} == {
            "Ganger"
        }
        assert not Assignment.objects.filter(
            pk=record.advancement_selection.promotion_assignment_id, archived=False
        ).exists()
        choose_url = reverse(
            "n26-action-flow", args=[progression.fighter.pk, record.pk, "choose"]
        )
        response = post_action(client, choose_url, {"pickable_id": pick.id})
        assert response.status_code == 302, _errors(response)
        page = client.get(response.url)
        assert (
            page.context["action_props"]["facts"]["reviewChoice"]["meta"]
            == f"Rating +{main_rating + 5}¢"
        )
        response = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        record.refresh_from_db()
        assert record.advancement_selection.promotion_assignment.rating == 5
        progression.gang.refresh_from_db()
        assert_reconciled(progression.gang)

    def test_promoting_an_initiate_stashes_the_gun_but_keeps_the_melee_weapon(
        self, client, progression
    ):
        promotion = AdvancementPromotion.objects.get(threshold=13)
        promotion.stash_weapons_for.add(progression.profile)
        melee = Trait.objects.get(name="Melee")
        gun = give_weapon(
            progression.fighter, a.create_weapon("Autopistol", profiles=[("", 0)])
        )
        blade = give_weapon(
            progression.fighter, a.create_weapon("Cleaver", profiles=[("", 0, [melee])])
        )
        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(response.url)
        assert "Move to stash: Autopistol" in page.content.decode()
        response = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert response.status_code == 302, _errors(response)
        gun.refresh_from_db()
        blade.refresh_from_db()
        assert gun.stash_root == progression.gang.stash
        assert blade.miniature_root == progression.fighter
        assert (
            LedgerEvent.objects.filter(
                assignment=gun, action_record=record, kind=LedgerEvent.Kind.MOVED
            ).count()
            == 1
        )

    @pytest.mark.parametrize("promotion_enabled", [True, False])
    def test_rank_order_is_required_only_for_a_promotion(
        self, progression, promotion_enabled
    ):
        if not promotion_enabled:
            progression.profile.modifiers.remove(
                progression.profile.modifiers.get(name="Fighter progression: Promotion")
            )
        with operation(progression.gang, actor=progression.owner) as op:
            op.tally(progression.xp, 7)
        later = ActionAllowance.objects.get(fighter=progression.fighter, threshold=19)
        if not promotion_enabled:
            with operation(progression.gang, actor=progression.owner) as op:
                record = op.start_action(
                    progression.fighter, progression.action, uuid4(), allowance=later
                )
            assert record.state == ActionRecord.State.STARTED
            return
        with pytest.raises(Refusal, match="earlier"):
            with operation(progression.gang, actor=progression.owner) as op:
                op.start_action(
                    progression.fighter, progression.action, uuid4(), allowance=later
                )

    def test_prepared_promotions_do_not_change_an_existing_manual_binding(
        self, progression
    ):
        from n26.core.promotions import promotion_for

        progression.profile.modifiers.filter(
            name="Fighter progression: Promotion"
        ).delete()
        allowance = _earned(progression, 13)
        with operation(progression.gang, actor=progression.owner) as op:
            record = op.start_action(
                progression.fighter, progression.action, uuid4(), allowance=allowance
            )
        assert promotion_for(record, progression.outcome.operation) is None

    def test_a_mandatory_promotion_cannot_be_declined_by_posting_a_hidden_field(
        self, client, progression
    ):
        record, url = _start(client, progression, _earned(progression, 13))
        response = post_action(
            client, url, {"decline_promotion": "1", "request_key": str(uuid4())}
        )
        assert response.status_code == 200
        assert "Choose a promotion instead" in response.content.decode()
        assert not LedgerEvent.objects.filter(
            action_record=record, kind=LedgerEvent.Kind.ROLLED
        ).exists()

    def test_a_prepared_promotion_cannot_be_moved_to_another_outcome(
        self, client, progression
    ):
        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        assert (
            post_action(client, url, {"pickable_id": str(pick.pk)}).status_code == 302
        )
        other = a.create_outcome(
            "Another advancement",
            a.resolve_advancement(progression.outcome.operation.slot),
        )
        a.add_action_outcome(progression.action, other)
        with pytest.raises(Refusal, match="cannot change the outcome"):
            with operation(progression.gang, actor=progression.owner) as op:
                op.save_action_choices(record, outcome=other, terms={})

    def test_changed_promotion_content_requires_a_new_review(self, client, progression):
        record, url = _start(client, progression, _earned(progression, 13))
        pick = Pickable.objects.get(name="Ganger specialist: Scout")
        selected = post_action(client, url, {"pickable_id": str(pick.pk)})
        page = client.get(selected.url)
        token = page.context["form"]["review"].value()
        pick.rating_contribution = 20
        pick.save()
        response = post_action(client, selected.url, {"review": token})
        assert response.status_code == 200
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert record.advancement_selection.pick_assignment_id is None

    @pytest.mark.parametrize("mode", ["select", "random"])
    def test_an_authored_promotion_can_offer_a_skill(
        self, client, monkeypatch, progression, mode
    ):
        from n26.library.models import Skill

        promotion = AdvancementPromotion.objects.get(threshold=13)
        category = a.create_category("Test skills", "Promotion skills")
        skill = a.create_skill("Test skill", category=category, position=1)
        pick = a.create_pickable(
            "Custom promotion",
            promotion.slot.slot_type,
            effects=[
                (a.targets_model(), a.ef_offers_choice(Skill, mode=mode)),
            ],
        )
        a.add_picklist_member(promotion.slot.picklist, pick)
        record, url = _start(client, progression, _earned(progression, 13))
        response = post_action(client, url, {"pickable_id": str(pick.pk)})
        assert response.status_code == 302, _errors(response)
        assert response.url.endswith("/skill/")
        page = client.get(response.url)
        if mode == "random":
            monkeypatch.setattr(
                Dice, "roll", classmethod(lambda cls, dice, rng=None: 1)
            )
            rolled = post_action(
                client,
                response.url,
                {
                    "request_key": page.context["form"]["request_key"].value(),
                    "skill_set_id": str(category.pk),
                },
            )
            assert rolled.status_code == 302, _errors(rolled)
            with pytest.raises(Refusal, match="must be resumed"):
                with operation(progression.gang, actor=progression.owner) as op:
                    op.cancel_action(record)
            response = post_action(client, response.url, {"review_skill": "1"})
        else:
            response = post_action(client, response.url, {"skill_id": str(skill.pk)})
        assert response.status_code == 302, _errors(response)
        page = client.get(response.url)
        completed = post_action(
            client, response.url, {"review": page.context["form"]["review"].value()}
        )
        assert completed.status_code == 302, _errors(completed)
        assert Assignment.objects.filter(
            miniature_root=progression.fighter, skill=skill, archived=False
        ).exists()
