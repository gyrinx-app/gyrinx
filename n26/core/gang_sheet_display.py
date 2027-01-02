"""One public roster projection for initial loads and subsequent sheet reads."""

import json
from dataclasses import asdict
from itertools import groupby
from operator import attrgetter

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.card_layout import arrange_sheet, ordered_cards
from n26.core.gang_sheet_changes import budget_revision, recovery_review
from n26.core.hire_display import figures_data
from n26.core.listing_display import artwork_node, swatch
from n26.core.model_card_display import choice_control, model_card_props
from n26.core.navigation import gang_switcher, switcher_props
from n26.core.people import person_link
from n26.core.render import CounterLine
from n26.core.rows import PartKind, visible_parts
from n26.core.status import Status
from n26.core.templatetags.action_menu import action_menu_props
from n26.core.templatetags.richtext import rich_text_nodes


def _writing(value):
    return {"written": bool(value), "content": rich_text_nodes(value)}


def member_props(member, *, yours, may_mark, sheet_url):
    if member.status == Status.LEFT:
        # Only correcting the original departure can restore this model.
        yours = may_mark = False
    dead = member.status == Status.DEAD
    key = "ransom" if member.status == Status.RANSOMED else "status"
    data = model_card_props(
        member,
        rename_href="",
        status_href=f"{sheet_url}?{key}={member.id}" if may_mark else "",
        mode="gang" if yours and not dead else "view",
    )
    data["stored"]["ratingReceipt"] = member.rating_breakdown.get("receipt")
    if member.owner_href:
        data["ownerLine"] = ""
    return {
        "card": data,
        "menu": action_menu_props(
            member.sheet_actions,
            f"More actions for {member.name}",
            trigger="inline-ellipsis",
            align="end",
        )
        if yours and member.sheet_actions
        else None,
        "ownerHref": member.owner_href,
        "ownedBy": member.owned_by,
        "editHref": reverse("n26-edit-fighter", args=[member.id]) if yours else "",
        "equipHref": reverse("n26-equip", args=[member.id])
        if yours and not dead and not member.equipment_fixed
        else "",
        "actions": list(member.action_names) if yours and not dead else [],
        "notes": _writing(member.notes),
        "lore": _writing(member.lore),
    }


def _choice(choice):
    return {
        "kind": "choice",
        "control": choice_control(choice),
        "holding": choice.holding_name,
        "value": choice.chosen if choice.is_resolved else "",
        "dismissed": choice.dismissed,
    }


def _part(part, assets_href):
    value = part.value
    match part.kind:
        case PartKind.CHOICE:
            return _choice(value)
        case PartKind.COUNTER:
            # Standing gang facts are readings. Only linked campaign counters have controls.
            if not isinstance(value, CounterLine):
                value = CounterLine(name=value.name, value=value.value)
            return {
                "kind": "counter",
                "value": value.value,
                "name": value.name,
                "href": value.href,
                "adjustHref": value.adjust_href,
                "back": value.back,
                "assignment": value.assignment_id,
                "tallied": value.tallied,
                "income": value.income_explanation if value.is_income else None,
            }
        case PartKind.ASSET_GROUP:
            return {
                "kind": "assets",
                "label": value.label,
                "href": assets_href if value.held else "",
                "names": [
                    {"name": name.name, "count": name.count, "text": name.text}
                    for name in value.names
                ],
            }
        case PartKind.ASSET:
            return {"kind": "asset", "name": value.name, "income": value.income}
        case PartKind.NAMES | PartKind.GEAR:
            return {
                "kind": "names",
                "lines": [
                    {
                        "text": line.name
                        + line.slot_mark
                        + line.tier_mark
                        + line.brought_mark
                        + line.count_mark,
                        "explanation": line.provenance.description
                        if line.provenance.annotated
                        else "",
                    }
                    for line in value
                ],
            }
    raise ValueError(f"Unsupported gang detail: {part.kind!r}")


def _rows(source, assets_href=""):
    return [
        {
            "label": row.label,
            "parts": [_part(part, assets_href) for part in visible_parts(row.parts)],
            "grouped": row.has_asset_groups,
        }
        for row in source.detail_rows
    ]


def _campaign(campaign, cycle, sequence):
    if not campaign:
        return None
    return {
        "name": campaign.name,
        "href": campaign.href,
        "cycle": asdict(cycle) if cycle else None,
        "rows": _rows(campaign, campaign.assets_href),
        "boons": [
            {
                "key": boon.key,
                "name": boon.name,
                "showLabels": len(boon.choices) > 1,
                "rows": _rows(boon),
                "effects": [
                    {"name": effect.name, "text": effect.text}
                    for effect in boon.effects
                ],
            }
            for boon in campaign.boons
        ],
        "sequence": sequence,
    }


def _activities(gang, sheet, square):
    if not square:
        return None
    recovery = (
        recovery_review(gang) if any(step.post for step in square.to_do) else None
    )
    return {
        "historyHref": square.history_href,
        "visit": asdict(square.visit) if square.visit else None,
        "founding": asdict(square.founding) if square.founding else None,
        "startFounding": square.start_founding
        if not sheet.visiting_trading_post
        else "",
        "steps": [asdict(step) for step in square.to_do],
        "recovery": recovery,
    }


