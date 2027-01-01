"""Arrange the gang sheet after game rules have determined the roster."""

import json

from django.urls import reverse

from n26.core import operations
from n26.core.casualties import (
    before_bottom_pins,
    casualty_group,
    collect_cards,
    default_group,
    save_returns,
)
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


def card_roots(owners, dead):
    """Dead pets have their own cards. Living pets still follow their owner."""
    return anchors({key: "" if key in dead else owner for key, owner in owners.items()})


def revision(gang, roots, dead):
    return review_signature(
        gang,
        "cards",
        gang.card_layout.get("key"),
        gang.card_layout.get("group_version"),
        sorted(roots.items()),
        sorted(dead),
    )


PANELS = ["stash", "actions", "campaign"]


def current_layout(saved, default, dead):
    """Retire missing IDs and keep arrivals ahead of the bottom pins."""
    available = set(default)
    order = [key for key in saved.get("order", []) if key in available]
    existing = set(order)
    groups = []
    for group in saved.get("groups", []):
        ids = [key for key in group["ids"] if key in existing]
        if ids:
            groups.append({**group, "ids": ids})
    pins = {key: pin for key, pin in saved.get("pins", {}).items() if key in existing}
    index = before_bottom_pins(order, groups, pins)
    arrivals = [key for key in default if key not in existing]
    order[index:index] = [key for key in arrivals if key not in dead]
    layout = {
        "order": order,
        "groups": groups,
        "pins": pins,
        "hidden": [key for key in saved.get("hidden", []) if key in existing],
        "panels": saved.get("panels", PANELS),
    }

    collect_cards(
        layout,
        [key for key in arrivals if key in dead],
        saved.get("empty_casualties", {}),
    )
    return layout


def group_settings(groups):
    """Ignore card order, pins and visibility when comparing group definitions."""
    return {
        frozenset(group["ids"]): (group["name"], group["colour"], group["outline"])
        for group in groups
    }


def arrange_sheet(gang, sheet, yours):
    dead = {card.id for card in sheet.dead}
    roots = card_roots(
        {card.id: card.owned_by_id for card in [*sheet.models, *sheet.dead]}, dead
    )
    default = [key for key, root in roots.items() if key == root]
    layout = current_layout(gang.card_layout, default, dead)
    masked = set(layout["hidden"])
    for group in layout["groups"]:
        if group["hidden"]:
            masked.update(group["ids"])
    group = casualty_group(layout["groups"])
    visible = [key for key in group["ids"] if key not in masked] if group else []
    return {
        **layout,
        "deadStart": visible[0] if visible else "",
        "deadLabel": group["name"] if group else "",
        "defaultGroups": [default_group([card.id for card in sheet.dead])]
        if dead
        else [],
        "groupVersion": gang.card_layout.get("group_version", 0),
        "href": reverse("n26-arrange-cards", args=[gang.pk]) if yours else "",
        "revision": revision(gang, roots, dead) if yours else "",
        "previewHref": reverse("n26-card-departures", args=[gang.pk]) if yours else "",
        "custom": bool(gang.card_layout.get("order")),
        "roots": roots,
        "default": default,
        "masked": sorted(key for key, root in roots.items() if root in masked),
    }


def ordered_cards(sheet, layout):
    """Use the same display order for the initial HTML and the interactive roster."""
    roots = layout["roots"]
    position = {key: index for index, key in enumerate(layout["order"])}
    return sorted(
        [*sheet.models, *sheet.dead],
        key=lambda card: (position[roots[card.id]], card.id != roots[card.id]),
    )


