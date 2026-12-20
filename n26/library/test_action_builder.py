"""The guided action form compiles into the same authored content as the verbs."""

import json

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.library.action_builder import (
    create_from_draft,
    grant_to_profiles,
    set_use_limit,
)
from n26.library.models import (
    Action,
    Counter,
    DefaultAssignmentSet,
    Outcome,
    Picklist,
    ProfileType,
    RollResult,
    Slot,
    SlotType,
    Subtype,
)

pytestmark = pytest.mark.django_db


def draft(**changes):
    value = {
        "name": "Suit Evolution",
        "timing": "post_cycle",
        "acquisitionPrice": "0",
        "useMode": "paid",
        "prices": [{"resource": "credits", "payer": "gang", "amount": "100"}],
        "outcomes": [],
    }
    value.update(changes)
    return json.dumps(value)


class TestCreatingAnAction:
    """The form's combined fields make one atomic authored action."""

    def test_weapon_profile_outcome_reuses_and_creates_modifiers(
        self, default_pack, person_type
    ):
        from n26.library import authoring
        from n26.library.models import Modifier

        section = authoring.create_section("Ranged weapons")
        trait = authoring.create_trait("Unstable")
        extra = authoring.create_trait("Scarce")
        existing = authoring.modifier(
            "Add Unstable",
            authoring.targets_attached_weapon(),
            authoring.ef_adds(trait),
        )
        spec = {
            "name": "Alter ammunition",
            "operation": "modify_weapon_profile",
            "weaponSection": str(section.pk),
            "bearerType": str(person_type.pk),
            "excludedTrait": str(trait.pk),
            "duration": "permanent",
            "weaponModifiers": [
                {"existing": str(existing.pk)},
                {"kind": "trait", "target": str(extra.pk)},
            ],
        }
        action = create_from_draft(
            draft(name="Alter weapon", useMode="free", outcomes=[spec])
        )
        config = action.outcomes.get().outcome.modify_weapon_profile
        assert config.duration == "permanent"
        assert set(
            config.modifiers.values_list("adds_assignable__trait", flat=True)
        ) == {trait.pk, extra.pk}
        assert config.modifiers.filter(pk=existing.pk).exists()
        wrong = authoring.modifier(
            "Personal rule",
            authoring.targets_model(),
            authoring.ef_adds(authoring.create_subtype("Steady")),
        )
        spec["weaponModifiers"] = [
            {**spec["weaponModifiers"][1], "name": "Another trait bonus"},
            {"existing": str(wrong.pk)},
        ]
        count = Modifier.objects.count()
        with pytest.raises(ValidationError, match="weapon modifier"):
            create_from_draft(draft(name="Another", useMode="free", outcomes=[spec]))
        assert Modifier.objects.count() == count

    def test_edit_weapon_profile_outcome_modifiers_and_duration(
        self, default_pack, person_type, client
    ):
        from n26.library import authoring

        client.force_login(User.objects.create_user("profile-author", is_staff=True))
        section = authoring.create_section("Guns")

        def trait_mod(name, scope):
            return authoring.modifier(
                name, scope, authoring.ef_adds(authoring.create_trait(name))
            )

        old = trait_mod("Unstable", authoring.targets_attached_weapon())
        new = trait_mod("Scarce", authoring.targets_attached_weapon())
        invalid = trait_mod("Hardened", authoring.targets_model())
        config = authoring.modify_weapon_profile(section, person_type, [old])
        url = f"/n26/authoring/modify-weapon-profile/{config.pk}/"
        payload = {
            "act": "edit",
            "edit-section": str(section.pk),
            "edit-bearer_type": str(person_type.pk),
            "edit-duration": "permanent",
            "edit-modifiers": [str(old.pk)],
        }
        assert client.post(url, payload).status_code == 302
        config.refresh_from_db()
        assert config.duration == "permanent"
        assert (
            client.post(url, {**payload, "edit-modifiers": [str(new.pk)]}).status_code
            == 302
        )
        refused = client.post(
            url,
            {
                **payload,
                "edit-duration": "next_cycle",
                "edit-modifiers": [str(invalid.pk)],
            },
        )
        assert refused.status_code == 200
        assert "Choose a weapon modifier" in refused.content.decode()
        config.refresh_from_db()
        assert config.duration == "permanent"
        assert list(config.modifiers.all()) == [new]

    @pytest.mark.parametrize("mode", ["set", "improve", "worsen"])
    def test_signed_weapon_stat_amounts(self, default_pack, mode):
        from n26.library import authoring
        from n26.library.action_builder import _weapon_modifier

        stat = authoring.create_stat("AP", "Armour Piercing")
        spec = {"kind": "stat", "target": str(stat.pk), "mode": mode, "amount": "-2"}
        if mode == "set":
            assert _weapon_modifier(spec).changes_stat.amount == -2
        else:
            with pytest.raises(ValidationError, match="at least 0"):
                _weapon_modifier(spec)

    def test_author_selects_lasting_effect_and_unit_price(
        self, default_pack, person_type
    ):
        damage = SlotType.objects.create(name="Wear", is_lasting_effect=True)
        other = person_type
        discount = Counter.objects.create(name="Discount")
        result = {
            "otherModelType": str(other.pk),
            "discountCounter": str(discount.pk),
            "excludeCritical": True,
            "name": "Service components",
            "operation": "remove_effects",
            "slotType": str(damage.pk),
            "unitPrice": "15",
            "clearCritical": False,
            "guidance": "Resolve after income.",
        }
        action = create_from_draft(
            draft(
                useMode="free",
                requiresEndedCycle=True,
                warnSelectedFighterAction=True,
                outcomes=[result],
            )
        )
        effect = action.outcomes.get().outcome.remove_selected_effects
        assert (
            effect.other_model_type,
            effect.discount_counter,
            effect.exclude_critical,
            action.warn_selected_fighter_action,
        ) == (other, discount, True, True)
        assert (
            effect.slot_type,
            effect.unit_price,
            effect.guidance,
            effect.clear_critical,
        ) == (damage, 15, "Resolve after income.", False)
        tier = SlotType.objects.create(name="Equipment tier")
        from n26.library.forms import generate_form
        from n26.library.specs import specs

        form = generate_form(specs()["remove_selected_effects"])()
        assert not form.fields["slot_type"].queryset.filter(pk=tier.pk).exists()
        effect.slot_type = tier
        with pytest.raises(ValidationError, match="lasting effect"):
            effect.clean()
        with pytest.raises(ValidationError, match="lasting effect"):
            create_from_draft(
                draft(name="Invalid", outcomes=[{**result, "slotType": str(tier.pk)}])
            )
        assert not Action.objects.filter(name="Invalid").exists()

    def test_author_can_define_a_check_for_another_fighter(
        self, default_pack, admin_client
    ):
        from n26.library.models import Counter, Stat, Subtype
        from n26.library.standard_content import STANDARD_CONTENT

        STANDARD_CONTENT["auguries"].create()
        from n26.library.models import ProfileType

        rank = Subtype.objects.get(name="Champion")
        outcome = {
            "name": "Read the signs",
            "operation": "model_check",
            "otherModelType": str(ProfileType.objects.get(name="Fighter").pk),
            "targetSubtypes": [str(rank.pk)],
            "excludeRecovery": True,
            "requireTargetSelection": True,
            "checkStat": str(Stat.objects.get(field_name="willpower").pk),
            "checkCounter": str(Counter.objects.get(name="XP").pk),
            "fighterDetails": [str(Counter.objects.get(name="XP").pk), "condition"],
            "passAmount": "3",
            "failAmount": "-2",
        }
        action = create_from_draft(
            draft(
                name="Read the signs",
                useMode="free",
                requiresEndedCycle=True,
                outcomes=[outcome],
            )
        )
        check = action.outcomes.get().outcome.model_check
        assert check.require_target_selection
        assert (check.pass_amount, check.fail_amount, check.exclude_recovery) == (
            3,
            -2,
            True,
        )
        assert list(check.subtypes.all()) == [rank]
        configured = check.outcome
        path = reverse("authoring-detail", args=["outcome", configured.pk])

        def displayed():
            return list(
                configured.fighter_details.values_list("counter__name", flat=True)
            )

        assert displayed() == ["XP", None]
        assert (
            admin_client.get(path).context["fighter_details"]["values"]
            == outcome["fighterDetails"]
        )

        def save(values):
            return admin_client.post(
                path, {"act": "fighter-details", "details": json.dumps(values)}
            )

        assert save(list(reversed(outcome["fighterDetails"]))).status_code == 302
        assert displayed() == [None, "XP"]
        assert save(["condition", "condition"]).context["fighter_details"]["error"]
        assert save(["bad-counter"]).context["fighter_details"]["error"]
        assert displayed() == [None, "XP"]
        assert save([]).status_code == 302
        assert displayed() == []
        check.refresh_from_db()
        assert (check.pass_amount, check.fail_amount) == (3, -2)

    def test_author_can_set_both_fighter_results(self, default_pack, make_profile):
        from n26.library import authoring
        from n26.library.models import Stat
        from n26.library.standard_content import STANDARD_CONTENT

        STANDARD_CONTENT["model-characteristics"].create()
        profile = make_profile("Veteran")
        bundle = authoring.create_hidden("Veteran training")
        outcome = {
            "name": "Qualify",
            "operation": "model_check",
            "checkMode": "fighter",
            "otherModelType": str(profile.profile_type_id),
            "checkStat": str(Stat.objects.get(field_name="intelligence").pk),
            "excludedProfiles": [str(profile.pk)],
            "onPass": {"profile": str(profile.pk), "effects": str(bundle.pk)},
            "onFail": {"status": "recovery", "stashEquipment": True},
        }
        action = create_from_draft(
            draft(
                name="Qualify",
                useMode="free",
                requiresEndedCycle=True,
                warnSelectedFighterAction=True,
                outcomes=[outcome],
            )
        )
        check = action.outcomes.get().outcome.model_check
        assert check.counter_id is None and action.warn_selected_fighter_action
        assert check.warn_patient_action
        shared = create_from_draft(
            draft(
                name="Second qualification",
                requiresEndedCycle=True,
                useMode="free",
                outcomes=[{"existing": str(action.outcomes.get().outcome_id)}],
            )
        )
        check.refresh_from_db()
        assert not shared.warn_selected_fighter_action and check.warn_patient_action
        assert check.excluded_profiles.get() == profile
        assert (check.pass_result.profile, check.pass_result.effects) == (
            profile,
            bundle,
        )
        assert (
            check.fail_result.stash_equipment and check.fail_result.status == "recovery"
        )

    def test_authored_action_can_generate_a_tactic(self, default_pack):
        action = create_from_draft(
            draft(
                name="Gather intelligence",
                useMode="free",
                outcomes=[{"name": "Learn a tactic", "operation": "generate_tactic"}],
            )
        )
        assert action.outcomes.get().outcome.generate_gang_tactic_id

    def test_a_paid_action_creates_its_outcome_without_granting_it(self, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        action = create_from_draft(
            draft(
                outcomes=[
                    {
                        "name": "Upgrade rig",
                        "operation": "augment",
                        "slotType": str(tier.pk),
                    }
                ]
            )
        )

        assert not action.staged
        assert action.use_price.get().amount == 100
        assert action.outcomes.get().outcome.name == "Upgrade rig"
        assert not action.outcomes.get().outcome.staged

    def test_an_existing_outcome_can_be_reused_without_copying_it(self, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        from n26.library import authoring

        existing = authoring.create_outcome(
            "Upgrade rig", authoring.augment_carried_item(tier)
        )
        action = create_from_draft(
            draft(
                outcomes=[{"existing": str(existing.pk)}],
                useMode="free",
                prices=[],
            )
        )
        assert action.outcomes.get().outcome == existing
        assert Outcome.objects.count() == 1

    def test_repeat_use_is_optional_and_must_be_a_boolean(self, default_pack):
        spec = {
            "name": "Recover salvage",
            "operation": "changes",
            "changes": [{"kind": "credits", "amount": "17"}],
        }
        with pytest.raises(ValidationError, match="repeat"):
            create_from_draft(
                draft(name="Yard shift", outcomes=[spec], allowRepeatInCycle="false")
            )
        repeat = create_from_draft(
            draft(name="Yard shift", outcomes=[spec], allowRepeatInCycle=True)
        )
        assert repeat.allow_repeat_in_cycle
        assert repeat.use_price.get().amount == 100

    def test_a_credit_reward_can_be_the_whole_outcome(self, default_pack):
        action = create_from_draft(
            draft(
                useMode="free",
                prices=[],
                outcomes=[
                    {
                        "name": "Gather supplies",
                        "operation": "changes",
                        "changes": [{"kind": "credits", "amount": "15"}],
                    }
                ],
            )
        )

        changes = action.outcomes.get().outcome.apply_changes
        assert changes.changes.get().give_gang_credits.amount == 15
        assert not action.allow_repeat_in_cycle

    def test_an_invalid_price_rolls_back_all_new_content(self, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        with pytest.raises(ValidationError, match="Price must be at least 1"):
            create_from_draft(
                draft(
                    prices=[{"resource": "credits", "amount": "0"}],
                    outcomes=[
                        {
                            "name": "Upgrade rig",
                            "operation": "augment",
                            "slotType": str(tier.pk),
                        }
                    ],
                )
            )
        assert not Action.objects.exists()
        assert not Outcome.objects.exists()

    def test_long_names_return_validation_errors(self, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        outcome = {
            "name": "Upgrade rig",
            "operation": "augment",
            "slotType": str(tier.pk),
        }
        with pytest.raises(ValidationError, match="Action names cannot exceed"):
            create_from_draft(draft(name="A" * 201, outcomes=[outcome]))
        with pytest.raises(ValidationError, match="Outcome names cannot exceed"):
            create_from_draft(draft(outcomes=[{**outcome, "name": "O" * 201}]))
        assert not Action.objects.exists()
        assert not Outcome.objects.exists()

    def test_malformed_names_and_numeric_values_are_rejected(self, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        outcome = {
            "name": "Upgrade rig",
            "operation": "augment",
            "slotType": str(tier.pk),
        }
        with pytest.raises(ValidationError, match="Name the action"):
            create_from_draft(draft(name=None, outcomes=[outcome]))
        with pytest.raises(ValidationError, match="Name every outcome"):
            create_from_draft(draft(outcomes=[{**outcome, "name": {"wrong": 1}}]))
        for amount in (True, 1.9):
            with pytest.raises(ValidationError, match="Enter a number for price"):
                create_from_draft(
                    draft(
                        prices=[
                            {"resource": "credits", "payer": "gang", "amount": amount}
                        ],
                        outcomes=[outcome],
                    )
                )
        assert not Action.objects.exists()
        assert not Outcome.objects.exists()

    def test_a_rank_allowance_uses_a_table_with_the_same_counter(self, default_pack):
        from n26.library import authoring

        xp = Counter.objects.create(name="XP")
        kill = Counter.objects.create(name="Kill Count")
        table = authoring.create_rank_table("XP ranks", xp)
        tier = SlotType.objects.create(name="Augmentation")
        with pytest.raises(ValidationError, match="must use the selected counter"):
            create_from_draft(
                draft(
                    useMode="rank",
                    prices=[],
                    rankCounter=str(kill.pk),
                    rankTable=str(table.pk),
                    outcomes=[
                        {
                            "name": "Upgrade rig",
                            "operation": "augment",
                            "slotType": str(tier.pk),
                        }
                    ],
                )
            )
        assert not Action.objects.exists()

    def test_an_advancement_action_uses_xp_ranks_and_resolves_a_slot(
        self, default_pack
    ):
        from n26.library import authoring

        xp = Counter.objects.create(name="XP")
        ranks = authoring.create_rank_table("Standard fighter ranks", xp)
        slot_type = SlotType.objects.create(name="Advancement")
        picklist = Picklist.objects.create(
            name="Fighter advancement table", slot_type=slot_type
        )
        slot = Slot.objects.create(
            name="Advancement", slot_type=slot_type, picklist=picklist
        )

        action = create_from_draft(
            draft(
                name="Local advancement",
                useMode="rank",
                prices=[],
                rankCounter=str(xp.pk),
                rankTable=str(ranks.pk),
                outcomes=[
                    {
                        "name": "Local advancement result",
                        "operation": "advancement",
                        "slot": str(slot.pk),
                    }
                ],
            )
        )

        assert action.rank_allowance_rule.counter == xp
        assert action.outcomes.get().outcome.resolve_advancement.slot == slot

    def test_an_owned_pack_outcome_cannot_enter_a_system_action(self, default_pack):
        from n26.library import authoring

        owner = User.objects.create_user("pack-author")
        owned_pack = authoring.create_pack("Private test rules", owner=owner)
        tier = SlotType.objects.create(name="Private tier", pack=owned_pack)
        with pytest.raises(ValidationError, match="valid tier slot type"):
            create_from_draft(
                draft(
                    outcomes=[
                        {
                            "name": "Private upgrade",
                            "operation": "augment",
                            "slotType": str(tier.pk),
                        }
                    ]
                )
            )
        assert not Action.objects.exists()

    def test_staged_content_cannot_enter_a_live_action(self, default_pack):
        from n26.library import authoring

        staged_tier = SlotType.objects.create(name="Unpublished tier", staged=True)
        with pytest.raises(ValidationError, match="valid tier slot type"):
            create_from_draft(
                draft(
                    outcomes=[
                        {
                            "name": "Upgrade rig",
                            "operation": "augment",
                            "slotType": str(staged_tier.pk),
                        }
                    ]
                )
            )

        live_tier = SlotType.objects.create(name="Published tier")
        staged_outcome = authoring.create_outcome(
            "Unpublished result", authoring.augment_carried_item(live_tier)
        )
        staged_outcome.staged = True
        staged_outcome.save(update_fields=["staged"])
        with pytest.raises(ValidationError, match="valid outcome"):
            create_from_draft(
                draft(
                    useMode="free",
                    prices=[],
                    outcomes=[{"existing": str(staged_outcome.pk)}],
                )
            )
        assert not Action.objects.exists()

    def test_malformed_nested_drafts_are_refused_in_words(self, default_pack):
        with pytest.raises(ValidationError, match="valid price part"):
            create_from_draft(
                draft(prices=["not a price"], outcomes=[{"existing": "x"}])
            )
        with pytest.raises(ValidationError, match="valid outcome"):
            create_from_draft(draft(useMode="free", outcomes=["not an outcome"]))


class TestGrantingAnAction:
    """A grant is deliberate and cannot leak staged content through hiring."""

    def test_staged_actions_cannot_be_granted(self, default_pack, make_profile):
        action = Action.objects.create(name="Trial", timing="post_cycle", staged=True)
        profile = make_profile("Hunter")
        with pytest.raises(ValidationError, match="Put the action live"):
            grant_to_profiles(action, [str(profile.pk)])
        assert profile.built_ins_id is None

    def test_grant_rechecks_the_action_after_it_is_staged(
        self, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        stale = Action.objects.get(pk=action.pk)
        profile = make_profile("Hunter")
        action.staged = True
        action.save(update_fields=["staged"])

        with pytest.raises(ValidationError, match="Put the action live"):
            grant_to_profiles(stale, [str(profile.pk)])
        profile.refresh_from_db()
        assert profile.built_ins_id is None

    def test_granting_twice_does_not_duplicate_a_built_in(
        self, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        profile = make_profile("Hunter")
        assert grant_to_profiles(action, [str(profile.pk)]) == 1
        assert grant_to_profiles(action, [str(profile.pk)]) == 0
        profile.refresh_from_db()
        assert profile.built_ins.members.filter(action=action).count() == 1
        assert profile.built_ins.pack_id == profile.pack_id

    def test_bulk_grant_creates_a_set_for_each_entry_without_built_ins(
        self, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        first = make_profile("Hunter one")
        second = make_profile("Hunter two")

        with CaptureQueriesContext(connection) as queries:
            assert grant_to_profiles(action, [str(first.pk), str(second.pk)]) == 2
        assert any("FOR UPDATE" in query["sql"] for query in queries)

        first.refresh_from_db()
        second.refresh_from_db()
        assert first.built_ins_id != second.built_ins_id
        assert first.built_ins.members.filter(action=action).count() == 1
        assert second.built_ins.members.filter(action=action).count() == 1

    def test_archived_membership_does_not_block_a_new_grant(
        self, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        profile = make_profile("Hunter")
        grant_to_profiles(action, [str(profile.pk)])
        profile.refresh_from_db()
        member = profile.built_ins.members.get(action=action)
        member.archived = True
        member.save(update_fields=["archived"])

        assert grant_to_profiles(action, [str(profile.pk)]) == 1
        assert (
            profile.built_ins.members.filter(action=action, archived=False).count() == 1
        )

    def test_shared_built_ins_cannot_grant_an_unselected_entry(
        self, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        shared = DefaultAssignmentSet.objects.create(name="Shared starter set")
        first = make_profile("Hunter one", built_ins=shared)
        second = make_profile("Hunter two", built_ins=shared)

        with pytest.raises(ValidationError, match="shares its built-ins"):
            grant_to_profiles(action, [str(first.pk)])
        assert not shared.members.filter(action=action).exists()

        with CaptureQueriesContext(connection) as queries:
            assert grant_to_profiles(action, [str(first.pk), str(second.pk)]) == 2
        assert any(
            'FROM "library_defaultassignmentset"' in query["sql"]
            and "FOR UPDATE" in query["sql"]
            for query in queries
        )
        assert shared.members.filter(action=action).count() == 1

    def test_an_owned_action_cannot_be_granted_to_a_system_fighter_entry(
        self, default_pack, make_profile
    ):
        from n26.library import authoring

        owner = User.objects.create_user("pack-author")
        owned_pack = authoring.create_pack("Private test rules", owner=owner)
        action = Action.objects.create(
            name="Private action", timing="post_cycle", pack=owned_pack
        )
        profile = make_profile("Hunter")

        with pytest.raises(ValidationError, match="can only reference content"):
            grant_to_profiles(action, [str(profile.pk)])
        profile.refresh_from_db()
        assert profile.built_ins_id is None


class TestUseLimits:
    """An archived action cannot receive a new use limit."""

    def test_an_archived_action_keeps_its_existing_limit(self, default_pack):
        subtype = Subtype.objects.create(name="Spyrer")
        action = Action.objects.create(name="Trial", timing="post_cycle", archived=True)
        action.usable_by_subtypes.add(subtype)

        with pytest.raises(
            ValidationError, match="cannot change this action's use limit"
        ):
            set_use_limit(action, "any")
        assert list(action.usable_by_subtypes.all()) == [subtype]

    def test_limit_change_rechecks_a_stale_action(self, default_pack):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        stale = Action.objects.get(pk=action.pk)
        action.archived = True
        action.save(update_fields=["archived"])

        with pytest.raises(ValidationError, match="cannot change this action"):
            set_use_limit(stale, "any")

    def test_an_action_in_an_archived_pack_keeps_its_limit(self, default_pack):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        default_pack.archived = True
        default_pack.save(update_fields=["archived"])

        with pytest.raises(
            ValidationError, match="cannot change this action's use limit"
        ):
            set_use_limit(action, "any")

    def test_vehicle_profile_type_can_limit_a_model_action(
        self, default_pack, person_type
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        vehicle = ProfileType.objects.create(
            name="Vehicle", statline_type=person_type.statline_type
        )
        set_use_limit(action, f"type:{vehicle.pk}")
        assert list(action.usable_by_profile_types.all()) == [vehicle]

    def test_limit_changes_lock_the_action(self, default_pack):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        with CaptureQueriesContext(connection) as queries:
            set_use_limit(action, "any")
        assert any("FOR UPDATE" in query["sql"] for query in queries)


class TestAuthoringPages:
    """Staff can reach the builder and the next grant step."""

    def test_the_action_create_page_contains_the_builder(
        self, admin_client, default_pack
    ):
        page = admin_client.get(reverse("authoring-create", args=["action"]))
        assert page.status_code == 200
        assert b"An action takes a fighter through a sequence of steps" in page.content
        assert b"action-builder" in page.content
        assert page.context["builder"]["resultVerdicts"] == [
            {"value": "success", "label": "Success"},
            {"value": "failure", "label": "Failure"},
        ]
        assert page.context["builder"]["boonSources"] == [
            {"value": value, "label": label}
            for value, label in RollResult.BoonSource.choices
        ]

    def test_reusable_outcome_shows_its_configured_result(
        self, admin_client, default_pack
    ):
        from n26.library import authoring

        tier = SlotType.objects.create(name="Rig augmentation")
        authoring.create_outcome("Upgrade rig", authoring.augment_carried_item(tier))
        page = admin_client.get(reverse("authoring-create", args=["action"]))
        assert b"Upgrade rig" in page.content
        assert b"Advance a carried item in Rig augmentation" in page.content

    def test_builder_options_hide_staged_content(self, admin_client, default_pack):
        SlotType.objects.create(name="Unpublished tier", staged=True)
        Counter.objects.create(name="Unpublished counter", staged=True)
        page = admin_client.get(reverse("authoring-create", args=["action"]))
        assert page.status_code == 200
        assert b"Unpublished tier" not in page.content
        assert b"Unpublished counter" not in page.content

    def test_creating_redirects_to_grant(self, admin_client, default_pack):
        tier = SlotType.objects.create(name="Augmentation")
        response = admin_client.post(
            reverse("authoring-create", args=["action"]),
            {
                "draft": draft(
                    outcomes=[
                        {
                            "name": "Upgrade rig",
                            "operation": "augment",
                            "slotType": str(tier.pk),
                        }
                    ]
                )
            },
        )
        action = Action.objects.get(name="Suit Evolution")
        assert response.status_code == 302
        assert response.url == reverse("authoring-action-grant", args=[action.pk])
        assert not action.staged

    def test_mixed_cycle_usage_stays_with_the_action_and_its_outcomes(
        self, admin_client, default_pack, homebrew, make_profile
    ):
        from n26.library import authoring as a

        profile = make_profile("Lookout")
        marks = a.create_counter("Marks", pack=homebrew)
        stat = a.create_stat("A", "Awareness", pack=homebrew)
        check = a.create_outcome(
            "Practice",
            a.model_check(
                profile.profile_type,
                stat,
                marks,
                pass_amount=3,
                fail_amount=1,
                pack=homebrew,
            ),
            pack=homebrew,
        )
        extra = a.create_outcome(
            "Bring back salvage",
            a.apply_changes(a.give_gang_credits(17, pack=homebrew), pack=homebrew),
            pack=homebrew,
        )
        response = admin_client.post(
            reverse("authoring-create", args=["action"]),
            {
                "draft": draft(
                    name="Yard watch",
                    useMode="free",
                    requiresEndedCycle=True,
                    allowRepeatInCycle=True,
                    cycleFighterLimit="2",
                    warnSelectedFighterAction=True,
                    outcomes=[
                        {"existing": str(check.pk)},
                        {"existing": str(extra.pk), "additionalUse": True},
                    ],
                )
            },
        )
        assert response.status_code == 302
        action = Action.objects.get(name="Yard watch")
        assert response.url == reverse("authoring-action-grant", args=[action.pk])
        assert action.allow_repeat_in_cycle and action.warn_selected_fighter_action
        assert action.cycle_fighter_limit == 2
        assert list(action.outcomes.values_list("outcome_id", "additional_use")) == [
            (check.pk, False),
            (extra.pk, True),
        ]
        assert not check.model_check.warn_patient_action
        assert grant_to_profiles(action, [profile.pk]) == 1

    def test_grant_page_selects_multiple_fighter_entries(
        self, admin_client, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        first = make_profile("Hunter one")
        second = make_profile("Hunter two")
        url = reverse("authoring-action-grant", args=[action.pk])
        page = admin_client.get(url)
        assert page.status_code == 200
        assert b"Hunter one" in page.content
        response = admin_client.post(url, {"profiles": [str(first.pk), str(second.pk)]})
        assert response.status_code == 302
        first.refresh_from_db()
        second.refresh_from_db()
        assert first.built_ins.members.filter(action=action).exists()
        assert second.built_ins.members.filter(action=action).exists()

    def test_archived_grant_is_available_to_select_again(
        self, admin_client, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        profile = make_profile("Hunter")
        grant_to_profiles(action, [str(profile.pk)])
        profile.refresh_from_db()
        member = profile.built_ins.members.get(action=action)
        member.archived = True
        member.save(update_fields=["archived"])

        page = admin_client.get(reverse("authoring-action-grant", args=[action.pk]))
        assert page.status_code == 200
        assert page.context["rows"][0]["granted"] is False

    def test_owned_actions_do_not_offer_system_fighter_entries(
        self, admin_client, default_pack, make_profile
    ):
        from n26.library import authoring

        owner = User.objects.create_user("pack-author")
        owned_pack = authoring.create_pack("Private test rules", owner=owner)
        action = Action.objects.create(
            name="Private action", timing="post_cycle", pack=owned_pack
        )
        make_profile("System hunter")

        page = admin_client.get(reverse("authoring-action-grant", args=[action.pk]))

        assert page.status_code == 200
        assert page.context["rows"] == []
        assert b"No model entries yet" in page.content

    def test_optional_use_limit_does_not_grant_the_action(
        self, admin_client, default_pack, make_profile
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        spyrer = Subtype.objects.create(name="Spyrer")
        profile = make_profile("Hunter")
        url = reverse("authoring-action-grant", args=[action.pk])

        response = admin_client.post(
            url, {"act": "use_limit", "use_limit": f"subtype:{spyrer.pk}"}
        )
        assert response.status_code == 302
        assert list(action.usable_by_subtypes.all()) == [spyrer]
        assert profile.built_ins_id is None

        response = admin_client.post(url, {"act": "use_limit", "use_limit": "any"})
        assert response.status_code == 302
        assert not action.usable_by_subtypes.exists()

    def test_archived_current_limit_stays_selected_until_replaced(
        self, admin_client, default_pack
    ):
        action = Action.objects.create(name="Trial", timing="post_cycle")
        subtype = Subtype.objects.create(name="Old subtype", archived=True)
        action.usable_by_subtypes.add(subtype)
        url = reverse("authoring-action-grant", args=[action.pk])

        page = admin_client.get(url)
        assert page.status_code == 200
        assert page.context["current_limit_unavailable"] is True
        assert page.context["current_limit"] == f"subtype:{subtype.pk}"
        assert b"Current archived or unavailable limit" in page.content

        response = admin_client.post(
            url, {"act": "use_limit", "use_limit": f"subtype:{subtype.pk}"}
        )
        assert response.status_code == 200
        assert list(action.usable_by_subtypes.all()) == [subtype]

    def test_archived_actions_show_no_grant_or_use_limit_controls(
        self, admin_client, default_pack
    ):
        action = Action.objects.create(
            name="Retired trial", timing="post_cycle", archived=True
        )
        url = reverse("authoring-action-grant", args=[action.pk])

        page = admin_client.get(url)

        assert page.status_code == 200
        assert b"You cannot grant or change this action" in page.content
        assert b"Grant selected entries" not in page.content
        assert b"Save use limit" not in page.content

        response = admin_client.post(url, {"act": "use_limit", "use_limit": "any"})
        assert response.status_code == 200
        assert b"You cannot change this action&#x27;s use limit" in response.content


def test_a_battle_xp_allowance_is_authored_with_an_existing_outcome(default_pack):
    from n26.library import authoring as a

    kind = a.create_slot_type("Names")
    table = a.create_picklist("Names", kind)
    slot = a.create_slot("Name", kind, table)
    outcome = a.create_outcome("Name", a.resolve_advancement(slot))
    action = create_from_draft(
        draft(
            name="Earn a name",
            useMode="battle",
            minimumXp="5",
            prices=[],
            outcomes=[{"existing": str(outcome.pk)}],
        )
    )
    assert action.battle_allowance_rule.minimum_xp == 5
    assert action.allowance_rule == action.battle_allowance_rule
    assert not action.use_price.exists()
    assert action.outcomes.get().outcome == outcome
    for value in ("0", "-1", "1.5", "", True):
        with pytest.raises(ValidationError):
            create_from_draft(
                draft(
                    name="Invalid",
                    useMode="battle",
                    minimumXp=value,
                    prices=[],
                    outcomes=[{"existing": str(outcome.pk)}],
                )
            )
    assert not Action.objects.filter(name="Invalid").exists()


def test_authors_can_reuse_a_record_only_outcome(default_pack):
    from n26.library import authoring

    first = create_from_draft(
        draft(
            name="Stand watch",
            useMode="free",
            requiresEndedCycle=True,
            outcomes=[
                {
                    "operation": "record_action",
                    "name": "Take a shift",
                    "guidance": "Record the fighter on watch.",
                }
            ],
        )
    )
    outcome = first.outcomes.get().outcome
    second = create_from_draft(
        draft(
            name="Volunteer", useMode="free", outcomes=[{"existing": str(outcome.pk)}]
        )
    )
    assert second.outcomes.get().outcome == outcome
    assert str(outcome.record_action) == "Record the fighter on watch."
    assert str(authoring.record_action()) == "Record action only"
    with pytest.raises(ValidationError):
        create_from_draft(
            draft(
                name="Incomplete changes",
                useMode="free",
                outcomes=[{"operation": "changes", "name": "Empty", "changes": []}],
            )
        )


@pytest.mark.parametrize("boundary", [2, 4])
def test_roll_table_refuses_overlaps_and_gaps_without_partial_changes(
    default_pack, boundary
):
    from n26.library.models import GiveGangCredits

    before = GiveGangCredits.objects.count()
    with pytest.raises(ValidationError, match="gaps or overlaps"):
        create_from_draft(
            draft(
                outcomes=[
                    {
                        "name": "Look for parts",
                        "operation": "roll_for_result",
                        "table": {
                            "dice": "d6",
                            "results": [
                                {
                                    "name": "Parts",
                                    "bands": [{"kind": "below", "value": boundary}],
                                    "changes": [{"kind": "credits", "amount": 10}],
                                },
                                {
                                    "name": "Nothing",
                                    "bands": [{"kind": "above", "value": 4}],
                                },
                            ],
                        },
                    }
                ]
            )
        )
    assert GiveGangCredits.objects.count() == before
