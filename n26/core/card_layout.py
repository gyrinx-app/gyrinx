"""Arrange the gang sheet after game rules have determined the roster."""

import json

from django.urls import reverse

from n26.core import operations
from n26.core.gang_sheet_changes import (
    Replayed,
    Review,
    SheetChanged,
    locked_owner,
    review_signature,
)
from n26.core.operations import Refusal
from n26.core.render import roster
from n26.core.status import Status


def anchors(owners):
    """A purchase travels with its owner, including through chained purchases."""
    roots = {}
    for key in owners:
        current = key
        path = set()
        while owners[current] in owners and current not in path:
            path.add(current)
            current = owners[current]
        roots[key] = current
    return roots


def revision(gang, roots):
    return review_signature(
        gang, "cards", gang.card_layout.get("key"), sorted(roots.items())
    )


def arrange_sheet(gang, sheet, yours):
    # Dead models retain their separate section, even with a living owner.
    roots = anchors({card.id: card.owned_by_id for card in sheet.models})
    default = [key for key in roots if key == roots[key]]
    saved = gang.card_layout.get("order", [])
    order = list(dict.fromkeys([*(key for key in saved if key in default), *default]))
    position = {key: index for index, key in enumerate(order)}
    sheet.models.sort(
        key=lambda card: (position[roots[card.id]], card.id != roots[card.id])
    )
    return {
        "href": reverse("n26-arrange-cards", args=[gang.pk]) if yours else "",
        "revision": revision(gang, roots) if yours else "",
        "custom": bool(saved),
        "roots": roots,
        "order": order,
        "default": default,
    }


def checked_layout(data, roots):
    order = data.get("order") if isinstance(data, dict) else None
    if not isinstance(order, list) or not all(isinstance(key, str) for key in order):
        raise Refusal("Choose a valid card order.")
    if order and (len(order) != len(set(order)) or set(order) != set(roots.values())):
        raise Refusal("Include each model once, with its pets.")
    return {"order": order}


def save_layout(gang, actor, data):
    review = Review.submitted(data)
    raw = data.get("layout", "")
    digest = review_signature(gang, "save-cards", review.revision, raw)
    try:
        with operations.operation(gang, actor=actor) as op:
            locked_owner(gang, actor)
            if gang.card_layout.get("key") == str(review.key):
                if gang.card_layout.get("digest") == digest:
                    raise Replayed
                raise Refusal(
                    "This request has already been used for a different change."
                )
            roots = anchors(
                {
                    str(member.pk): str(member.owned_by.pk) if member.owned_by else ""
                    for member in roster(gang)
                    if member.status != Status.DEAD
                }
            )
            if review.revision != revision(gang, roots):
                raise SheetChanged(
                    "The roster has changed. Reload it before arranging cards."
                )
            try:
                layout = checked_layout(json.loads(raw), roots)
            except ValueError, RecursionError:
                raise Refusal("Choose a valid card order.") from None
            op.arrange_cards({**layout, "key": str(review.key), "digest": digest})
    except Replayed:
        return True
    return False
