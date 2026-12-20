"""Display the status and ransom confirmations on Fighter Edit."""

from django.urls import reverse

from n26.core.views.permissions import may_mark_status


def status_dialog_props(request, miniature):
    """Use the already resolved model and show only its requested confirmation."""
    from n26.core.views.gangs import _marking_for, _ransoming_for, _sheet_status

    key = str(miniature.pk)
    mark = request.GET.get("status") == key
    ransom = request.GET.get("ransom") == key
    gang = miniature.membership.gang
    if not (mark or ransom) or not may_mark_status(gang, request.user):
        return None

    if mark:
        return _sheet_status(gang, _marking_for(miniature), None, "edit")
    return _sheet_status(
        gang, None, _ransoming_for(gang, miniature), "edit"
    ) or ransom_recovery_props(gang, miniature, back="edit")


def ransom_recovery_props(gang, miniature, *, back):
    """A settled payment can outlive the response and the normal ransom dialog."""
    from n26.core.models import EquipReceipt
    from n26.core.views.gangs import Ransoming, _payees

    if not EquipReceipt.objects.filter(
        gang=gang,
        actor_id=gang.owner_id,
        payload__format="ransom",
        payload__model=str(miniature.pk),
    ).exists():
        return None
    data = confirmation_props(
        ransoming=Ransoming(miniature, _payees(gang), None), back=back
    )
    return {**data, "recoveryOnly": True} if data else None


def confirmation_props(*, marking=None, ransoming=None, back=""):
    confirmation = marking or ransoming
    if confirmation is None:
        return None
    miniature = confirmation.miniature
    key = str(miniature.pk)
    suffix = "?back=edit" if back == "edit" else ""
    if marking:
        return {
            "kind": "status",
            "action": reverse("n26-mark-fighter", args=[key]) + suffix,
            "title": f"Mark {miniature.name} as…",
            "lead": "A result added from a table sets this on its own. Use this to change it by hand.",
            "statuses": [
                {"value": value, "label": label, "description": detail}
                for value, label, detail, _ in marking.choices
            ],
            "current": marking.current,
            "kitDefault": ("lost" if marking.kit_lost_by_default else "stash")
            if marking.stashable
            else None,
        }

    if ransoming is None:
        return None
    lead = "D6 × 10 credits to the gang that captured them. Paid, they come back In Recovery."
    if ransoming.credits is not None:
        lead += f" The gang has {ransoming.credits}¢."
    return {
        "kind": "ransom",
        "action": reverse("n26-pay-ransom", args=[key]) + suffix,
        "title": f"Pay the ransom for {miniature.name}",
        "lead": lead,
        "amounts": list(ransoming.amounts),
        "payees": [
            {"value": value, "label": label} for value, label in ransoming.payees
        ],
    }
