"""Match command retries with events while the campaign is locked."""

import hashlib
import json
from uuid import UUID

from django.http import Http404, JsonResponse

from n26.core.operations import Refusal
from n26.core.views.permissions import _campaign_form_json


class CampaignConflict(Refusal):
    """The original confirmation no longer describes this action."""


def command_key(request):
    raw = request.POST.get("request_key", "")
    if not raw and not _campaign_form_json(request):
        return None
    try:
        return UUID(raw)
    except ValueError:
        raise Refusal("Reload the page before saving this change.") from None


def fingerprint(*parts):
    return hashlib.sha256(json.dumps(parts, default=str).encode()).hexdigest()


def with_alliance_losses(revision, membership_ids, *, holding=None):
    """Only extend the revision for agreements this confirmation would end."""
    from n26.core.models import AllianceAgreement

    agreements = AllianceAgreement.objects.filter(
        membership_id__in=membership_ids, ended=""
    )
    if holding is not None:
        agreements = agreements.filter(
            appointment=holding, ownership_revision=holding.ownership_revision
        )
    return with_agreement_ids(revision, agreements.values_list("pk", flat=True))


def with_agreement_ids(revision, agreement_ids):
    keys = sorted(agreement_ids)
    return f"{revision}:{fingerprint(keys)}" if keys else revision


def check_owner(op):
    if op.campaign.archived or op.campaign.owner_id != op.actor.pk:
        raise Http404


def replayed(op, key, digest):
    """Check before looking up a row the first submit may already have removed.

    A single action can emit several events. Only the event recording the
    command has its digest. All the events share the same campaign batch.
    """
    if key is None:
        return False
    op.batch = key
    previous = list(
        op.campaign.events.filter(batch=key)
        .order_by()
        .values_list("actor_id", "command_digest")
    )
    if not previous:
        return False
    if (op.actor.pk, digest) not in previous:
        raise CampaignConflict(
            "This request has already been used. Check the latest details before trying again."
        )
    return True


def problem(error, *, field="__all__"):
    return JsonResponse(
        {"errors": {field: [error.public_message]}},
        status=409 if isinstance(error, CampaignConflict) else 422,
    )
