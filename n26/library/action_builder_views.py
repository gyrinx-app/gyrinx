"""The guided staff pages for creating and granting actions."""

import json

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from n26.core.status import Status
from n26.library import alliance_views
from n26.library.action_builder import (
    create_from_draft,
    fighter_detail_counters,
    grant_to_profiles,
    set_use_limit,
)
from n26.library.forms import cross_pack_refusal
from n26.library.models import (
    Action,
    AssetType,
    Category,
    Collection,
    Counter,
    GangActionOptions,
    GangChange,
    Hidden,
    MedicalCare,
    Modifier,
    Outcome,
    Pickable,
    Picklist,
    Profile,
    ProfileType,
    RankTable,
    RollResult,
    Section,
    Slot,
    SlotType,
    Stat,
    StatlineTypeStat,
    Subtype,
    Trait,
    Weapon,
)


def _available(model, *conditions, **filters):
    return (
        model.objects.outside_campaign_packs()
        .unarchived()
        .filter(
            *conditions,
            staged=False,
            pack__archived=False,
            pack__owner__isnull=True,
            **filters,
        )
    )


def _options(model, *conditions, **filters):
    return [
        {
            "value": str(row.pk),
            "label": getattr(row, "authoring_label", None) or str(row),
        }
        for row in _available(model, *conditions, **filters)
    ]


def _profile_options():
    stats = {}
    for shape, stat in _available(StatlineTypeStat).values_list(
        "statline_type_id", "stat_id"
    ):
        stats.setdefault(str(shape), []).append(str(stat))
    profiles = [
        {
            "value": str(row.pk),
            "label": getattr(row, "authoring_label", None) or str(row),
            "shape": str(row.profile_type.statline_type_id),
        }
        for row in _available(Profile).select_related("profile_type")
    ]
    return {"profiles": profiles, "profileStats": stats}


def weapon_options():
    return {
        "weaponCategories": [
            {"value": str(c.pk), "label": f"{c.section} · {c.name}"}
            for c in Category.objects.outside_campaign_packs()
            .selectable()
            .filter(pack__owner__isnull=True, pack__archived=False)
            .select_related("section")
        ],
        "weaponTraits": _options(Trait),
        "stats": _options(Stat),
        "weaponModifiers": _options(
            Modifier,
            Q(changes_stat__isnull=False) | Q(adds_assignable__trait__isnull=False),
            targets_attached_weapon__isnull=False,
        ),
    }


def _weapon_group_fields(rule):
    groups = []
    scopes = list(
        rule.selectors.prefetch_related(
            "in_categories__categories", "has_traits__traits", "is_one_of__weapons"
        )
    )
    for scope in scopes:
        categories = list(scope.in_categories.all())
        traits = list(scope.has_traits.all())
        required = [t for group in traits for t in group.traits.all()]
        if (
            scope.is_one_of.all()
            or len(categories) != 1
            or not categories[0].categories.all()
            or len(traits) > 1
            or len(required) > 1
        ):
            return [], [str(s) for s in scopes]
        groups.extend(
            {"category": str(cat.pk), "trait": str(required[0].pk) if required else ""}
            for cat in categories[0].categories.all()
        )
    return groups, [] if scopes else ["All weapons"]


def _improvement_draft(rule, groups=None):
    if groups is None:
        groups, _ = _weapon_group_fields(rule)
    options = []
    for row in rule.improvements.prefetch_related(
        "modifiers", "required_traits", "excluded_traits", "ranks"
    ):
        options.append(
            {
                "name": row.name,
                "required": [str(t.pk) for t in row.required_traits.all()],
                "excluded": [str(t.pk) for t in row.excluded_traits.all()],
                "ranks": [str(r.trait_id) for r in row.ranks.all()],
                "firstRequires": str(row.first_rank_requires_id or ""),
                "minimumStat": str(row.minimum_stat_id or ""),
                "minimum": str(row.minimum_value),
                "modifiers": [
                    {
                        "existing": str(m.pk),
                        "kind": "",
                        "target": "",
                        "amount": "1",
                        "mode": "improve",
                    }
                    for m in row.modifiers.all()
                ],
            }
        )
    return {
        "operation": "improve_weapon",
        "name": rule.name,
        "includeStash": rule.include_stash,
        "ratingGain": str(rule.rating_gain),
        "weaponGroups": groups,
        "improvements": options,
    }


