"""One new alliance in the same campaign, at the arbitrator's discretion."""

from django.db import transaction

from n26 import flags
from n26.core import alliances
from n26.core.alliance_settlement import pending
from n26.core.models import Campaign, LedgerEvent
from n26.core.models.alliance import AllianceCommand, AlliancePermission
from n26.core.operations import Refusal, operation


def may_grant(membership, actor):
    return bool(
        membership
        and actor.is_authenticated
        and membership.campaign.owner_id == actor.pk
        and membership.campaign.status != Campaign.Status.POST_CAMPAIGN
        and flags.enabled(flags.ALLIANCES, actor)
    )


def _revision(gang, membership, previous):
    # A decision already granted survives a return to this campaign. A form
    # opened before leaving needs fresh confirmation on the new membership.
    return alliances._signature(
        "permission",
        gang.pk,
        gang.owner_id,
        membership.pk,
        membership.campaign_id,
        membership.campaign.owner_id,
        previous.pk,
        previous.ended,
        previous.end_batch,
    )


def preview(gang, actor):
    membership = alliances._membership(gang)
    if gang.archived or not may_grant(membership, actor):
        raise Refusal("Only the current campaign arbitrator can allow a new alliance.")
    previous = alliances._barrier(membership)
    granted = previous is not None and hasattr(previous, "permission")
    awaiting_settlement = previous is not None and pending(gang) is not None
    available = (
        previous
        and not granted
        and not awaiting_settlement
        and not alliances._active(gang)
    )
    return {
        "campaign": membership.campaign.name,
        "ally": previous.snapshot["ally"]["name"] if previous else "",
        "reason": previous.get_ended_display() if previous else "",
        "granted": granted,
        "awaitingSettlement": awaiting_settlement,
        "revision": _revision(gang, membership, previous) if available else "",
    }


@transaction.atomic
def grant(gang, actor, *, request_key, revision):
    membership = alliances._membership(gang)
    if not may_grant(membership, actor):
        raise Refusal("Only the current campaign arbitrator can allow a new alliance.")
    Campaign.objects.select_for_update(no_key=True).get(pk=membership.campaign_id)
    with operation(gang, actor=actor) as op:
        gang.refresh_from_db()
        current = alliances._membership(gang)
        if gang.archived or current != membership or not may_grant(current, actor):
            raise alliances.StaleAlliance("Check the gang’s current campaign first.")
        payload = {
            "intent": "grant",
            "campaign": str(current.campaign_id),
            "revision": revision,
        }
        if receipt := alliances._replay(gang, actor, request_key, payload):
            return receipt
        previous = alliances._barrier(current)
        if (
            not previous
            or hasattr(previous, "permission")
            or alliances._active(gang)
            or pending(gang)
            or revision != _revision(gang, current, previous)
        ):
            raise alliances.StaleAlliance(
                "Check this gang’s alliance before granting permission."
            )
        if LedgerEvent.objects.filter(gang=gang, request_key=request_key).exists():
            raise Refusal("This request was already used for a different decision.")
        AlliancePermission.objects.create(previous=previous, granted_by=actor)
        op.event(
            None,
            LedgerEvent.Kind.GRANTED,
            note="permission to form another alliance",
            request_key=request_key,
        )
        return AllianceCommand.objects.create(
            gang=gang,
            actor=actor,
            agreement=previous,
            batch=op.batch,
            request_key=request_key,
            payload=payload,
        )
