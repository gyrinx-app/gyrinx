"""The guided staff pages for creating and granting fighter actions."""

import json

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from n26.library.action_builder import (
    create_from_draft,
    fighter_detail_counters,
    grant_to_profiles,
    set_use_limit,
)
from n26.library.forms import cross_pack_refusal
from n26.library.models import (
    Action,
    Counter,
    MedicalCare,
    Modifier,
    Outcome,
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


def _options(model, *conditions, **filters):
    return [
        {
            "value": str(row.pk),
            "label": getattr(row, "authoring_label", None) or str(row),
        }
        for row in model.objects.outside_campaign_packs()
        .unarchived()
        .filter(
            *conditions,
            staged=False,
            pack__archived=False,
            pack__owner__isnull=True,
            **filters,
        )
    ]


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
    if row.modify_weapon_profile_id:
        return f"Modify one equipped profile · {row.modify_weapon_profile.get_duration_display()}"
    if row.model_check_id:
        return f"Test {row.model_check.stat.full_name} and change the selected fighter’s {row.model_check.counter}"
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
def new_action(request):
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
            "kind": "action",
            "error": error,
            "builder": {
                "draft": draft,
                "counters": _options(Counter),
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
                "profiles": _options(Profile),
                "stats": _options(Stat),
                "subtypes": _options(Subtype),
                "equippedRanged": {
                    "weaponSection": str(preset_section.pk),
                    "bearerType": str(preset_bearer.pk),
                }
                if preset_section and preset_bearer
                else None,
                "weaponSections": _options(Section),
                "weaponTraits": _options(Trait),
                "weaponModifiers": _options(
                    Modifier,
                    Q(changes_stat__isnull=False)
                    | Q(adds_assignable__trait__isnull=False),
                    targets_attached_weapon__isnull=False,
                ),
                "modelTypes": _options(ProfileType),
                "effectTypes": _options(SlotType, is_lasting_effect=True),
                "slots": _options(Slot),
                "outcomes": [
                    {
                        "value": str(row.pk),
                        "label": row.name,
                        "detail": _outcome_detail(row),
                    }
                    for row in Outcome.objects.outside_campaign_packs()
                    .unarchived()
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
