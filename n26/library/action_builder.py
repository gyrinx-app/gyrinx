"""Compile the action builder's draft through the public authoring verbs."""

import json

from django.core.exceptions import ValidationError
from django.db import models, transaction

from n26.library import authoring
from n26.library.forms import cross_pack_refusal
from n26.library.models import (
    Action,
    Category,
    Collection,
    Counter,
    DefaultAssignment,
    DefaultAssignmentSet,
    Hidden,
    MedicalCare,
    Modifier,
    Outcome,
    Pickable,
    Profile,
    ProfileType,
    RankTable,
    Section,
    Slot,
    SlotType,
    Stat,
    Subtype,
    Trait,
)
from n26.library.references import carrying_models


def _char_max(model: type[models.Model], name: str) -> int:
    field = model._meta.get_field(name)
    assert isinstance(field, models.CharField)
    assert field.max_length is not None
    return field.max_length


def _choice(model, pk, label):
    try:
        return (
            model.objects.outside_campaign_packs()
            .unarchived()
            .get(
                pk=pk,
                staged=False,
                pack__archived=False,
                pack__owner__isnull=True,
            )
        )
    except model.DoesNotExist, ValueError, TypeError, ValidationError:
        raise ValidationError(f"Choose a valid {label}.") from None


def _integer(value, label, *, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        raise ValidationError(f"Enter a number for {label}.")
    try:
        number = int(value)
    except TypeError, ValueError:
        raise ValidationError(f"Enter a number for {label}.") from None
    if number < minimum:
        raise ValidationError(f"{label.capitalize()} must be at least {minimum}.")
    if number > 2_147_483_647:
        raise ValidationError(f"{label.capitalize()} is too large.")
    return number


def fighter_detail_counters(values, retained=None):
    if not isinstance(values, list) or not all(
        isinstance(item, str) for item in values
    ):
        raise ValidationError("Choose a valid fighter detail.")
    retained = retained or {}
    return [
        None
        if key == "condition"
        else retained.get(key) or _choice(Counter, key, "fighter counter")
        for key in values
    ]


def _weapon_modifier(spec):
    if not isinstance(spec, dict):
        raise ValidationError("Choose a weapon modifier.")
    if spec.get("existing"):
        return _choice(Modifier, spec["existing"], "weapon modifier")
    if spec.get("kind") == "trait":
        target = _choice(Trait, spec.get("target"), "weapon trait")
        effect = authoring.ef_adds(target)
        name = f"Add {target}"
    elif spec.get("kind") == "stat":
        stat = _choice(Stat, spec.get("target"), "weapon characteristic")
        mode = spec.get("mode", "improve")
        if mode not in ("improve", "worsen", "set"):
            raise ValidationError("Choose how the characteristic changes.")
        effect = authoring.ef_changes_stat(
            stat,
            mode,
            _integer(
                spec.get("amount"),
                "characteristic change",
                minimum=-2_147_483_648 if mode == "set" else 0,
            ),
        )
        name = str(effect).capitalize()
    else:
        raise ValidationError("Choose what the new weapon modifier changes.")
    supplied = spec.get("name", "")
    if not isinstance(supplied, str):
        raise ValidationError("Enter a modifier name.")
    name = supplied.strip() or name
    if len(name) > _char_max(Modifier, "name"):
        raise ValidationError("Modifier names cannot exceed 200 characters.")
    if Modifier.objects.in_default_pack().filter(name__iexact=name).exists():
        raise ValidationError(
            f"A modifier named {name} already exists. Select it or give the new modifier a different name."
        )
    return authoring.modifier(name, authoring.targets_attached_weapon(), effect)


def _choices(model, keys, label):
    if (
        not isinstance(keys, list)
        or len(keys) > 100
        or any(not isinstance(k, str) for k in keys)
        or len(set(keys)) != len(keys)
    ):
        raise ValidationError(f"Select distinct values for {label}.")
    return [_choice(model, key, label) for key in keys]


@transaction.atomic
def build_improvements(name, spec, *, rule=None, keep_selectors=False):
    rules = spec.get("improvements")
    groups = spec.get("weaponGroups")
    if (
        not isinstance(rules, list)
        or not 1 <= len(rules) <= 30
        or not isinstance(groups, list)
        or (not keep_selectors and not 1 <= len(groups) <= 20)
    ):
        raise ValidationError("Add a weapon category and at least one improvement.")
    stash = spec.get("includeStash", True)
    if not isinstance(stash, bool):
        raise ValidationError("Choose whether to include the gang stash.")
    gain = _integer(spec.get("ratingGain", 0), "weapon value increase")
    if rule is None:
        config = authoring.improve_weapon(name, gain, stash)
    else:
        config = rule
        config.rating_gain = gain
        config.include_stash = stash
        config.save(update_fields=["rating_gain", "include_stash", "modified"])
        config.improvements.all().delete()
    if rule and not keep_selectors:
        old_scopes = list(config.selectors.all())
        config.selectors.clear()
        for scope in old_scopes:
            if not scope.improveweapon_set.exists() and not hasattr(scope, "modifier"):
                scope.delete()
    for group in [] if keep_selectors else groups:
        if not isinstance(group, dict):
            raise ValidationError("Choose a weapon category.")
        conditions = [
            authoring.in_categories(
                _choice(Category, group.get("category"), "weapon category")
            )
        ]
        if group.get("trait"):
            conditions.append(
                authoring.has_traits(_choice(Trait, group["trait"], "required trait"))
            )
        config.selectors.add(authoring.targets_weapons(*conditions))
    for position, item in enumerate(rules):
        if (
            not isinstance(item, dict)
            or not isinstance(item.get("name"), str)
            or not 1 <= len(item["name"].strip()) <= 200
        ):
            raise ValidationError("Name each improvement using up to 200 characters.")
        mods = item.get("modifiers", [])
        if not isinstance(mods, list) or len(mods) > 20:
            raise ValidationError("Choose up to twenty modifiers.")
        ranks = _choices(Trait, item.get("ranks", []), "trait ranks")
        if not mods and not ranks:
            raise ValidationError("Choose a modifier or add a trait rank.")
        required = _choices(Trait, item.get("required", []), "required traits")
        excluded = _choices(Trait, item.get("excluded", []), "excluded traits")
        if set(required) & set(excluded):
            raise ValidationError("A trait cannot be both required and excluded.")
        built = [_weapon_modifier(m) for m in mods]
        if len(set(built)) != len(built):
            raise ValidationError("Select each modifier once.")
        stat = (
            _choice(Stat, item["minimumStat"], "limited characteristic")
            if item.get("minimumStat")
            else None
        )
        if stat and not any(
            m.changes_stat_id and m.changes_stat.stat_id == stat.pk for m in built
        ):
            raise ValidationError(
                "Choose a limit for a characteristic this improvement changes."
            )
        option = authoring.weapon_improvement(
            config,
            item["name"].strip(),
            position,
            built,
            required,
            excluded,
            _choice(Trait, item["firstRequires"], "first rank requirement")
            if ranks and item.get("firstRequires")
            else None,
            stat,
            _integer(item.get("minimum", 0), "minimum value", minimum=-2147483648)
            if stat
            else 0,
        )
        for index, trait in enumerate(ranks):
            authoring.weapon_improvement_rank(option, trait, index)
    return config


def _fighter_result(spec):
    if not isinstance(spec, dict) or not isinstance(
        spec.get("stashEquipment", False), bool
    ):
        raise ValidationError("Choose valid fighter changes.")
    return authoring.fighter_check_result(
        profile=_choice(Profile, spec["profile"], "destination profile")
        if spec.get("profile")
        else None,
        effects=_choice(Hidden, spec["effects"], "effect bundle")
        if spec.get("effects")
        else None,
        clear_effect_type=_choice(SlotType, spec["clearType"], "lasting effect type")
        if spec.get("clearType")
        else None,
        status=spec.get("status", ""),
        stash_equipment=spec.get("stashEquipment", False),
    )


def _outcome(spec, *, warn_selected_fighter):
    if not isinstance(spec, dict):
        raise ValidationError("Choose a valid outcome.")
    if spec.get("existing"):
        return _choice(Outcome, spec.get("existing"), "outcome")
    raw_name = spec.get("name")
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    if not name:
        raise ValidationError("Name every outcome.")
    if len(name) > _char_max(Outcome, "name"):
        raise ValidationError("Outcome names cannot exceed 200 characters.")
    kind = spec.get("operation")
    if kind == "augment":
        operation = authoring.augment_carried_item(
            _choice(SlotType, spec.get("slotType"), "tier slot type")
        )
    elif kind == "treat_model":
        profiles = spec.get("targetProfiles", [])
        restrict = spec.get("restrictProfiles", False)
        automatic = spec.get("recoverCritical", False)
        if (
            not isinstance(profiles, list)
            or not isinstance(restrict, bool)
            or not isinstance(automatic, bool)
        ):
            raise ValidationError("Choose valid treatment settings.")
        operation = authoring.treat_model(
            _choice(ProfileType, spec.get("otherModelType"), "model type"),
            _choice(SlotType, spec.get("slotType"), "lasting effect type"),
            _integer(spec.get("threshold"), "success threshold", minimum=1),
            [_choice(Profile, key, "model profile") for key in profiles],
            restrict,
            automatic,
            medical_care=_choice(
                MedicalCare, spec["medicalCare"], "critical care rules"
            )
            if spec.get("medicalCare")
            else None,
        )
    elif kind == "change_fittings":
        operation = authoring.change_fittings(
            name,
            host_category=_choice(Category, spec["hostCategory"], "equipment category")
            if spec.get("hostCategory")
            else None,
            fitting_category=_choice(
                Category, spec["fittingCategory"], "fitting category"
            )
            if spec.get("fittingCategory")
            else None,
            collection=_choice(
                Collection, spec["purchaseCollection"], "purchase collection"
            )
            if spec.get("purchaseCollection")
            else None,
            maximum=_integer(spec["fittingLimit"], "fitting limit", minimum=1)
            if spec.get("fittingLimit") not in (None, "")
            else None,
        )
    elif kind == "improve_weapon":
        operation = build_improvements(name, spec)
    elif kind == "modify_weapon_profile":
        mods = spec.get("weaponModifiers")
        if not isinstance(mods, list) or not 1 <= len(mods) <= 20:
            raise ValidationError("Choose between one and twenty weapon modifiers.")
        built = [_weapon_modifier(row) for row in mods]
        if len({row.pk for row in built}) != len(built):
            raise ValidationError("Select each modifier once.")
        operation = authoring.modify_weapon_profile(
            _choice(Section, spec.get("weaponSection"), "weapon section"),
            _choice(ProfileType, spec.get("bearerType"), "bearer type"),
            built,
            _choice(Trait, spec["excludedTrait"], "excluded trait")
            if spec.get("excludedTrait")
            else None,
            spec.get("duration", "next_cycle"),
        )
    elif kind == "model_check":
        subtypes = spec.get("targetSubtypes", [])
        exclude = spec.get("excludeRecovery", False)
        deliberate = spec.get("requireTargetSelection", False)
        if (
            not isinstance(subtypes, list)
            or not isinstance(exclude, bool)
            or not isinstance(deliberate, bool)
        ):
            raise ValidationError("Choose valid target fighter requirements.")
        if spec.get("checkMode", "counter") == "fighter":
            changes = {
                # Older workers read the warning from these newly created operations.
                "warn_patient_action": warn_selected_fighter,
                "pass_result": _fighter_result(spec.get("onPass")),
                "fail_result": _fighter_result(spec.get("onFail")),
                "excluded_profiles": _choices(
                    Profile, spec.get("excludedProfiles", []), "excluded profile"
                ),
                "cycle_injuries": _choices(
                    Pickable, spec.get("cycleInjuries", []), "injury"
                ),
                "conflicting_actions": _choices(
                    Action, spec.get("conflictingActions", []), "action"
                ),
            }
        else:
            changes = {
                "counter": _choice(Counter, spec.get("checkCounter"), "counter"),
                "pass_amount": _integer(
                    spec.get("passAmount"), "change on a pass", minimum=-32768
                ),
                "fail_amount": _integer(
                    spec.get("failAmount"), "change on a failure", minimum=-32768
                ),
            }
        operation = authoring.model_check(
            _choice(ProfileType, spec.get("otherModelType"), "model type"),
            _choice(Stat, spec.get("checkStat"), "characteristic"),
            subtypes=[_choice(Subtype, key, "subtype") for key in subtypes],
            exclude_recovery=exclude,
            require_target_selection=deliberate,
            **changes,
        )
    elif kind == "collect_boon":
        from n26.library.roll_tables import compile_boon

        operation = compile_boon(spec, _choice)
    elif kind == "roll_for_result":
        from n26.library.roll_tables import compile_table

        operation = compile_table(spec.get("table"), _choice)
    elif kind == "record_action":
        guidance = spec.get("guidance", "")
        if not isinstance(guidance, str):
            raise ValidationError("Enter guidance for this outcome.")
        operation = authoring.record_action(guidance.strip())
    elif kind == "generate_tactic":
        operation = authoring.generate_gang_tactic()
    elif kind == "remove_effects":
        guidance = spec.get("guidance", "")
        clear_critical = spec.get("clearCritical", False)
        if not isinstance(guidance, str) or not isinstance(clear_critical, bool):
            raise ValidationError("Choose valid effect removal settings.")
        exclude = spec.get("excludeCritical", False)
        if not isinstance(exclude, bool):
            raise ValidationError("Choose valid treatment settings.")
        operation = authoring.remove_selected_effects(
            _choice(SlotType, spec.get("slotType"), "lasting effect type"),
            _integer(spec.get("unitPrice"), "credits per effect"),
            guidance.strip(),
            clear_critical,
            other_model_type=_choice(ProfileType, spec["otherModelType"], "model type")
            if spec.get("otherModelType")
            else None,
            discount_counter=_choice(
                Counter, spec["discountCounter"], "discount counter"
            )
            if spec.get("discountCounter")
            else None,
            exclude_critical=exclude,
            warn_patient_action=warn_selected_fighter
            and bool(spec.get("otherModelType")),
        )
    elif kind == "advancement":
        operation = authoring.resolve_advancement(
            _choice(Slot, spec.get("slot"), "advancement slot")
        )
    elif kind == "changes":
        changes = []
        if not isinstance(spec.get("changes"), list):
            raise ValidationError(f"Add valid changes to {name}.")
        for change in spec["changes"]:
            if not isinstance(change, dict):
                raise ValidationError(f"Add valid changes to {name}.")
            if change.get("kind") == "counter":
                if change.get("mode") not in ("set", "add", "subtract"):
                    raise ValidationError("Choose how the counter changes.")
                changes.append(
                    authoring.counter_change(
                        _choice(Counter, change.get("counter"), "counter"),
                        change.get("mode"),
                        _integer(change.get("amount"), "change amount", minimum=0),
                    )
                )
            elif change.get("kind") == "picks":
                changes.append(
                    authoring.remove_picks(
                        _choice(SlotType, change.get("slotType"), "slot type")
                    )
                )
            elif change.get("kind") == "trade_points":
                changes.append(
                    authoring.contribute_trade_points(
                        amount=_integer(change.get("amount"), "Trade Points", minimum=1)
                    )
                )
            elif change.get("kind") == "trade_points_from_counter":
                changes.append(
                    authoring.contribute_trade_points(
                        counter=_choice(
                            Counter, change.get("counter"), "contribution counter"
                        )
                    )
                )
            elif change.get("kind") == "credits":
                changes.append(
                    authoring.give_gang_credits(
                        _integer(change.get("amount"), "credits to stash", minimum=1)
                    )
                )
            else:
                raise ValidationError("Choose a change type.")
        if not changes:
            raise ValidationError(f"Add a change to {name}.")
        operation = authoring.apply_changes(*changes)
    else:
        raise ValidationError("Choose what each outcome does.")
    return authoring.create_outcome(
        name,
        operation=operation,
        fighter_details=(
            fighter_detail_counters(spec["fighterDetails"])
            if "fighterDetails" in spec
            else None
        ),
    )


@transaction.atomic
def create_from_draft(raw, *, editing=None, version=None):
    """Validate the whole draft and create one action atomically."""
    try:
        draft = json.loads(raw)
    except TypeError, ValueError:
        raise ValidationError(
            "The action draft could not be read. Reload and try again."
        ) from None
    if not isinstance(draft, dict):
        raise ValidationError(
            "The action draft could not be read. Reload and try again."
        )
    raw_name = draft.get("name")
    name = raw_name.strip() if isinstance(raw_name, str) else ""
    if not name:
        raise ValidationError("Name the action.")
    if len(name) > _char_max(Action, "name"):
        raise ValidationError("Action names cannot exceed 200 characters.")
    if draft.get("subject") == Action.Subject.GANG:
        from n26.library.gang_action_content import compile_action

        return compile_action(
            draft,
            name=name,
            choice=_choice,
            integer=_integer,
            editing=editing,
            version=version,
        )
    if (
        editing
        or draft.get("subject", Action.Subject.FIGHTER) != Action.Subject.FIGHTER
    ):
        raise ValidationError("Choose a fighter or a gang action.")
    timing = draft.get("timing")
    if timing not in ("recruitment", "post_cycle"):
        raise ValidationError("Choose when the action starts.")
    ended_cycle = draft.get("requiresEndedCycle", False)
    if not isinstance(ended_cycle, bool):
        raise ValidationError("Choose where the action starts.")
    repeat = draft.get("allowRepeatInCycle", False)
    if not isinstance(repeat, bool):
        raise ValidationError("Choose whether a fighter can repeat this action.")
    raw_limit = draft.get("cycleFighterLimit")
    limit = (
        None
        if raw_limit in (None, "")
        else _integer(raw_limit, "fighters per gang per cycle")
    )
    specs = draft.get("outcomes")
    if not isinstance(specs, list) or not specs:
        raise ValidationError("Add at least one outcome.")
    if len(specs) > 20:
        raise ValidationError("An action cannot have more than 20 outcomes.")
    mode = draft.get("useMode")
    allowance = None
    price = []
    if mode == "paid":
        parts = draft.get("prices")
        if not isinstance(parts, list) or not parts:
            raise ValidationError("Add a price or choose no use price.")
        for part in parts:
            if not isinstance(part, dict):
                raise ValidationError("Choose a valid price part.")
            resource = part.get("resource")
            if resource not in ("credits", "counter"):
                raise ValidationError("Choose a price resource.")
            payer = part.get("payer")
            if resource == "credits":
                payer = "gang"
            elif payer not in ("gang", "fighter"):
                raise ValidationError("Choose who pays the counter.")
            price.append(
                {
                    "resource": resource,
                    "payer": payer,
                    "amount": _integer(part.get("amount"), "price", minimum=1),
                    "counter": (
                        _choice(Counter, part.get("counter"), "price counter")
                        if resource == "counter"
                        else None
                    ),
                }
            )
    elif mode == "recruitment":
        if timing != "recruitment":
            raise ValidationError("Recruitment uses need recruitment timing.")
        allowance = authoring.recruitment_allowance_rule()
    elif mode == "rank":
        if timing != "post_cycle":
            raise ValidationError("Rank uses need after-cycle timing.")
        table = _choice(RankTable, draft.get("rankTable"), "rank table")
        counter = _choice(Counter, draft.get("rankCounter"), "rank counter")
        if table.counter_id != counter.pk:
            raise ValidationError("The rank table must use the selected counter.")
        allowance = authoring.rank_allowance_rule(counter)
    elif mode == "battle":
        if timing != "post_cycle":
            raise ValidationError("Battle XP uses need after-cycle timing.")
        allowance = authoring.battle_allowance_rule(
            _integer(draft.get("minimumXp"), "battle XP threshold", minimum=1)
        )
    elif mode != "free":
        raise ValidationError("Choose how uses work.")
    warn = draft.get(
        "warnSelectedFighterAction",
        any(
            isinstance(spec, dict) and spec.get("warnPatientAction") is True
            for spec in specs
        ),
    )
    if not isinstance(warn, bool):
        raise ValidationError("Choose a valid selected fighter warning.")
    outcomes = [_outcome(spec, warn_selected_fighter=warn) for spec in specs]
    if not ended_cycle and any(
        row.roll_for_result_id
        and row.roll_for_result.results.filter(boon_type__isnull=False).exists()
        for row in outcomes
    ):
        raise ValidationError(
            "Start this action from an ended cycle to collect an asset boon."
        )
    if not ended_cycle and any(
        row.roll_for_result_id and row.roll_for_result.participant_action_id
        for row in outcomes
    ):
        raise ValidationError(
            "Start this action from an ended cycle to include a previous participant."
        )
    if not ended_cycle and any(
        row.apply_changes_id
        and row.apply_changes.changes.filter(
            contribute_trade_points__isnull=False
        ).exists()
        for row in outcomes
    ):
        raise ValidationError(
            "Start this action from an ended cycle to contribute Trade Points."
        )
    if not ended_cycle and any(
        row.modify_weapon_profile_id
        and row.modify_weapon_profile.duration == "next_cycle"
        for row in outcomes
    ):
        raise ValidationError(
            "Start this action from an ended cycle to use the next cycle as its duration."
        )
    if warn and not (ended_cycle and any(row.chooses_fighter for row in outcomes)):
        raise ValidationError(
            "The selected fighter warning needs an ended cycle and an outcome that chooses another fighter."
        )
    if len({row.pk for row in outcomes}) != len(outcomes):
        raise ValidationError("Each outcome can appear only once.")
    action = authoring.create_action(
        name,
        timing,
        outcomes=(),
        requires_ended_cycle=ended_cycle,
        allow_repeat_in_cycle=repeat,
        warn_selected_fighter_action=warn,
        cycle_fighter_limit=limit,
        use_price=price,
        allowance_rule=allowance,
        price=_integer(draft.get("acquisitionPrice", 0), "acquisition price"),
    )
    for position, (spec, outcome) in enumerate(zip(specs, outcomes, strict=True)):
        required = spec.get("eligibilityCounter")
        extra = spec.get("additionalUse", False)
        if not isinstance(extra, bool):
            raise ValidationError(
                "Choose whether the outcome uses the ordinary action."
            )
        authoring.add_action_outcome(
            action,
            outcome,
            position=position,
            eligibility_counter=_choice(Counter, required, "eligibility counter")
            if required
            else None,
            additional_use=extra,
        )
    return action


@transaction.atomic
def grant_to_profiles(action, profile_ids):
    """Grant a live action to selected model entries, skipping existing grants."""
    action = (
        Action.objects.select_related("pack")
        .select_for_update(of=("self", "pack"))
        .get(pk=action.pk)
    )
    if action.subject == Action.Subject.GANG:
        raise ValidationError(
            "Grant this action through a modifier that targets the gang."
        )
    if action.staged:
        raise ValidationError(
            "Put the action live before granting it to model entries."
        )
    if action.archived or action.pack.archived:
        raise ValidationError("Archived actions cannot be granted.")
    ids = list(dict.fromkeys(profile_ids))
    if not ids:
        raise ValidationError("Select at least one model entry.")
    profiles = list(
        Profile.objects.outside_campaign_packs()
        .unarchived()
        .filter(pk__in=ids)
        .select_related("pack", "profile_type", "built_ins")
        .order_by("pk")
        .select_for_update(of=("self",))
    )
    if len(profiles) != len(ids):
        raise ValidationError("Select valid model entries.")
    for profile in profiles:
        refusal = cross_pack_refusal(profile.pack, action)
        if refusal:
            raise ValidationError(refusal)
    selected = {profile.pk for profile in profiles}
    shared_sets = {profile.built_ins_id for profile in profiles if profile.built_ins_id}
    if shared_sets:
        list(
            DefaultAssignmentSet.objects.filter(pk__in=shared_sets)
            .order_by("pk")
            .select_for_update()
        )
        for model in carrying_models():
            if not hasattr(model, "built_ins"):
                continue
            others = model.objects.filter(built_ins_id__in=shared_sets)
            if model is Profile:
                others = others.exclude(pk__in=selected)
            if others.exists():
                raise ValidationError(
                    "A selected model entry shares its built-ins with other content. "
                    "Select every entry sharing that set, or give it separate built-ins first."
                )
    already_granted_sets = set(
        DefaultAssignment.objects.filter(
            default_set_id__in=shared_sets, action=action, archived=False
        ).values_list("default_set_id", flat=True)
    )
    missing = [
        profile
        for profile in profiles
        if profile.built_ins_id not in already_granted_sets
    ]
    written_sets = set()
    for profile in missing:
        original_set_id = profile.built_ins_id
        if original_set_id is not None and original_set_id in written_sets:
            continue
        authoring.add_built_in(profile, action, pack=profile.pack)
        if original_set_id is not None:
            written_sets.add(original_set_id)
    return len(missing)


@transaction.atomic
def set_use_limit(action, value):
    """Narrow who may use a granted action; this never grants the action."""
    action = (
        Action.objects.select_related("pack")
        .select_for_update(of=("self", "pack"))
        .get(pk=action.pk)
    )
    if action.subject == Action.Subject.GANG:
        raise ValidationError("Gang actions cannot have fighter restrictions.")
    if action.archived or action.pack.archived:
        raise ValidationError(
            "You cannot change this action's use limit. The action or its pack is archived."
        )
    allowed = {"type": ProfileType, "subtype": Subtype, "entry": Profile}
    if value == "any":
        authoring.set_usable_by(
            action,
            usable_by_profile_types=[],
            usable_by_subtypes=[],
            usable_by_profiles=[],
        )
        return
    kind, separator, pk = value.partition(":")
    if not separator or kind not in allowed:
        raise ValidationError("Choose a valid use limit.")
    model = allowed[kind]
    try:
        row = model.objects.outside_campaign_packs().unarchived().get(pk=pk)
    except model.DoesNotExist, ValueError, TypeError, ValidationError:
        raise ValidationError("Choose a valid use limit.") from None
    refusal = cross_pack_refusal(action.pack, row)
    if refusal:
        raise ValidationError(refusal)
    authoring.set_usable_by(
        action,
        usable_by_profile_types=[row] if kind == "type" else [],
        usable_by_subtypes=[row] if kind == "subtype" else [],
        usable_by_profiles=[row] if kind == "entry" else [],
    )
