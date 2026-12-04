"""Display props for the confirm-action island.

The island posts a normal form. Views keep the permission check and the write.
Repeated hidden names stay repeated: a confirmation that collapsed them would
submit a different selection from the one it described.
"""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.people import person_link


def page_owner(user):
    """A gang or campaign owner as the breadcrumb's user link."""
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
    }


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
    """The shared equipment confirmation, including its carried fields."""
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
    page["hidden"] = [
        {"name": name, "value": value} for name, value in confirmation.carry
    ]
    page["hidden"].append(
        {
            "name": confirmation.confirm_field,
            "value": confirmation.confirm_value,
        }
    )
    return page


def delete_gang_page(request, gang, roster, campaign):
    """Ask before archiving a gang, naming the roster and any live campaign."""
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
    """Ask before archiving a campaign. Opening the page writes nothing."""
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
    """Ask before archiving a campaign counter or label, or explain a refusal."""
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
    """Preview what each gang gets back before restoring a counter or label."""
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