def weapon_improvement_editor(request, outcome):
    from hashlib import sha256

    from django.db import transaction

    from n26.library.action_builder import build_improvements
    from n26.library.models import ImproveWeapon

    catalogue = (
        Weapon.objects.outside_campaign_packs()
        .selectable()
        .filter(pack__archived=False, pack__owner__isnull=True)
    )
    if request.method == "GET" and (key := request.GET.get("preview_weapon")):
        from n26.core.weapon_improvements import catalogue_preview

        try:
            weapon = catalogue.get(pk=key)
        except Weapon.DoesNotExist, ValidationError, ValueError:
            return JsonResponse(
                {"message": "Choose a library weapon.", "rows": []}, status=404
            ), None
        return JsonResponse(catalogue_preview(outcome.improve_weapon, weapon)), None

    saving = (
        request.method == "POST" and request.POST.get("act") == "weapon-improvements"
    )
    with transaction.atomic():
        rules = (
            ImproveWeapon.objects.select_for_update()
            if saving
            else ImproveWeapon.objects
        )
        rule = rules.get(pk=outcome.improve_weapon_id)
        groups, fixed_scopes = _weapon_group_fields(rule)
        current = _improvement_draft(rule, groups)
        version = sha256(
            json.dumps([current, fixed_scopes], sort_keys=True).encode()
        ).hexdigest()
        draft = current
        error = ""
        if saving:
            try:
                if request.POST.get("version") != version:
                    raise ValidationError(
                        "The improvements changed. Review them again."
                    )
                data = json.loads(request.POST.get("draft", ""))
                if not isinstance(data, dict):
                    raise ValidationError("Choose valid improvements.")
                draft = data
                data = {key: data.get(key) for key in current}
                if fixed_scopes and data["weaponGroups"] != groups:
                    draft["weaponGroups"] = groups
                    raise ValidationError(
                        "This editor cannot change the saved weapon restrictions."
                    )
                if data != current:
                    build_improvements(
                        rule.name,
                        data,
                        rule=rule,
                        keep_selectors=data["weaponGroups"] == current["weaponGroups"],
                    )
            except (ValueError, ValidationError, IntegrityError) as exc:
                error = (
                    exc.messages[0]
                    if isinstance(exc, ValidationError)
                    else "Choose valid improvements."
                )
            else:
                messages.success(request, "Saved weapon improvements.")
                return redirect("authoring-detail", kind="outcome", pk=outcome.pk), None
    return None, {
        **weapon_options(),
        "draft": json.dumps(draft),
        "catalogue": [
            {"value": str(w.pk), "label": w.authoring_label}
            for w in catalogue.only("name", "qualifier", "annotation")
        ],
        "version": version,
        "fixedScopes": fixed_scopes,
        "error": error,
    }


def outcome_choice_editor(request, outcome):
    from n26.library.authoring import set_fighter_choice_details

    saved = list(outcome.fighter_details.select_related("counter"))
    retained = {str(row.counter_id): row.counter for row in saved if row.counter_id}
    values = [str(row.counter_id) if row.counter_id else "condition" for row in saved]
    error = ""
    if request.method == "POST" and request.POST.get("act") == "fighter-details":
        try:
            submitted = json.loads(request.POST.get("details", ""))
            set_fighter_choice_details(
                outcome, fighter_detail_counters(submitted, retained)
            )
        except (ValueError, ValidationError) as refused:
            error = (
                refused.messages[0]
                if isinstance(refused, ValidationError)
                else "Choose valid fighter details."
            )
        else:
            messages.success(request, "Saved fighter details.")
            return redirect("authoring-detail", kind="outcome", pk=outcome.pk), None
    counters = _options(Counter)
    selectable = {c["value"] for c in counters}
    counters.extend(
        {"value": key, "label": str(row)}
        for key, row in retained.items()
        if key not in selectable
    )
    return None, {"values": values, "counters": counters, "error": error}


