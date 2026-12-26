"""Query-free display data and controls for a linked, stored model card."""

from dataclasses import asdict

from django.urls import reverse

from n26.core.model_preview import model_card_facts
from n26.core.rows import PartKind, visible_parts


def choice_control(choice):
    return {
        "key": choice.key,
        "label": choice.kind_label,
        "href": choice.href,
        "dismissHref": choice.dismiss_href,
        "restoreHref": choice.restore_href,
        "back": choice.back,
        "resolved": choice.is_resolved,
        "full": choice.is_full,
        "several": choice.takes_several,
        "followsStatus": choice.follows_status,
    }


def item_controls(source, projected, *, mode, gear=False):
    projected["key"] = source.id or source.name
    projected["actions"] = (
        owned_actions(source) if mode == "edit" or (mode == "gang" and not gear) else []
    )
    projected["tiers"] = (
        [choice_control(choice) for choice in source.choices if choice.is_tier_ladder]
        if mode == "edit"
        else []
    )
    for original, data in zip(
        source.other_choice_rows, projected["choices"], strict=True
    ):
        controls = [choice_control(part.value) for part in original.parts]
        if mode != "edit":
            for control in controls:
                control["href"] = ""
        data["controls"] = controls if mode != "view" else []


def owned_actions(source):
    """Match owned-actions' sale, ordinary actions and separated danger actions."""
    actions = [asdict(source.sell) | {"tone": "default"}] if source.sell else []
    actions.extend(asdict(action) for action in source.more if action.tone != "danger")
    for action in source.more:
        if action.tone == "danger":
            actions.append(
                asdict(action)
                | {"separatorBefore": bool(source.sell or len(source.more) > 1)}
            )
    return actions


def model_card_props(card, *, rename_href, status_href, mode="edit"):
    """Project linked card structures without resolving permissions or loading records."""
    data = model_card_body_props(card, mode=mode)
    data["stored"] = {
        "id": card.id,
        "renameHref": rename_href,
        "status": card.status,
        "statusLabel": card.status_label,
        "statusColour": card.status_colour,
        "statusHref": status_href,
        "imageHref": card.image_url,
        "modelCardsHref": card.model_cards_href,
        "injuryHref": card.injury_href if mode != "view" else "",
        "rankTitles": [
            rank.current_title
            for rank in card.rank_summaries
            if mode == "edit" and rank.value is not None and rank.current_title
        ],
        "foundingBudget": card.founding_budget,
        "tradePointsLeft": card.trade_points_left,
        "personalAction": card.personal_tp_action,
        "ratingOverride": card.rating_override,
    }
    if mode == "edit" and card.owned_by:
        data["stored"]["ownerLabel"] = data["ownerLine"]
        data["ownerLine"] = ""
    return data


def model_card_body_props(card, *, mode="edit"):
    """Project the card body and the action links prepared by its view."""
    data = model_card_facts(card)
    for original, row in zip(card.detail_rows, data["details"], strict=True):
        row["key"] = original.label + (
            ":" + original.separation.key if original.separation else ""
        )
        row["editHref"] = original.edit_href if mode == "edit" else ""
        for source, projected in zip(
            visible_parts(original.parts), row["parts"], strict=True
        ):
            if source.kind == PartKind.COUNTER and mode != "view":
                counter = source.value
                projected["key"] = counter.assignment_id or counter.name
                projected["control"] = {
                    "name": counter.name,
                    "href": counter.href,
                    "back": counter.back,
                    "tallied": counter.tallied,
                    "assignment": counter.assignment_id,
                }
            elif source.kind == PartKind.CHOICE:
                projected["key"] = source.value.key
                if mode != "view":
                    projected["control"] = choice_control(source.value)
                    if (
                        source.value.follows_status
                        and source.value.href
                        and projected["prompt"] == "Choose"
                    ):
                        projected["prompt"] = "Resolve"
            elif source.kind == PartKind.GEAR:
                for line, projected_line in zip(
                    source.value, projected["lines"], strict=True
                ):
                    if mode != "edit":
                        projected_line["sourceName"] = line.name
                    item_controls(line, projected_line, mode=mode, gear=True)
    for original, weapon in zip(card.weapons, data["weapons"], strict=True):
        item_controls(original, weapon, mode=mode)
        weapon["accessorise"] = (
            asdict(original.accessorise)
            if original.accessorise and mode != "view"
            else None
        )
        for source, profile in zip(
            original.named_profiles, weapon["profiles"], strict=True
        ):
            profile["key"] = source.id or source.name
            profile["actions"] = owned_actions(source) if mode != "view" else []
        for source, accessory in zip(
            original.accessories, weapon["accessories"], strict=True
        ):
            item_controls(source, accessory, mode=mode)
    return data


def model_management_links(
    model_id,
    gang_href,
    *,
    mark_href,
    ransom_href,
    may_clone,
    may_refund,
    may_leave=True,
):
    """Owner links open the existing editor or confirmation before any change."""
    menu = []
    if mark_href:
        if ransom_href:
            menu.append({"label": "Pay ransom…", "href": ransom_href})
        menu.append({"label": "Mark as…", "href": mark_href})
    if may_clone:
        menu.append(
            {
                "label": "Clone model",
                "href": reverse("n26-clone-fighter", args=[model_id]),
            }
        )
    if not may_leave:
        return tuple(menu)
    if may_refund:
        menu.append({"label": "Refund", "href": f"{gang_href}?refund={model_id}"})
    menu.append(
        {
            "label": "Delete",
            "href": f"{gang_href}?delete={model_id}",
            "tone": "danger",
        }
    )

    return tuple(menu)