def checked_layout(data, roots, dead):
    from n26.core.colours import GANG_COLOURS

    order = data.get("order") if isinstance(data, dict) else None
    if not isinstance(order, list) or not all(isinstance(key, str) for key in order):
        raise Refusal("Choose a valid card order.")
    if order and (len(order) != len(set(order)) or set(order) != set(roots.values())):
        raise Refusal("Include each model once, with its pets.")

    def subset(ids, available):
        return (
            isinstance(ids, list)
            and all(isinstance(key, str) and key in available for key in ids)
            and len(ids) == len(set(ids))
        )

    panels = data.get("panels", PANELS)
    if not subset(panels, PANELS) or len(panels) != len(PANELS):
        raise Refusal("Include each gang panel once.")
    pins = data.get("pins", {})
    hidden = data.get("hidden", [])
    if (
        not isinstance(pins, dict)
        or any(
            key not in order or pin not in ("top", "bottom")
            for key, pin in pins.items()
        )
        or not subset(hidden, order)
    ):
        raise Refusal("Choose cards on this roster to pin or hide.")
    groups = data.get("groups", [])
    if not isinstance(groups, list):
        raise Refusal("Check your card groups.")
    available = set(order)
    seen_casualties = False
    for group in groups:
        if (
            not isinstance(group, dict)
            or set(group) - {"casualties"}
            != {"ids", "name", "colour", "outline", "hidden", "pin"}
            or not isinstance(group["name"], str)
            or not 1 <= len(group["name"].strip()) <= 60
            or group["colour"] not in ("", *GANG_COLOURS)
            or group["pin"] not in ("", "top", "bottom")
            or not isinstance(group["outline"], bool)
            or not isinstance(group["hidden"], bool)
            or not group["ids"]
            or not subset(group["ids"], available)
        ):
            raise Refusal("Check the group name, colour and selected models.")
        ids = group["ids"]
        if "casualties" in group:
            if (
                seen_casualties
                or group["casualties"] is not True
                or not set(ids) <= dead
            ):
                raise Refusal("Only dead or destroyed models can join this group.")
            seen_casualties = True
        start = order.index(ids[0])
        if order[start : start + len(ids)] != ids:
            raise Refusal("Keep cards in each group together.")
        available.difference_update(ids)
        group["name"] = group["name"].strip()
    return {
        "order": order,
        "groups": groups,
        "hidden": hidden,
        "pins": pins,
        "panels": panels,
    }


def save_layout(gang, actor, data):
    review = Review.submitted(data)
    raw = data.get("layout", "")
    from n26.core.card_departures import apply_selection, removal_choices
    from n26.core.models import ModelChoiceReceipt

    choices = removal_choices(data)
    confirmation = data.get("confirmation", "")
    digest = review_signature(
        gang, "save-cards", review.revision, raw, choices, confirmation
    )
    receipt = {"action": "card-departures", "digest": digest}
    try:
        with operations.operation(gang, actor=actor) as op:
            locked_owner(gang, actor)
            if choices:
                previous = ModelChoiceReceipt.objects.filter(
                    gang=gang, request_key=review.key
                ).first()
                if previous:
                    if previous.actor_id == actor.pk and previous.payload == receipt:
                        raise Replayed
                    raise Refusal(
                        "This request has already been used for a different change."
                    )
            if gang.card_layout.get("key") == str(review.key):
                if gang.card_layout.get("digest") == digest:
                    raise Replayed
                raise Refusal(
                    "This request has already been used for a different change."
                )
            members = roster(gang)
            dead = {
                str(member.pk) for member in members if member.status == Status.DEAD
            }
            roots = card_roots(
                {
                    str(member.pk): str(member.owned_by.pk) if member.owned_by else ""
                    for member in members
                },
                dead,
            )
            if review.revision != revision(gang, roots, dead):
                raise SheetChanged(
                    "The roster has changed. Reload it before arranging cards."
                )
            try:
                submitted = json.loads(raw)
                layout = checked_layout(submitted, roots, dead)
            except ValueError, RecursionError:
                raise Refusal("Choose a valid card order.") from None
            if choices:
                apply_selection(op, gang, members, choices, confirmation)
                op.record_model_choice_receipt(
                    review.key, receipt, {"outcome": "saved"}
                )
            # Compare only surviving cards so an unrelated save after a
            # departure does not reset a reader's choice to hide groups.
            default = list(dict.fromkeys(roots.values()))
            previous = current_layout(gang.card_layout, default, dead)
            if layout["order"]:
                saved = {} if submitted.get("reset") is True else gang.card_layout
                save_returns(layout, saved, default, dead)
                if saved and not casualty_group(layout["groups"]):
                    if old := casualty_group(previous["groups"]):
                        layout["empty_casualties"] = {
                            k: v for k, v in old.items() if k != "ids"
                        }
                    elif "empty_casualties" in gang.card_layout:
                        layout["empty_casualties"] = gang.card_layout[
                            "empty_casualties"
                        ]
            version = gang.card_layout.get("group_version", 0)
            if group_settings(layout["groups"]) != group_settings(previous["groups"]):
                version += 1
            op.arrange_cards(
                {
                    **layout,
                    "group_version": version,
                    "key": str(review.key),
                    "digest": digest,
                }
            )
    except Replayed:
        return True
    return False