def _outcome_detail(row):
    if row.treat_model_id:
        return f"Treat another fighter’s {row.treat_model.slot_type} on a {row.treat_model.threshold}+"
    if row.change_fittings_id:
        return "Change fitted equipment"
    if row.improve_weapon_id:
        return "Improve every profile on one owned weapon"
    if row.modify_weapon_profile_id:
        return f"Modify one equipped profile · {row.modify_weapon_profile.get_duration_display()}"
    if row.model_check_id and row.model_check.pass_result_id:
        return f"Test {row.model_check.stat.full_name} and apply fighter changes on a pass or failure"
    if row.model_check_id:
        return f"Test {row.model_check.stat.full_name} and change the selected fighter’s {row.model_check.counter}"
    if row.roll_for_result_id:
        return str(row.roll_for_result)
    if row.record_action_id:
        return row.record_action.guidance or "Record action only"
    if row.generate_gang_tactic_id:
        return "Generate one Gang Tactic from the gang’s tables"
    if row.remove_selected_effects_id:
        effect = row.remove_selected_effects
        return (
            f"Remove selected {effect.slot_type} effects for {effect.unit_price}¢ each"
        )
    if row.augment_carried_item_id:
        return f"Advance a carried item in {row.augment_carried_item.slot_type}"
    if row.resolve_advancement_id:
        return f"Resolve the {row.resolve_advancement.slot} slot"
    details = []
    for member in row.apply_changes.changes.all():
        if member.contribute_trade_points_id:
            details.append(str(member.contribute_trade_points))
        elif member.give_gang_credits_id:
            details.append(str(member.give_gang_credits))
        elif member.counter_change_id:
            change = member.counter_change
            if change.mode == "set":
                details.append(f"Set {change.counter} to {change.amount}")
            elif change.mode == "add":
                details.append(f"Add {change.amount} to {change.counter}")
            else:
                details.append(f"Subtract {change.amount} from {change.counter}")
        else:
            details.append(f"Remove picks from {member.remove_picks.slot_type}")
    return "; ".join(details)


@staff_member_required
def gang_action_editor(request, editing=None):
    if not alliance_views.available(request):
        raise Http404
    from n26.library.gang_action_content import (
        GANG_DICE,
        builder_draft,
        builder_version,
        role_picks,
        roll_range,
        saved_roles,
    )

    version = ""
    draft = {}
    error = None
    if request.method == "POST":
        raw = request.POST.get("draft", "")
        version = request.POST.get("version", "")
        try:
            candidate = json.loads(raw)
        except ValueError, RecursionError:
            candidate = None
        if not isinstance(candidate, dict) or candidate.get("subject") != "gang":
            error = "Reload the gang action and try again."
        else:
            draft = {
                key: value
                for key, value in candidate.items()
                if isinstance(value, (str, int))
            }
            try:
                action = create_from_draft(raw, editing=editing, version=version)
            except ValidationError as exc:
                error = " ".join(exc.messages)
            except IntegrityError:
                error = "An action or outcome with that name already exists."
            else:
                messages.success(request, f"Saved {action.name}.")
                return redirect("authoring-detail", kind="action", pk=action.pk)
    elif editing or request.GET.get("copy"):
        try:
            if editing:
                version = builder_version(editing)
            source = editing or get_object_or_404(
                _available(Action, subject=Action.Subject.GANG),
                pk=request.GET["copy"],
            )
            draft = builder_draft(source)
        except (
            TypeError,
            ValueError,
            ValidationError,
            GangActionOptions.DoesNotExist,
        ) as exc:
            raise Http404 from exc
        if not editing:
            draft["name"] = f"Copy of {source.name}"

    def choices(options):
        return [{"value": key, "label": label} for key, label in options]

    roles = _options(Pickable, pk__in=role_picks())
    offered = {option["value"] for option in roles}
    for field, role in saved_roles(editing).items():
        if role and str(role.pk) not in offered:
            roles.append(
                {"value": str(role.pk), "label": role.authoring_label, "onlyFor": field}
            )

    return render(
        request,
        "authoring/gang_action.html",
        {
            "kind": "action",
            "editing": editing,
            "error": error,
            "builder": {
                "subject": "gang",
                "draft": draft,
                "version": version,
                "cancelUrl": (
                    reverse("authoring-detail", args=["action", editing.pk])
                    if editing
                    else reverse("authoring-leaf", args=["action"])
                ),
                "roles": roles,
                "timings": choices(
                    [
                        (Action.Timing.WRAP_UP, "Battle wrap-up"),
                        (Action.Timing.REWARDS, "Battle rewards"),
                        (
                            Action.Timing.BEFORE_POST_CYCLE_ACTIONS,
                            "Before post-cycle actions",
                        ),
                    ]
                ),
                "conditions": choices(GangActionOptions.Condition.choices),
                "targets": choices(GangActionOptions.Target.choices),
                "changes": choices(GangChange.Kind.choices),
                "rolls": [
                    {"value": dice, "label": dice.upper(), "low": low, "high": high}
                    for dice in GANG_DICE
                    for low, high in [roll_range(dice)]
                ],
            },
        },
    )


