"""Confirm-action props for the smaller authoring removal pages.

Each builder keeps the copy, POST target and cancel destination of the
Cotton confirmation it replaces. Django still owns the write.
"""

from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse

TEMPLATE = "authoring/confirm_action.html"


def removal_page(request, *, head_title, page):
    return render(
        request,
        TEMPLATE,
        {"page": page, "head_title": head_title},
    )


def _blank():
    return {
        "facts": [],
        "checkbox": None,
        "hidden": [],
        "notes": [],
        "sections": [],
        "empty": "",
        "bullets": [],
        "choice": None,
        "errors": [],
    }


def _alert(tone, title, body):
    return {"tone": tone, "title": title, "body": body, "aside": None}


def _crumb(label, href=""):
    crumb = {"label": label}
    if href:
        crumb["href"] = href
    return crumb


def _page(
    request, *, title, lead, action, submit_label, cancel_url, breadcrumbs, alerts
):
    return {
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "submitVariant": "danger",
        "cancelUrl": cancel_url,
        "cancelLabel": "Cancel",
        "breadcrumbs": breadcrumbs,
        "alerts": alerts,
        **_blank(),
    }


def _trail(parent, parent_url, here):
    return [
        _crumb("Content management", reverse("authoring-index")),
        _crumb(str(parent), parent_url),
        _crumb(here),
    ]


def fighter_group_line_remove_page(request, *, line, back):
    return _page(
        request,
        title=f"Remove {line} from {line.group}?",
        lead=(
            "This changes the group for future hires. Fighters already "
            "recruited keep their equipment."
        ),
        action=reverse("authoring-fighter-group-line-remove", args=[line.pk]),
        submit_label="Remove from group",
        cancel_url=back,
        breadcrumbs=_trail(line.group, back, "Remove from group"),
        alerts=[],
    )


def picklist_member_remove_page(request, *, member, label, picklist, back):
    return _page(
        request,
        title=f"Stop offering {label}?",
        lead=(
            f"{picklist} will no longer offer it. The pickable itself stays in "
            "the library, and on every other picklist that offers it."
        ),
        action=reverse("authoring-picklist-member-remove", args=[member.pk]),
        submit_label="Stop offering it",
        cancel_url=back,
        breadcrumbs=_trail(picklist, back, "Stop offering"),
        alerts=[
            _alert(
                "info",
                "Nothing already chosen changes",
                (
                    "Anyone who has picked it keeps it. This changes what the "
                    "next player is offered."
                ),
            )
        ],
    )


def asset_table_entry_remove_page(request, *, entry, label, table, back):
    return _page(
        request,
        title=f"Take {label} off {table}?",
        lead=(
            f"A roll on {table} will no longer land on it. The asset itself "
            "stays in the library, and on every other table that lists it."
        ),
        action=reverse("authoring-asset-table-entry-remove", args=[entry.pk]),
        submit_label="Take it off",
        cancel_url=back,
        breadcrumbs=_trail(table, back, "Take off"),
        alerts=[
            _alert(
                "info",
                "Nothing already rolled changes",
                (
                    "A campaign that rolled this asset keeps it. This changes "
                    "what the next roll can land on."
                ),
            )
        ],
    )


def option_set_remove_page(request, *, group, label, carrier, options, back):
    page = _page(
        request,
        title="Stop offering these options?",
        lead=f"{carrier} will stop offering the {label} pick when it is acquired.",
        action=reverse("authoring-option-set-remove", args=[group.pk]),
        submit_label="Remove the set",
        cancel_url=back,
        breadcrumbs=_trail(carrier, back, "Remove"),
        alerts=[
            _alert(
                "info",
                "Nothing already hired changes",
                (
                    "Anyone who already picked one keeps what they took. This "
                    "changes what the next hire is offered."
                ),
            )
        ],
    )
    if options:
        page["sections"] = [
            {
                "title": "These options go with it",
                "note": (
                    "The set is what makes them alternatives to each other, so "
                    "they are withdrawn with it. Everything they name — the "
                    "weapons, the wargear — stays in the library."
                ),
                "lines": [
                    {"label": option, "value": "", "muted": False} for option in options
                ],
            }
        ]
    else:
        page["alerts"].append(
            _alert(
                "info",
                "This set has no options",
                (
                    "It offers nothing, so removing it changes nothing anyone "
                    "can choose today."
                ),
            )
        )
    return page


def asset_type_remove_page(request, *, asset_type, label, campaign_type, assets, back):
    if assets:
        alerts = [
            _alert(
                "warning",
                "Assets are still of this type",
                "You cannot remove it until you delete these assets:",
            )
        ]
    else:
        alerts = [
            _alert(
                "info",
                "No assets are of this type",
                "Removing it changes only which asset types this campaign type has.",
            )
        ]
    page = _page(
        request,
        title=f"Remove the {label} asset type?",
        lead=f"Campaigns of the {campaign_type} type will have no {asset_type.plural}.",
        action=reverse("authoring-asset-type-remove", args=[asset_type.pk]),
        submit_label="Remove asset type",
        cancel_url=back,
        breadcrumbs=[
            _crumb("Content management", reverse("authoring-index")),
            _crumb(str(campaign_type), back),
            _crumb(f"Remove {label}"),
        ],
        alerts=alerts,
    )
    if assets:
        page["sections"] = [
            {
                "title": "Assets are still of this type",
                "lines": [],
                "links": [
                    {"label": asset["label"], "href": asset["url"]} for asset in assets
                ],
            }
        ]
    return page


def interstitial_detach_page(request, *, attachment, label, interstitial, back):
    return _page(
        request,
        title=f"Stop showing {interstitial} when {label} arrives?",
        lead=(
            f"The slot stays in the library and arrives as it did before. "
            f"{interstitial} stays too, and is still shown for every other "
            "slot it is attached to."
        ),
        action=reverse("authoring-interstitial-detach", args=[attachment.pk]),
        submit_label="Stop showing it",
        cancel_url=back,
        breadcrumbs=_trail(interstitial, back, "Stop showing"),
        alerts=[
            _alert(
                "info",
                "Nothing already picked changes",
                (
                    "Anyone who has already made the pick keeps it. This changes "
                    "what the next player is shown."
                ),
            )
        ],
    )


def entry_remove_page(request, *, entry, label, collection, back):
    return _page(
        request,
        title=f"Stop listing {label}?",
        lead=(
            f"{collection} will no longer offer it. The thing itself stays in "
            "the library, and on every other list that names it."
        ),
        action=reverse("authoring-entry-remove", args=[entry.pk]),
        submit_label="Stop listing it",
        cancel_url=back,
        breadcrumbs=_trail(collection, back, "Stop listing"),
        alerts=[
            _alert(
                "info",
                "Nothing already bought changes",
                (
                    "A purchase pinned its own record when it was made. This "
                    "changes what the next buyer is offered."
                ),
            )
        ],
    )
