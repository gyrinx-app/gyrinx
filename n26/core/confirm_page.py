from collections.abc import Iterable

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.people import person_link

HiddenFields = list[tuple[str, str]]


def page_owner(user):
    badges = {}
    person = person_link(user, badges)
    key = person.get("badge")
    person["badge"] = badges.get(key) if key else None
    return person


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


def hidden_fields(pairs: Iterable[tuple[str, str]]) -> HiddenFields:
    return [(name, value) for name, value in pairs]


def _lines(rows):
    lines = []
    for row in rows:
        if isinstance(row, dict):
            label, value, muted = row["gang"], row["value"], row["muted"]
        else:
            label, value, muted = row.gang, row.value, row.muted
        lines.append({"label": label, "value": value, "muted": muted})
    return lines


def _base(
    request,
    *,
    title,
    lead,
    action,
    submit_label,
    submit_variant,
    cancel_url,
    cancel_label,
    breadcrumbs,
):
    return {
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "submitVariant": submit_variant,
        "cancelUrl": cancel_url,
        "cancelLabel": cancel_label,
        "breadcrumbs": breadcrumbs,
        **_blank(),
    }


def _owner_trail(owner, *crumbs):
    trail = [{"label": owner["name"], "person": owner}]
    for label, href in crumbs:
        crumb = {"label": label}
        if href:
            crumb["href"] = href
        trail.append(crumb)
    return trail


def confirmation_page(request, gang, confirmation):
    aside = None
    if confirmation.aside is not None:
        aside = {"lead": confirmation.aside.lead, "rest": confirmation.aside.rest}
    checkbox = None
    if confirmation.checkbox is not None:
        box = confirmation.checkbox
        checkbox = {
            "name": box.name,
            "value": box.value,
            "label": box.label,
            "description": box.description,
            "checked": box.checked,
        }
    page = _base(
        request,
        title=confirmation.title,
        lead=confirmation.lead,
        action=confirmation.action,
        submit_label=confirmation.confirm_label,
        submit_variant="success",
        cancel_url=confirmation.cancel_url,
        cancel_label="Cancel",
        breadcrumbs=_owner_trail(
            page_owner(gang.owner),
            (gang.name, reverse("n26-gang", args=[gang.pk])),
            ("Confirm", ""),
        ),
    )
    page["alerts"] = [
        {
            "tone": confirmation.variant,
            "title": confirmation.heading,
            "body": confirmation.body,
            "aside": aside,
        }
    ]
    page["facts"] = [
        {
            "label": fact.label,
            "value": fact.value,
            "sub": fact.sub,
            "ruled": fact.ruled,
            "strong": fact.strong,
        }
        for fact in confirmation.facts
    ]
    page["checkbox"] = checkbox
    page["hidden"] = hidden_fields(
        (
            *confirmation.carry,
            (confirmation.confirm_field, confirmation.confirm_value),
        )
    )
    return page


def delete_gang_page(request, gang, roster, campaign):
    noun = "fighter" if roster == 1 else "fighters"
    alerts = [
        {
            "tone": "warning",
            "title": "You cannot undo this",
            "body": (
                f"Deleting takes {gang.name} out of your gangs. It stops appearing in "
                f"your list, in the drawer and in search, and its sheet, its hire and "
                f"equip pages and its print setup stop opening. Its fighters and "
                f"everything they carry go with it. You will not be able to bring it back."
            ),
            "aside": None,
        }
    ]
    if campaign is not None:
        alerts.append(
            {
                "tone": "warning",
                "title": f"{gang.name} is in {campaign.name}",
                "body": (
                    f"Deleting removes {gang.name} from {campaign.name} first. The gang "
                    f"will lose campaign data, and the assets it holds will be unassigned. "
                    f"The campaign's log records that it left."
                ),
                "aside": None,
            }
        )
    page = _base(
        request,
        title=f"Delete {gang.name}?",
        lead=f"{gang.gang_type} — {roster} {noun}, {gang.rating}¢ rating.",
        action=reverse("n26-delete-gang", args=[gang.pk]),
        submit_label="Delete gang",
        submit_variant="danger",
        cancel_url=reverse("n26-gang", args=[gang.pk]),
        cancel_label="Cancel",
        breadcrumbs=_owner_trail(
            page_owner(gang.owner),
            (gang.name, reverse("n26-gang", args=[gang.pk])),
            ("Delete", ""),
        ),
    )
    page["alerts"] = alerts
    return page