@staff_member_required
def new_action(request):
    if request.GET.get("subject") == Action.Subject.GANG:
        return gang_action_editor(request)
    error = None
    draft = request.POST.get("draft", "") if request.method == "POST" else ""
    if request.method == "POST":
        try:
            action = create_from_draft(draft)
        except (ValidationError, IntegrityError) as refused:
            error = (
                "; ".join(refused.messages)
                if isinstance(refused, ValidationError)
                else ("An action or outcome with that name already exists.")
            )
        else:
            messages.success(request, f"Created {action.name}.")
            if action.subject == Action.Subject.GANG:
                return redirect("authoring-detail", kind="action", pk=action.pk)
            return redirect("authoring-action-grant", pk=action.pk)
    preset_section = (
        Section.objects.in_default_pack()
        .selectable()
        .filter(name__iexact="Ranged weapons")
        .first()
    )
    preset_bearer = (
        ProfileType.objects.in_default_pack()
        .selectable()
        .filter(name="Fighter")
        .first()
    )
    return render(
        request,
        "authoring/action_builder.html",
        {
            "gang_actions_enabled": alliance_views.available(request),
            "kind": "action",
            "error": error,
            "builder": {
                "draft": draft,
                "counters": _options(Counter),
                "resultVerdicts": [
                    {"value": value, "label": label}
                    for value, label in RollResult.Verdict.choices
                    if value
                ],
                "boonSources": [
                    {"value": value, "label": label}
                    for value, label in RollResult.BoonSource.choices
                ],
                "boonTypes": [
                    {
                        "value": str(row.pk),
                        "label": f"{row.label_singular} ({row.campaign_type.name})",
                    }
                    for row in _available(
                        AssetType,
                        ownership=AssetType.Ownership.HOLDING,
                        campaign_type__archived=False,
                        campaign_type__staged=False,
                    ).select_related("campaign_type")
                ],
                "purchaseCollections": _options(Collection, prices_its_entries=True),
                "rankTables": [
                    {
                        "value": str(row.pk),
                        "label": str(row),
                        "counter": str(row.counter_id),
                    }
                    for row in RankTable.objects.outside_campaign_packs()
                    .unarchived()
                    .filter(
                        staged=False, pack__archived=False, pack__owner__isnull=True
                    )
                    .select_related("counter")
                ],
                "slotTypes": _options(SlotType),
                "medicalCare": _options(MedicalCare),
                "effectBundles": _options(Hidden),
                "injuryResults": _options(Pickable, slot_type__is_lasting_effect=True),
                "gangPicklists": _options(Picklist),
                "gangPicks": _options(Pickable, slot_type__is_lasting_effect=False),
                "postCycleActions": _options(Action, timing=Action.Timing.POST_CYCLE),
                "statuses": [
                    {"value": value, "label": label} for value, label in Status.choices
                ],
                **_profile_options(),
                "subtypes": _options(Subtype),
                "equippedRanged": {
                    "weaponSection": str(preset_section.pk),
                    "bearerType": str(preset_bearer.pk),
                }
                if preset_section and preset_bearer
                else None,
                "weaponSections": _options(Section),
                **weapon_options(),
                "modelTypes": _options(ProfileType),
                "effectTypes": _options(SlotType, is_lasting_effect=True),
                "slots": _options(Slot),
                "outcomes": [
                    {
                        "value": str(row.pk),
                        "label": row.name,
                        "detail": _outcome_detail(row),
                        "choosesFighter": row.chooses_fighter,
                    }
                    for row in Outcome.objects.outside_campaign_packs()
                    .unarchived()
                    .exclude(actions__action__subject=Action.Subject.GANG)
                    .filter(
                        staged=False, pack__archived=False, pack__owner__isnull=True
                    )
                    .select_related(
                        "treat_model__slot_type",
                        "modify_weapon_profile",
                        "model_check__stat",
                        "model_check__counter",
                        "augment_carried_item__slot_type",
                        "remove_selected_effects__slot_type",
                        "resolve_advancement__slot",
                        "apply_changes",
                        "roll_for_result",
                        "record_action",
                    )
                    .prefetch_related(
                        "apply_changes__changes__give_gang_credits",
                        "apply_changes__changes__contribute_trade_points__counter",
                        "apply_changes__changes__counter_change__counter",
                        "apply_changes__changes__remove_picks__slot_type",
                    )
                ],
            },
        },
    )


