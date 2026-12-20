"""Save a reviewed name or base rating and recognise a resubmitted dialog."""

from dataclasses import dataclass
from uuid import UUID

from django.http import Http404, JsonResponse

from n26.core.edit_revisions import edit_version
from n26.core.fighter_edit_commands import completed, model_receipts, refused
from n26.core.fighter_edit_versions import (
    save_fighter_details_version,
    stale_fighter_details,
)
from n26.core.gang_sheet_changes import locked_owner, review_signature
from n26.core.models import EquipReceipt, Miniature
from n26.core.operations import operation
from n26.core.views.permissions import _own_miniature_or_404


def detail_review(miniature, field, *, default_rating=None):
    """Bind the version to the actor and the actual values shown in the dialog."""
    values = [miniature.name]
    if field == "rating":
        entry = miniature.membership.ledger_entry
        if default_rating is None:
            default_rating = entry.rating_without_override
        values.extend([entry.rating_contribution, default_rating])
    return review_signature(
        miniature.gang,
        field,
        miniature.pk,
        miniature.membership_id,
        edit_version(miniature, "details"),
        *values,
    )


@dataclass(frozen=True)
class DetailChange:
    miniature: Miniature
    changed: bool
    previous_name: str
    revision: str
    request_key: str

    def response(self, request):
        if self.request_key:
            return completed(
                request, revision=self.revision, requestKey=self.request_key
            )
        return completed(request, revision=self.revision)


def _conflict(message):
    return JsonResponse(
        {"code": "detail_changed", "errors": {"__all__": [message]}}, status=409
    )


def _payload(data, pk, field):
    return {
        "format": "fighter-detail",
        "model": str(pk),
        "field": field,
        "value": data.get(field, ""),
        "remove": field == "rating" and data.get("act") == "remove-override",
        "review": data.get("review", ""),
    }


def _replay(request, receipt, payload):
    if receipt.actor_id != request.user.pk or receipt.payload != payload:
        return _conflict("This confirmation has already been used for another change.")
    return completed(
        request,
        revision=receipt.result["revision"],
        requestKey=request.POST["request_key"],
        replay=True,
    )


def recall_removed_detail(request, pk, field):
    """A confirmed dialog may be retried after the fighter has left the gang."""
    receipts, model_key, _ = model_receipts(
        request.user, pk, request.POST.get("request_key")
    )
    payload = _payload(request.POST, model_key, field)
    receipt = receipts.filter(payload=payload).first()
    if not receipt:
        raise Http404
    return _replay(request, receipt, payload)


class _Unchanged(Exception):
    """Skip settlement so a replay or stale request cannot touch the gang or stash."""

    def __init__(self, response):
        self.response = response


def change_detail(request, model, *, field, value, as_json):
    """Old forms and open editors still use the same write without a receipt."""
    data = request.POST
    keyed = as_json and ("request_key" in data or "review" in data)
    key = None
    payload = {}
    if keyed:
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            return refused("Open the dialog again before saving.")

    try:
        gang = model.gang
        with operation(gang, actor=request.user) as op:
            if key:
                locked_owner(gang, request.user)
                payload = _payload(data, model.pk, field)
                receipt = EquipReceipt.objects.filter(
                    gang=gang, request_key=key
                ).first()
                if receipt:
                    raise _Unchanged(_replay(request, receipt, payload))
            miniature = _own_miniature_or_404(request, model.pk)
            if miniature.membership.gang_id != gang.pk:
                raise Http404
            if key:
                if data.get("review") != detail_review(miniature, field):
                    if field == "rating":
                        current = miniature.membership.ledger_entry.rating_contribution
                        fact = f"The current base rating is {current}¢."
                    else:
                        fact = f"The saved name is “{miniature.name}”."
                    raise _Unchanged(_conflict(f"This model changed. {fact}"))
            elif conflict := stale_fighter_details(request, miniature, as_json=as_json):
                raise _Unchanged(conflict)

            was = miniature.name
            if field == "name":
                op.rename(miniature, value)
                changed = was != value
            else:
                changed = op.set_base_rating(miniature, value)
            revision = save_fighter_details_version(miniature)
            if key:
                op.record_equip_receipt(key, payload, {"revision": revision})
            return DetailChange(
                miniature, changed, was, revision, data["request_key"] if key else ""
            )
    except _Unchanged as unchanged:
        return unchanged.response