def archive_campaign_page(request, campaign):
    page = _base(
        request,
        title=f"Archive {campaign.name}?",
        lead="",
        action=reverse("n26-archive-campaign", args=[campaign.pk]),
        submit_label="Archive campaign",
        submit_variant="danger",
        cancel_url=reverse("n26-campaign", args=[campaign.pk]),
        cancel_label="Cancel",
        breadcrumbs=_owner_trail(
            page_owner(campaign.owner),
            ("Campaigns", reverse("n26-campaigns")),
            (campaign.name, reverse("n26-campaign", args=[campaign.pk])),
            ("Archive", ""),
        ),
    )
    page["alerts"] = [
        {
            "tone": "warning",
            "title": "You cannot undo this",
            "body": (
                f"Archiving takes {campaign.name} out of your campaigns. It stops "
                f"appearing in your list and its pages stop opening. Its records are "
                f"not deleted, but you cannot bring the campaign back. Every gang in "
                f"it is removed from the campaign first and loses what the campaign "
                f"gave it, such as its Settlement, counters, labels and the assets it "
                f"holds. Each gang keeps its models, gear and credits, and stays with "
                f"its owner."
            ),
            "aside": None,
        }
    ]
    return page


def archive_addition_page(
    request,
    campaign,
    *,
    kind,
    name,
    action,
    back,
    heading,
    consequences,
    gangs,
    refusal,
):
    page = _base(
        request,
        title=f"Archive the {kind} {name}?",
        lead="",
        action=action,
        submit_label="" if refusal else f"Archive {kind}",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Back" if refusal else "Cancel",
        breadcrumbs=_owner_trail(
            page_owner(campaign.owner),
            ("Campaigns", reverse("n26-campaigns")),
            (campaign.name, reverse("n26-campaign", args=[campaign.pk])),
            ("Counters and labels", back),
            ("Archive", ""),
        ),
    )
    if refusal:
        page["alerts"] = [
            {"tone": "warning", "title": "", "body": refusal, "aside": None}
        ]
        return page
    page["alerts"] = [
        {"tone": "warning", "title": heading, "body": consequences, "aside": None}
    ]
    if gangs:
        page["sections"] = [
            {"title": f"Gangs that have {name}", "lines": _lines(gangs)}
        ]
    else:
        page["empty"] = f"No gang has {name}."
    return page


def unarchive_addition_page(
    request,
    campaign,
    *,
    kind,
    name,
    action,
    back,
    returning,
    new,
    new_heading,
):
    page = _base(
        request,
        title=f"Unarchive the {kind} {name}?",
        lead="",
        action=action,
        submit_label=f"Unarchive {kind}",
        submit_variant="success",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=_owner_trail(
            page_owner(campaign.owner),
            ("Campaigns", reverse("n26-campaigns")),
            (campaign.name, reverse("n26-campaign", args=[campaign.pk])),
            ("Counters and labels", back),
            ("Unarchive", ""),
        ),
    )
    page["alerts"] = []
    page["notes"] = [f"Unarchiving gives {name} to the gangs listed here."]
    sections = []
    if returning:
        sections.append(
            {
                "title": "Gangs that get back what they had",
                "lines": _lines(returning),
            }
        )
    if new:
        sections.append({"title": new_heading, "lines": _lines(new)})
    page["sections"] = sections
    if not returning and not new:
        page["empty"] = f"No gang in {campaign.name} gets {name}."
    return page


def _campaign_crumbs(campaign, here):
    return _owner_trail(
        page_owner(campaign.owner),
        ("Campaigns", reverse("n26-campaigns")),
        (campaign.name, reverse("n26-campaign", args=[campaign.pk])),
        (here, ""),
    )


def _warning(title, body, *, person=None):
    alert = {"tone": "warning", "title": title, "body": body, "aside": None}
    if person is not None:
        alert["person"] = person
    return alert


def _pairs(rows):
    return [
        {"label": str(label), "value": str(value), "muted": False}
        for label, value in rows
    ]