@staff_member_required
def grant_action(request, pk):
    action = get_object_or_404(
        Action.objects.outside_campaign_packs()
        .select_related("pack")
        .prefetch_related(
            "usable_by_profile_types", "usable_by_subtypes", "usable_by_profiles"
        ),
        pk=pk,
        subject=Action.Subject.FIGHTER,
    )
    error = None
    if request.method == "POST":
        try:
            if request.POST.get("act") == "use_limit":
                set_use_limit(action, request.POST.get("use_limit", ""))
            else:
                count = grant_to_profiles(action, request.POST.getlist("profiles"))
        except ValidationError as refused:
            error = "; ".join(refused.messages)
        else:
            if request.POST.get("act") == "use_limit":
                messages.success(request, f"Updated who may use {action.name}.")
                return redirect("authoring-action-grant", pk=action.pk)
            messages.success(
                request,
                f"Granted {action.name} to {count} model entr{'y' if count == 1 else 'ies'}.",
            )
            return redirect("authoring-detail", kind="action", pk=action.pk)
    profiles = list(
        Profile.objects.outside_campaign_packs()
        .unarchived()
        .select_related("gang_type", "profile_type", "built_ins", "pack")
        .prefetch_related("built_ins__members")
        .order_by("gang_type__name", "name")
    )
    rows = [
        {
            "pk": str(row.pk),
            "name": row.name,
            "gang": row.gang_type.name,
            "granted": bool(
                row.built_ins
                and any(
                    not member.archived and member.action_id == action.pk
                    for member in row.built_ins.members.all()
                )
            ),
        }
        for row in profiles
        if not cross_pack_refusal(row.pack, action)
    ]
    limits = [
        *(f"type:{row.pk}" for row in action.usable_by_profile_types.all()),
        *(f"subtype:{row.pk}" for row in action.usable_by_subtypes.all()),
        *(f"entry:{row.pk}" for row in action.usable_by_profiles.all()),
    ]
    limit_options = []
    for kind, model in (
        ("type", ProfileType),
        ("subtype", Subtype),
        ("entry", Profile),
    ):
        source = (
            model.objects.outside_campaign_packs().unarchived().select_related("pack")
        )
        if kind == "entry":
            source = source.select_related("gang_type", "profile_type")
        limit_options.extend(
            {
                "value": f"{kind}:{row.pk}",
                "label": f"{row} ({model._meta.verbose_name})",
            }
            for row in source
            if not cross_pack_refusal(action.pack, row)
        )
    current_limit = limits[0] if len(limits) == 1 else "any" if not limits else "custom"
    current_limit_unavailable = current_limit not in ("any", "custom") and all(
        option["value"] != current_limit for option in limit_options
    )
    if current_limit_unavailable:
        limit_options.append(
            {
                "value": current_limit,
                "label": "Current archived or unavailable limit — choose another",
            }
        )
    return render(
        request,
        "authoring/action_grant.html",
        {
            "kind": "action",
            "action": action,
            "is_archived": action.archived or action.pack.archived,
            "rows": rows,
            "grant_rows": {"rows": rows},
            "error": error,
            "current_limit": current_limit,
            "current_limit_unavailable": current_limit_unavailable,
            "limit_options": limit_options,
        },
    )
