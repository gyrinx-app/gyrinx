"""Standard post-cycle fitting rule and Outrider archetype grant."""

from django.core.exceptions import ValidationError
from django.db import transaction

from n26.library import authoring
from n26.library.models import (
    Action,
    Category,
    Collection,
    Modifier,
    Pickable,
    ProfileType,
    Section,
)

NAME = "Modify Mount"


def _find(model, name, **filters):
    return (
        model.objects.in_default_pack()
        .unarchived()
        .filter(name__iexact=name, **filters)
        .first()
    )


def _carrier():
    return _find(
        Pickable, "Outrider", qualifier="", slot_type__name__iexact="Gang Archetype"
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
            action.outcomes.select_related("outcome__change_fittings__collection")
            .filter(outcome__change_fittings__isnull=False)
            .first()
        )
        if action
        else None
    )
    if outcome is None:
        return 0, 3
    collection = outcome.outcome.change_fittings.collection
    has_list = collection is not None and (
        collection.entries.unarchived().exists()
        or collection.selectors.unarchived().exists()
    )
    return 1 + int(foundation_grants().exists()) + int(has_list), 3


@transaction.atomic
def create():
    from n26.library.standard_content import _create_model_characteristics

    if not _find(Action, NAME, qualifier=""):
        _create_model_characteristics()
        section = _find(Section, "Wargear") or authoring.create_section("Wargear")
        hosts = _find(Category, "Mounts", section=section) or authoring.create_category(
            section, "Mounts"
        )
        parts = _find(
            Category, "Mount upgrades", section=section
        ) or authoring.create_category(section, "Mount upgrades")
        # Authors curate the list and its prices independently of stash eligibility.
        collection = _find(
            Collection, "Mount upgrades", qualifier=""
        ) or authoring.create_collection("Mount upgrades")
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
