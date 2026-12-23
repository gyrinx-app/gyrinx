"""Count original lists and explicit fighter hires, including individual copies."""

from gyrinx.accounts.creation_counts import register_creation_source
from n23.core.models.action import ListAction, ListActionType
from n23.models import FighterCategoryChoices


def historical_creations():
    actions = ListAction.objects.filter(applied=True, user__isnull=False).order_by()
    # Manual and campaign copies also have a CREATE action, labelled
    # "Cloned from …". Only credit the original creation handler's action.
    originals = actions.filter(
        action_type=ListActionType.CREATE,
        description="List created",
        list__original_list__isnull=True,
    )
    for user, pk in originals.values_list("user_id", "list_id").iterator():
        yield user, "gangs_n23", pk
    hires = actions.filter(
        action_type=ListActionType.ADD_FIGHTER,
        list_fighter__content_fighter__is_stash=False,
    ).exclude(
        list_fighter__content_fighter__category__in=[
            FighterCategoryChoices.VEHICLE,
            FighterCategoryChoices.STASH,
        ]
    )
    for user, pk in hires.values_list("user_id", "list_fighter_id").iterator():
        yield user, "fighters_n23", pk


register_creation_source(historical_creations)
