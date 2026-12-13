"""Standard post-cycle fitting rule and Outrider archetype grant."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower

from n26.library import authoring
from n26.library.models import (
    Action,
    Category,
    Collection,
    CollectionEntry,
    Modifier,
    Pickable,
    ProfileType,
    Section,
    Wargear,
)

NAME = "Modify Mount"
# The House of Iron, p. 48. The collection can override these reference prices.
UPGRADES = {
    "Glys Injector": 20,
    "Gun Harness": 30,
    "Smoke Launcher": 20,
    "Wheel Scythes": 20,
}
UPGRADE_CATEGORY = "Mount upgrades"


def foundation_entries():
    return (
        CollectionEntry.objects.in_default_pack()
        .alias(upgrade_name=Lower("wargear__name"))
        .filter(
            upgrade_name__in=[name.lower() for name in UPGRADES],
            collection__name__iexact=UPGRADE_CATEGORY,
            collection__qualifier="",
            wargear__category__name__iexact=UPGRADE_CATEGORY,
            wargear__category__section__name__iexact="Wargear",
        )
    )


def _seed_upgrades(collection, parts):
    for name, price in UPGRADES.items():
        gear = Wargear.objects.in_default_pack().filter(name__iexact=name)
        item = (
            gear.filter(category=parts, qualifier__in=("", "Mount upgrade"))
            .order_by("archived", "qualifier", "pk")
            .first()
        )
        if item is None:
            item = authoring.create_wargear(
                name,
                price=price,
                category=parts,
                qualifier="Mount upgrade" if gear.filter(qualifier="").exists() else "",
            )
        elif item.archived:
            item.unarchive()
        entry = (
            collection.entries.filter(wargear=item).order_by("archived", "pk").first()
        )
        if entry is None:
            authoring.add_entry(
                collection, item, price_override=price if item.price != price else None
            )
        elif entry.archived:
            entry.unarchive()


def _find(model, name, **filters):
    return (
        model.objects.in_default_pack()
        .unarchived()
        .filter(name__iexact=name, **filters)
        .first()
    )


def _seed_record(model, name, **filters):
    """Restore a foundation in place so existing references keep their identity."""
    row = (
        model.objects.in_default_pack()
        .filter(name__iexact=name, **filters)
        .order_by("archived", "pk")
        .first()
    )
    if row and row.archived:
        row.unarchive()
    return row


def _carrier():
    return _find(
        Pickable,
        "Outrider",
        qualifier__in=("", "Orlock archetype"),
        slot_type__name__iexact="Gang Archetype",
    )


def foundation_grants():
    carrier = _carrier()
    if not carrier:
        return Modifier.objects.none()
    return carrier.modifiers.filter(
        adds_assignable__action__name=NAME,
        targets_miniature__reach="every_model",
        targets_miniature__is_profile_type__profile_types__name="Fighter",
    )


def _grant():
    carrier = _carrier()
    action = _find(Action, NAME, qualifier="")
    if (
        carrier
        and action
        and action.outcomes.filter(outcome__change_fittings__isnull=False).exists()
        and not foundation_grants().exists()
    ):
        fighter = _find(ProfileType, "Fighter")
        authoring.modifier(
            "Modify Mount for Outrider fighters",
            authoring.targets_every_model(authoring.is_profile_type(fighter)),
            authoring.ef_adds(action),
            attach_to=carrier,
        )


def grant_imported(created):
    if any(
        isinstance(item, Pickable) and item.name.casefold() == "outrider"
        for item in created
    ):
        _grant()


def check():
    action = _find(Action, NAME, qualifier="")
    outcome = (
        (
            action.outcomes.select_related("outcome__change_fittings")
            .filter(outcome__change_fittings__isnull=False)
            .first()
        )
        if action
        else None
    )
    if outcome is None:
        return 0, 2 + len(UPGRADES)
    rule = outcome.outcome.change_fittings
    listed = (
        foundation_entries()
        .unarchived()
        .filter(
            collection_id=rule.collection_id,
            collection__archived=False,
            wargear__category_id=rule.fitting_category_id,
            wargear__archived=False,
        )
        .values_list("wargear__name", flat=True)
    )
    count = len({name.casefold() for name in listed})
    return 1 + int(foundation_grants().exists()) + count, 2 + len(UPGRADES)


@transaction.atomic
def create():
    from n26.library.standard_content import _create_model_characteristics

    section = _seed_record(Section, "Wargear") or authoring.create_section("Wargear")
    parts = _seed_record(
        Category, UPGRADE_CATEGORY, section=section
    ) or authoring.create_category(section, UPGRADE_CATEGORY)
    collection = _seed_record(
        Collection, UPGRADE_CATEGORY, qualifier=""
    ) or authoring.create_collection(UPGRADE_CATEGORY)
    _seed_upgrades(collection, parts)
    hosts = _seed_record(
        Category, "Mounts", section=section
    ) or authoring.create_category(section, "Mounts")
    if not _seed_record(Action, NAME, qualifier=""):
        _create_model_characteristics()
        rule = authoring.change_fittings(NAME, hosts, parts, collection, 2)
        authoring.create_action(
            NAME,
            "post_cycle",
            requires_ended_cycle=True,
            outcomes=[authoring.create_outcome("Change mount upgrades", rule)],
        )
    if not check()[0]:
        raise ValidationError(
            "The existing Modify Mount action has a different outcome."
        )
    _grant()
