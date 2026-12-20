"""Seed Lead Ritual through the same roll table compiler as the action builder."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q

from n26.library import authoring, ritual_focus
from n26.library.models import (
    Action,
    Counter,
    Modifier,
    Outcome,
    Pickable,
    Picklist,
    Profile,
    SlotType,
    Subtype,
)
from n26.library.models.pack import ContentPack, get_default_pack
from n26.library.roll_tables import compile_table

KEY = "lead-ritual"
NAME = "Lead Ritual"
FAVOUR = "Chaos favour"
GODS = ("Blood God", "Plague Lord", "Dark Prince", "Architect of Fate")
# Values for 1, 2–5 and 6. Each characteristic gets its own D6.
CHARACTERISTICS = {
    "weapon_skill": (5, 4, 3),
    "strength": (3, 4, 5),
    "toughness": (4, 5, 6),
    "wounds": (1, 2, 3),
    "initiative": (2, 3, 4),
    "attacks": (1, 2, 3),
    "save": (6, 5, 4),
}


def _find(model, name, **filters):
    row = model.objects.in_default_pack().filter(name__iexact=name, **filters).first()
    if row and (row.archived or row.staged):
        raise ValidationError(f"Make {name} available before creating Lead Ritual.")
    return row


def _action():
    return Action.objects.in_default_pack().filter(foundation_key=KEY).first()


def _grants(action):
    return Modifier.objects.in_default_pack().filter(
        adds_assignable__action=action,
        targets_miniature__reach="every_model",
        targets_miniature__has_subtypes__subtypes__name="Leader",
        targets_miniature__has_subtypes__negate=False,
        targets_miniature__is_profile_type__profile_types__name="Fighter",
        targets_miniature__is_profile_type__negate=False,
    )


def foundation_modifiers():
    action = _action()
    return Q(pk__in=_grants(action).values("pk")) if action else Q(pk__in=())


def check():
    action = _action()
    if (
        not action
        or action.archived
        or action.staged
        or not action.requires_ended_cycle
        or not action.outcomes.filter(
            outcome__roll_for_result__results__replacement_profile__isnull=False
        ).exists()
    ):
        return 0, 3
    grants = _grants(action).selectable()
    return 1 + sum(
        bool(
            carrier
            and not carrier.staged
            and not carrier.archived
            and carrier.modifiers.filter(pk__in=grants).exists()
        )
        for carrier in ritual_focus._carriers()
    ), 3


def _favours():
    kind = _find(SlotType, FAVOUR) or authoring.create_slot_type(
        FAVOUR, allows_repeats=False
    )
    menu = _find(Picklist, FAVOUR) or authoring.create_picklist(FAVOUR, kind)
    if menu.slot_type_id != kind.pk:
        raise ValidationError(
            "The existing Chaos favour picklist uses a different slot type."
        )
    for name in GODS:
        pick = _find(Pickable, name, qualifier=FAVOUR) or authoring.create_pickable(
            name, kind, qualifier=FAVOUR
        )
        if not menu.members.filter(pickable=pick, archived=False).exists():
            authoring.add_picklist_member(menu, pick)
    return menu


def _table(profile, focus, xp, menu, variant, slot):
    from n26.library.action_builder import _choice

    stats = {
        cell.field_name: str(cell.stat_id)
        for cell in profile.statline_type.stats.select_related("stat")
    }
    if not CHARACTERISTICS.keys() <= stats.keys():
        raise ValidationError("Check the characteristics on the Chaos Spawn profile.")
    spec = {
        "dice": "2d6",
        "previous": str(focus.pk),
        "picklist": str(menu.pk),
        "modifiers": [
            {"label": "Won a battle this cycle", "amount": 1},
            {"label": "Gained Reputation this cycle", "amount": 1},
            {"label": "Lost a battle this cycle", "amount": -1},
            {"label": "Lost Reputation this cycle", "amount": -1},
            {"label": "Same god", "source": "same", "amount": 2},
            {"label": "Different god", "source": "different", "amount": -2},
        ],
        "results": [
            {
                "name": "Unworthy",
                "verdict": "failure",
                "bands": [
                    {"kind": "natural", "value": 2},
                    {"kind": "below", "value": 2},
                ],
                "gangEffect": "clear",
                "replacement": str(profile.pk),
                "statRolls": [
                    {
                        "stat": stats[field],
                        "values": [str(low), *([str(mid)] * 4), str(high)],
                    }
                    for field, (low, mid, high) in CHARACTERISTICS.items()
                ],
            },
            {"name": "No answer", "bands": [{"kind": "between", "value": 3, "end": 8}]},
            {
                "name": "Heeded",
                "verdict": "success",
                "bands": [{"kind": "above", "value": 9}],
                "gangEffect": "set",
                "changes": [
                    {
                        "kind": "counter",
                        "mode": "add",
                        "recipient": "participant",
                        "counter": str(xp.pk),
                        "dice": "d3",
                        "amount": 3,
                    }
                ],
            },
        ],
    }
    if variant and slot:
        spec.update(fixedMatch=True, matchWhen=str(variant.pk), matchSlot=str(slot.pk))
    return compile_table(spec, _choice)


@transaction.atomic
def create():
    from n26.library.standard_content import _create_progression_counters

    ContentPack.objects.select_for_update(no_key=True).get(pk=get_default_pack().pk)
    ritual_focus.create()
    cult, variant = ritual_focus._carriers()
    profile = _find(
        Profile,
        "Chaos Spawn",
        gang_type=cult,
        profile_type__name="Fighter",
        qualifier="",
    )
    if not profile:
        return
    if variant and (variant.staged or variant.archived):
        variant = None
    slot = _find(SlotType, "Chaos God") if variant else None
    leader = _find(Subtype, "Leader", qualifier="") or authoring.create_subtype(
        "Leader"
    )
    action = _action()
    if not action:
        if _find(Action, NAME, qualifier="") or _find(Outcome, NAME):
            raise ValidationError(
                "Review the existing Lead Ritual definition before installing this foundation."
            )
        _create_progression_counters()
        xp = _find(Counter, "XP")
        table = _table(profile, ritual_focus._action(), xp, _favours(), variant, slot)
        outcome = authoring.create_outcome(NAME, table)
        action = authoring.create_action(
            NAME, "post_cycle", outcomes=[outcome], requires_ended_cycle=True
        )
        authoring.revise(action, foundation_key=KEY)
    elif not check()[0]:
        raise ValidationError(
            "Review the existing Lead Ritual definition before adding grants."
        )
    if (
        variant
        and slot
        and not variant.modifiers.filter(pk__in=_grants(action)).exists()
    ):
        for member in action.outcomes.select_related("outcome__roll_for_result"):
            table = member.outcome.roll_for_result
            if table and not table.match_slot_type_id and table.gang_picklist_id:
                authoring.revise(
                    table, match_slot_type=slot, match_when=variant, fixed_match=True
                )
    for carrier in (cult, variant if slot else None):
        if (
            not carrier
            or carrier.staged
            or carrier.archived
            or carrier.modifiers.filter(pk__in=_grants(action)).exists()
        ):
            continue
        name = f"{NAME} for {carrier}"
        if _find(Modifier, name):
            raise ValidationError(f"Review the existing {name} grant.")
        authoring.modifier(
            name,
            authoring.targets_every_model(
                authoring.is_profile_type(profile.profile_type),
                authoring.has_subtypes(leader),
            ),
            authoring.ef_adds(action),
            attach_to=carrier,
        )