def _plural(count, word):
    return word if count == 1 else f"{word}s"


def remove_asset_page(request, campaign, campaign_asset, back):
    if campaign_asset.held:
        alert = _warning(
            f"{campaign_asset.holder.gang.name} holds this asset",
            (
                "A held asset cannot be removed. Unassign it first, so the "
                "gang's history records that it was unassigned."
            ),
        )
    else:
        alert = _warning(
            "You cannot undo this",
            (
                "Removing takes this asset out of the campaign. The log still "
                "shows that it was added, and records that it was removed."
            ),
        )
    page = _base(
        request,
        title=f"Remove {campaign_asset}?",
        lead="",
        action=request.get_full_path(),
        submit_label="Remove",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Remove"),
    )
    page["alerts"] = [alert]
    return page


def remove_battle_page(request, campaign, battle):
    page = _base(
        request,
        title=f"Archive {battle.title}?",
        lead="",
        action=reverse("n26-campaign-remove-battle", args=[campaign.pk, battle.pk]),
        submit_label="Archive battle",
        submit_variant="danger",
        cancel_url=reverse("n26-battle", args=[campaign.pk, battle.pk]),
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Archive a battle"),
    )
    page["alerts"] = [
        _warning(
            f"Archive this battle in {campaign.name}",
            (
                "The battle will be hidden from battle lists. You can restore "
                "it from Archived battles."
            ),
        )
    ]
    page["hidden"] = hidden_fields([("revision", str(battle.revision))])
    page["notes"] = [
        {
            "text": (
                "Saved crews, post-battle reports, dice rolls and gang history "
                "will be kept. Applied rewards, injuries and stake transfers "
                "will stay in effect. Restore the battle before changing its "
                "records."
            ),
            "tone": "supporting",
        }
    ]
    return page


def remove_gang_page(request, campaign, gang, losing, returning, back):
    page = _base(
        request,
        title=f"Remove {gang.name} from {campaign.name}?",
        lead="",
        action=request.get_full_path(),
        submit_label="Remove gang",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Remove a gang"),
    )
    page["alerts"] = [
        _warning(
            f"{gang.name} will lose campaign data",
            (
                f"Its models, gear and credits stay, and its history will still show what it "
                f"did as part of {campaign.name}. If it is added again, it will reset to "
                f"its initial values."
            ),
        )
    ]
    sections = []
    if losing:
        sections.append({"title": f"Removed from {gang.name}", "lines": _pairs(losing)})
    if returning:
        sections.append(
            {
                "title": f"Returned to {campaign.name}",
                "note": "These will be unassigned.",
                "lines": _pairs(returning),
            }
        )
    page["sections"] = sections
    return page


def unassign_consequences(campaign_asset):
    """The four consequences also written in campaign_unassign_summary.html.

    The dialog keeps that template so its static apostrophe is not escaped.
    """
    kind = campaign_asset.type_label
    gang = campaign_asset.holder.gang.name
    return [
        f"{gang} stops holding this {kind}.",
        "Benefits that depend on holding it stop.",
        "The gang's history and campaign log will record this change.",
        f"You can immediately reassign this {kind}.",
    ]


def unassign_asset_page(request, campaign, campaign_asset, action, back):
    page = _base(
        request,
        title=f"Unassign {campaign_asset} from {campaign_asset.holder.gang.name}?",
        lead="",
        action=action,
        submit_label="Unassign",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Unassign"),
    )
    page["alerts"] = []
    page["bullets"] = unassign_consequences(campaign_asset)
    return page