def _stash_line(line):
    label = line.name + line.slot_mark + line.brought_mark + line.count_mark
    return {
        "id": line.id,
        "text": label,
        "rating": line.rating,
        "explanation": line.provenance.description if line.provenance.annotated else "",
        "menu": action_menu_props(
            line.menu,
            f"Actions for {label}",
            trigger="inline-chevron",
            align="end",
            min_width="10rem",
        )
        if line.menu
        else None,
    }


def _budget(gang, notice):
    if not notice:
        return None
    offered = notice.show_budget_options and notice.budget is not None
    remaining = notice.budget - gang.rating - gang.stash_rating if offered else None
    return {
        "title": notice.title,
        "lead": notice.lead,
        "variant": notice.variant,
        "amount": notice.budget if offered else None,
        "remaining": remaining,
        "revision": budget_revision(gang, json.loads(notice.dismiss_signature)),
        "useHref": reverse("n26-use-campaign-budget", args=[gang.pk])
        if remaining is not None and remaining >= 0
        else "",
        "customHref": reverse("n26-edit-gang", args=[gang.pk]) + "#starting-credits"
        if notice.show_budget_options
        else "",
        "dismissHref": reverse("n26-dismiss-campaign-budget", args=[gang.pk]),
        "signature": notice.dismiss_signature,
    }


def sheet_props(request, context):
    gang, sheet, yours = context["gang"], context["sheet"], context["yours"]
    at = reverse("n26-gang", args=[gang.pk])
    badges = {}
    owner = person_link(gang.owner, badges) if gang.owner else None
    if owner:
        owner["badge"] = badges.get(owner.get("badge"))
    sequence = next(iter(context["post_cycle_links"]), None)
    if sequence and sequence["visit_action"]:
        sequence = {**sequence, "visit_action": str(sequence["visit_action"])}
    menu = context["more_actions"]
    by_kind = attrgetter("kind")
    layout = arrange_sheet(gang, sheet, yours)
    context["roster_cards"] = ordered_cards(sheet, layout)
    return {
        "gangId": str(gang.pk),
        "layout": layout,
        "href": at,
        "readHref": reverse("n26-gang-sheet-data", args=[gang.pk]),
        "signInHref": reverse("account_login"),
        "viewer": str(request.user.pk) if request.user.is_authenticated else "",
        "csrfToken": get_token(request) if yours else "",
        "name": sheet.name,
        "alliance": context["alliance"],
        "colour": swatch(sheet.colour),
        "gangType": sheet.gang_type,
        "artwork": artwork_node(gang.gang_type.artwork),
        "owner": owner,
        "switcher": switcher_props(
            gang_switcher(request, gang, named=False, menu_label="Your other gangs"),
            hotkey="r",
        )
        if yours
        else None,
        "figures": figures_data(
            sheet,
            sheet.summary,
            trade_points_href=context["trade_points_href"],
            credits_href=context["credits_href"],
        ),
        "links": {
            "print": reverse("n26-print-setup", args=[gang.pk])
            if context["may_print"]
            else "",
            "edit": reverse("n26-edit-gang", args=[gang.pk]) if yours else "",
            "hire": reverse("n26-hire-fighter", args=[gang.pk]) if yours else "",
            "equip": reverse("n26-equip-gang", args=[gang.pk]) if yours else "",
            "notes": reverse("n26-gang-notes", args=[gang.pk]),
            "lore": reverse("n26-gang-lore", args=[gang.pk]),
            "tactics": reverse("n26-gang-tactics", args=[gang.pk])
            if context["tactics_notice"]
            else "",
            "credits": context["credits_href"] if yours else "",
            "trade": context["trade_points_href"],
        },
        "menu": action_menu_props(menu, "More actions", align="end") if menu else None,
        "details": _rows(sheet),
        "budget": _budget(gang, context["budget_notice"]),
        "tactics": context["tactics_notice"],
        "campaign": _campaign(
            sheet.campaign, context["campaign_current_cycle"], sequence
        ),
        "activities": _activities(gang, sheet, context["activities_square"]),
        "foundingBlocksVisit": context["founding_blocks_visit"],
        "credits": None if sheet.credits_unlimited else sheet.credits,
        "stashRating": sheet.stash_rating,
        "stash": [
            {"kind": kind.capitalize(), "lines": [_stash_line(line) for line in lines]}
            for kind, lines in groupby(sorted(sheet.stash, key=by_kind), by_kind)
        ],
        "members": [
            member_props(
                member, yours=yours, may_mark=context["may_mark"], sheet_url=at
            )
            for member in [*context["roster_cards"], *sheet.departed]
        ],
        "commands": {
            "clean": reverse("n26-clean-house", args=[gang.pk]),
            "stash": reverse("n26-equip-stash-command", args=[gang.pk])
            + "?display=sheet",
            "budget": reverse("n26-use-campaign-budget", args=[gang.pk]),
            "founding": reverse("n26-gang-founding-action", args=[gang.pk]),
        }
        if yours
        else None,
        "confirmation": context["sheet_confirmation"],
        "stashConfirmation": context["stash_confirmation"],
        "renameDialog": context.get("rename_dialog"),
    }
