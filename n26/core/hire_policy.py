"""Resolve restrictions from current role picks on the roster."""

from django.db.models import F

from n26.core.models import Assignment
from n26.core.status import Status
from n26.library.models import Action

POST_CYCLE_HOLD = "This model cannot take post-cycle actions in this role."


def recruitment_roles(gang):
    """Find picks assigned directly to a membership during recruitment."""
    return Assignment.objects.filter(
        gang_root=gang,
        archived=False,
        chosen_for__archived=False,
        # Profile defaults and equipment options can grant the same slot.
        chosen_for__materialised_from__isnull=True,
        chosen_for__materialised_for__isnull=True,
        chosen_for__caused_by_id=F("miniature__membership_id"),
        chosen_for__miniature_id=F("miniature_id"),
        chosen_for__slot_id=F("chosen_for_slot_id"),
        miniature__membership__archived=False,
    )


def fixed_equipment(gang):
    return (
        recruitment_roles(gang)
        .filter(pickable__hire_policy__prevent_equipment_changes=True)
        .values_list("miniature_id", flat=True)
    )


def equipment_is_fixed(fighter):
    """Read a page annotation, falling back for cards refreshed by another command."""
    value = getattr(fighter, "equipment_fixed", None)
    if value is None:
        return fixed_equipment(fighter.gang).filter(miniature_id=fighter.pk).exists()
    return value


def xp_restricted_ids(gang):
    roles = recruitment_roles(gang).filter(pickable__hire_policy__prevent_xp=True)
    return {str(pk) for pk in roles.values_list("miniature_id", flat=True)}


def restricted_actors(gang):
    return (
        recruitment_roles(gang)
        .filter(pickable__hire_policy__prevent_post_cycle_actions=True)
        .values_list("miniature_id", flat=True)
    )


def role_blocks_action(fighter, action):
    return fighter.status == Status.LEFT or (
        action.timing == Action.Timing.POST_CYCLE
        and restricted_actors(fighter.gang).filter(miniature_id=fighter.pk).exists()
    )
