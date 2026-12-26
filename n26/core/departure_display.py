"""A single review of the purchase, models and equipment leaving the roster."""

import json
from hashlib import sha256
from urllib.parse import urlencode
from uuid import uuid4

from django.core.signing import Signer
from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.departure import departure_for
from n26.core.models import Assignment
from n26.core.operations import Refusal
from n26.core.owned import is_possession
from n26.core.owned_actions import refund_words, refunded_credits


def signer(actor, model):
    return Signer(salt=f"n26.departure:{actor.pk}:{model}")


def _revision(departure, review):
    """Bind the choice to this purchase even when a replacement has the same price."""
    rows = []
    for held in departure.covered:
        entry = getattr(held, "ledger_entry", None)
        rows.append(
            (
                held.pk,
                held.modified,
                held.parent_id,
                held.caused_by_id,
                held.miniature_id,
                [
                    (field, ident)
                    for field in held.ASSIGNABLE_FIELDS
                    if (ident := getattr(held, f"{field}_id")) is not None
                ],
                (entry.paid, entry.trade_points) if entry else None,
            )
        )
    facts = [
        review,
        rows,
        sorted(departure.after_stash),
        sorted(a.pk for a in departure.stashable),
    ]
    return sha256(json.dumps(facts, default=str, sort_keys=True).encode()).hexdigest()


def review_for(miniature, kind, departure, *, loaded=None):
    gang = miniature.gang
    if kind == "refund" and gang.credits_unlimited and not departure.refund[1]:
        kind = "delete"

    anchor = departure.anchor.pk
    linked = anchor != miniature.membership_id
    keep = {item.pk for item in departure.stashable}
    roots = {item.pk for item in departure.roots if item.pk != anchor or linked}
    items = (
        Assignment.with_assignables(Assignment.objects.filter(pk__in=roots))
        if loaded is None
        else [loaded[key] for key in roots]
    )
    gear, fixed, retained = [], [], []
    purchase = ""
    for held in items:
        if held.pk == anchor:
            purchase = str(held.assignable)
        elif held.pk in keep:
            gear.append(str(held.assignable))
        elif is_possession(held.assignable):
            (fixed if held.pk in departure.after_stash else retained).append(
                str(held.assignable)
            )

    def returned(amount):
        paid, points = amount
        if kind == "refund" and (refunded_credits(gang, paid) or points):
            return refund_words(gang, paid, points)
        return ""

    models = sorted(
        departure.models, key=lambda model: (model.pk != miniature.pk, model.pk)
    )
    review = {
        "name": miniature.name,
        "kind": kind,
        "purchase": purchase,
        "models": [model.name for model in models],
        "leaving": [
            model.name
            for model in models
            if model.membership_id in departure.after_stash
        ],
        "staying": [
            model.name
            for model in models
            if model.membership_id not in departure.after_stash
        ],
        "gear": sorted(gear),
        "fixed": sorted(fixed),
        "retained": sorted(retained),
        "full": returned(departure.refund),
        "partial": returned(departure.stash_refund),
    }
    return review, _revision(departure, review)


def offer_for(actor, miniature, review, revision):
    key = signer(actor, miniature.pk).sign_object(
        {
            "gang": str(miniature.gang.pk),
            "kind": review["kind"],
            "revision": revision,
            "id": str(uuid4()),
        }
    )
    return {**review, "requestKey": key}


def departure_props(request, gang, pk, *, offer=None, reason=""):
    return {
        "commandHref": reverse("n26-model-departure-command", args=[pk]),
        "sheetHref": reverse("n26-gang", args=[gang.pk]),
        "csrfToken": get_token(request),
        "signInHref": reverse("account_login")
        + "?"
        + urlencode({"next": request.get_full_path()}),
        "recoveryKey": f"departure:{request.user.pk}:{gang.pk}:{pk}",
        "offer": offer,
        "reason": reason,
    }


def confirmation(request, miniature, kind):
    """The sheet also needs its native form while the React bundle loads."""
    gang = miniature.gang
    try:
        departure = departure_for(miniature)
    except Refusal as refusal:
        return {
            "workflow": departure_props(
                request, gang, miniature.pk, reason=refusal.public_message
            )
        }
    review, revision = review_for(miniature, kind, departure)
    offer = offer_for(request.user, miniature, review, revision)
    if review["kind"] == "delete":
        stash_label = "Stash their kit, then delete"
    elif review["partial"]:
        stash_label = f"Stash kit, refund {review['partial']}"
    else:
        stash_label = "Stash their kit, then refund"
    return {
        "workflow": departure_props(request, gang, miniature.pk, offer=offer),
        "kind": review["kind"],
        "miniature": miniature,
        "purchase": review["purchase"],
        "models": ", ".join(review["models"]),
        "full_returned": refund_words(gang, *departure.refund),
        "stash_label": stash_label,
        "stashable": bool(departure.stashable),
    }


def editor_departure(request, miniature):
    kind = request.GET.get("departure")
    if kind in ("delete", "refund"):
        return confirmation(request, miniature, kind)["workflow"]
    return None
