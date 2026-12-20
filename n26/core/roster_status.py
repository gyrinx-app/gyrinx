"""Guard reviewed model changes and confirm a lost reply, including after removal."""

from collections import defaultdict
from dataclasses import dataclass
from uuid import UUID

from django.http import Http404

from n26.core.gang_sheet_changes import (
    Replayed,
    SheetChanged,
    locked_owner,
    review_signature,
)
from n26.core.models import Assignment, EquipReceipt, Miniature
from n26.core.operations import Refusal


@dataclass(frozen=True)
class ReviewedKit:
    contents: tuple
    stashable: bool


def reviewed_kit(miniature):
    """Read the same children and grants as refund_of in one query for this review."""
    dependants = defaultdict(list)
    roots = []
    assignments = {}
    rows = Assignment.objects.filter(
        gang_root_id=miniature.membership.gang_id
    ).values_list(
        "id",
        "miniature_id",
        "parent_id",
        "caused_by_id",
        "archived",
        "ledger_entry__paid",
        named=True,
    )
    for row in rows:
        assignments[row.id] = row
        if (
            row.miniature_id == miniature.pk
            and row.parent_id is None
            and not row.archived
        ):
            roots.append(row.id)
        if row.parent_id is not None:
            dependants[row.parent_id].append(row.id)
        if row.caused_by_id is not None:
            dependants[row.caused_by_id].append(row.id)

    contents = set()
    stashable = False
    for root in roots:
        paid = 0
        seen = set()
        pending = [root]
        while pending:
            key = pending.pop()
            if key in seen:
                continue
            seen.add(key)
            row = assignments[key]
            if not row.archived:
                contents.add(row)
                paid += row.ledger_entry__paid or 0
            pending.extend(dependants[key])
        stashable |= paid > 0
    return ReviewedKit(tuple(sorted(contents)), stashable)


def status_revision(gang, miniature, payees=None, *, kit=None):
    # A paid item can be exchanged for another of equal value.
    kit = kit or reviewed_kit(miniature)
    return review_signature(
        gang,
        "status" if payees is None else "ransom",
        miniature.pk,
        miniature.name,
        miniature.membership_id,
        miniature.status,
        miniature.status_revision,
        kit.contents,
        payees,
        gang.credits if payees is not None and not gang.credits_unlimited else None,
    )


def status_payload(data, model_id, kind):
    fields = (
        ("status", "kit") if kind == "mark-status" else ("outcome", "credits", "to")
    )
    payload = {
        "format": kind,
        "model": str(model_id),
        "values": {field: data.get(field, "") for field in fields},
    }
    if "sheet" in data:
        payload["revision"] = data.get("revision", "")
    return payload


def recalled_after_removal(request, model_id, kind):
    """A receipt can survive its model. Never reopen the removed model to edit."""
    from n26.core.views.permissions import _own_gang_or_404

    if request.method != "POST" or not request.POST.get("sheet"):
        return False
    try:
        key = UUID(request.POST.get("request_key", ""))
    except ValueError:
        return False
    gang = _own_gang_or_404(request, request.POST["sheet"])
    return EquipReceipt.objects.filter(
        actor=request.user,
        gang=gang,
        request_key=key,
        payload=status_payload(request.POST, model_id, kind),
        result__saved=True,
    ).exists()


def confirmation_receipt(request, gang, miniature, kind, payees=None):
    """Recall the command before inspecting today's roster under the gang lock."""
    locked_owner(gang, request.user)
    data = request.POST
    payload = status_payload(data, miniature.pk, kind)
    if "sheet" in data and data["sheet"] != str(gang.pk):
        raise Http404
    key = None
    if "request_key" in data or "sheet" in data:
        try:
            key = UUID(data.get("request_key", ""))
        except ValueError:
            raise Refusal("Open the confirmation again to save this change.") from None
        receipt = EquipReceipt.objects.filter(gang=gang, request_key=key).first()
        if receipt:
            if receipt.actor_id != request.user.pk or receipt.payload != payload:
                raise Refusal(
                    "This confirmation has already been used for a different change."
                )
            raise Replayed

    try:
        miniature.refresh_from_db(
            from_queryset=Miniature.objects.filter(
                membership__gang=gang, membership__archived=False
            ).select_related("membership")
        )
    except Miniature.DoesNotExist:
        raise SheetChanged(
            "This model has left the gang. Review the roster again."
        ) from None
    if "sheet" in data:
        current = status_revision(gang, miniature, payees(gang) if payees else None)
        if current != data.get("revision"):
            raise SheetChanged(
                "The roster or payment details have changed. Review the roster again."
            )
    return key, payload
