"""The shared Alliance choice used by Territory boons and paid agreements."""

from django.core.exceptions import ValidationError
from django.db.models import Q

from n26.library import authoring
from n26.library.models import Pickable, Picklist, Slot, SlotType

ALLIANCE = "Alliance"
HOUSE = "Imperial House"
LEGACY_HOUSE = "The Imperial House"


def lock_alliance_pick(pick):
    """Serialize free selection with Foundations adopting an unused pick.

    Check assignments or terms in a separate query after acquiring the lock
    so the waiting transaction sees the other writer's committed changes.
    """
    if pick.slot_type.name == ALLIANCE:
        Pickable.objects.select_for_update(no_key=True).only("pk").get(pk=pick.pk)


def _one(model, name, *aliases):
    match = Q(name__iexact=name)
    for alias in aliases:
        match |= Q(name__iexact=alias)
    rows = list(model.objects.in_default_pack().filter(match)[:2])
    if len(rows) > 1 or (rows and (rows[0].archived or rows[0].staged)):
        raise ValidationError(f"Review the existing {name} in the library.")
    return rows[0] if rows else None


def _existing_house():
    """Territory boons may grant Collect Tithe through either spelling."""
    return _one(Pickable, HOUSE, LEGACY_HOUSE)


def house_for_progress():
    """Keep Foundations readable when setup needs staff to resolve a conflict."""
    try:
        return _existing_house()
    except ValidationError:
        return None


def slot_and_house():
    """Call while holding the default pack lock. Never replace a live pick."""
    slot = _one(Slot, ALLIANCE)
    house = _existing_house()
    kind = _one(SlotType, ALLIANCE)
    choices = _one(Picklist, "Alliances")
    if slot or house or kind or choices:
        if not (
            slot
            and house
            and kind
            and choices
            and slot.slot_type_id
            == house.slot_type_id
            == choices.slot_type_id
            == kind.pk
            and slot.picklist_id == choices.pk
            and slot.assigned_to == Slot.WillBeAssignedTo.GANG
            and not slot.hidden
            and slot.min_picks == 0
            and slot.max_picks == 1
            and choices.available_members().filter(pickable=house).exists()
        ):
            raise ValidationError(
                "Review the existing Alliance choices before adding the Imperial House."
            )
        return slot, house
    kind = authoring.create_slot_type(ALLIANCE, allows_repeats=False)
    house = authoring.create_pickable(HOUSE, kind)
    choices = authoring.create_picklist("Alliances", kind, members=[house])
    return authoring.create_slot(
        ALLIANCE, kind, choices, assigned_to="gang", min_picks=0, max_picks=1
    ), house