def remove_player_page(request, campaign, player, gangs):
    noun = _plural(len(gangs), "gang")
    person = page_owner(player.user)
    body = f"will stop being a player in {campaign.name}. They can be invited again."
    if gangs:
        alert = _warning(
            f"Choose what happens to their {noun}",
            body,
            person=person,
        )
        choice = {
            "name": "gangs",
            "legend": f"Their {noun} in {campaign.name}",
            "items": [gang.name for gang in gangs],
            "options": [
                {
                    "value": "keep",
                    "label": f"Keep their {noun} in the campaign",
                    "description": (
                        "Each gang keeps playing, and you can still record battles for it."
                    ),
                    "checked": True,
                },
                {
                    "value": "remove",
                    "label": f"Remove their {noun} from the campaign",
                    "description": (
                        "Each gang loses its campaign data, and any assets it holds are "
                        f"returned to {campaign.name}. Its models, gear and credits stay."
                    ),
                    "checked": False,
                },
            ],
        }
    else:
        alert = _warning(
            f"They have no gangs in {campaign.name}",
            body,
            person=person,
        )
        choice = None
    page = _base(
        request,
        title=f"Remove {player.user.username} from {campaign.name}?",
        lead="",
        action=reverse(
            "n26-campaign-remove-player", args=[campaign.pk, player.user.pk]
        ),
        submit_label="Remove",
        submit_variant="danger",
        cancel_url=reverse("n26-campaign-add-player", args=[campaign.pk]),
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Remove"),
    )
    page["alerts"] = [alert]
    page["choice"] = choice
    return page


def leave_campaign_page(request, campaign, losses, drafts, unrecorded, back):
    if losses:
        noun = _plural(len(losses), "gang")
        alert = _warning(
            f"Your {noun} will be removed from {campaign.name}",
            (
                f"You will stop being a player in {campaign.name}. Each gang below will lose "
                f"its campaign data. Its models, gear and credits stay, and its history will still "
                f"show what it did as part of {campaign.name}. If it is added again, it will "
                f"reset to its initial values. To play again, you need a new invitation from the "
                f"arbitrator."
            ),
        )
    else:
        alert = _warning(
            f"You will stop being a player in {campaign.name}",
            (
                "You have no gangs in this campaign. To play again, you need a new invitation "
                "from the arbitrator."
            ),
        )
    sections = []
    for loss in losses:
        groups = []
        if loss.losing:
            groups.append(
                {"title": "Removed from the gang", "lines": _pairs(loss.losing)}
            )
        if loss.returning:
            groups.append(
                {
                    "title": f"Returned to {campaign.name}",
                    "lines": _pairs(loss.returning),
                }
            )
        sections.append({"title": loss.name, "lines": [], "groups": groups})
    if drafts:
        sections.append(
            {
                "title": "Post-battle reports in draft",
                "note": "You can still finish these after you leave.",
                "lines": [],
                "links": [
                    {"label": draft.label, "href": draft.href} for draft in drafts
                ],
            }
        )
    if unrecorded:
        sections.append(
            {
                "title": "Battles with no result",
                "note": "Only the arbitrator can record results for these battles.",
                "lines": [],
                "links": [
                    {"label": battle.label, "href": battle.href}
                    for battle in unrecorded
                ],
            }
        )
    page = _base(
        request,
        title=f"Leave {campaign.name}?",
        lead="",
        action=reverse("n26-leave-campaign", args=[campaign.pk]),
        submit_label="Leave campaign",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=_campaign_crumbs(campaign, "Leave"),
    )
    page["alerts"] = [alert]
    page["sections"] = sections
    return page


def remove_model_card_page(
    request, gang, miniature, assignment_set, form, back, last_card
):
    revision = form["revision"].value()
    page = _base(
        request,
        title=f"Remove {assignment_set.name}?",
        lead="",
        action=request.get_full_path(),
        submit_label="Remove model card",
        submit_variant="danger",
        cancel_url=back,
        cancel_label="Cancel",
        breadcrumbs=[
            {"label": gang.name, "href": reverse("n26-gang", args=[gang.pk])},
            {
                "label": miniature.name,
                "href": reverse("n26-edit-fighter", args=[miniature.pk]),
            },
            {"label": "Model cards", "href": back},
            {"label": "Remove"},
        ],
    )
    page["errors"] = [str(error) for error in form.non_field_errors()]
    page["hidden"] = hidden_fields(
        [("revision", "" if revision is None else str(revision))]
    )
    page["alerts"] = []
    notes = [
        {
            "text": (
                "This removes the named card, not the model or its equipment. "
                "Saved crews keep the card they selected."
            ),
            "tone": "body",
        }
    ]
    if last_card:
        notes.append(
            {
                "text": "The model will have only its All equipment card.",
                "tone": "supporting",
            }
        )
    page["notes"] = notes
    return page
