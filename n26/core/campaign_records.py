"""Shared HTML and JSON display data for campaign activity and dice."""

from uuid import uuid4

from django.contrib.humanize.templatetags.humanize import naturalday
from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import DateFormat
from django.utils.formats import date_format
from django.utils.text import capfirst

from n26.core.confirm_page import page_owner
from n26.core.models import CampaignRoll


def _crumb(label, href=""):
    crumb = {"label": label, "person": None}
    if href:
        crumb["href"] = href
    return crumb


def _trail(campaign, current):
    return [
        _crumb("Campaigns", reverse("n26-campaigns")),
        _crumb(campaign.name, reverse("n26-campaign", args=[campaign.pk])),
        _crumb(current),
    ]


def _text(bound):
    value = bound.value()
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)


def _options(choices):
    return [
        {"value": "" if value in (None, "") else str(value), "label": str(label)}
        for value, label in choices
    ]


def _choice(form, name, field_id):
    bound = form[name]
    return {
        "id": field_id,
        "name": name,
        "label": bound.label,
        "value": _text(bound),
        "errors": [str(error) for error in bound.errors],
        "options": _options(form.fields[name].choices),
    }


def _date_field(form, name, field_id):
    bound = form[name]
    return {
        "id": field_id,
        "name": name,
        "label": bound.label,
        "value": _text(bound),
        "errors": [str(error) for error in bound.errors],
    }


def _person(user, cache):
    if user is None:
        return None
    found = cache.get(user.pk)
    if found is None:
        found = page_owner(user)
        cache[user.pk] = found
    return found


def _act(act, people):
    local = timezone.localtime(act.when)
    return {
        "time": DateFormat(local).format("H:i"),
        "datetime": DateFormat(local).format("c"),
        "whenTitle": date_format(local, "DATETIME_FORMAT"),
        "gangName": act.gang_name,
        "actor": "" if act.actor_user else act.actor,
        "actorUser": _person(act.actor_user, people),
        "spans": [{"text": span.text, "href": span.href} for span in act.spans],
        "note": act.note,
        "subs": [{"name": sub.name, "detail": sub.detail} for sub in act.subs],
    }


def recent_activity(acts, more):
    """Show the day as well as the time in the ungrouped campaign summary."""
    people = {}
    return {
        "acts": [
            {
                **_act(act, people),
                "time": DateFormat(timezone.localtime(act.when)).format("j M H:i"),
            }
            for act in acts
        ],
        "earlier": f"{more} earlier act{'s' if more != 1 else ''} not shown"
        if more
        else "",
    }


def log_page(*, campaign, may_record, days, filters, narrowed, matched, total, pages):
    """The log island: filters, grouped acts and the dice-roll action."""
    people = {}
    at = reverse("n26-campaign-log", args=[campaign.pk])
    if pages:
        word = "entry" if matched == 1 else "entries"
        pages = {
            **pages,
            "label": f"Page {pages['number']} of {pages['of']} · {matched} {word}",
        }
    record = reverse("n26-campaign-record-roll", args=[campaign.pk])
    return {
        "title": "Log",
        "lead": f"Everything done in {campaign.name}, newest first.",
        "owner": page_owner(campaign.owner) if campaign.owner_id else None,
        "campaignsHref": reverse("n26-campaigns"),
        "campaignName": campaign.name,
        "campaignHref": reverse("n26-campaign", args=[campaign.pk]),
        "action": at,
        "clearHref": at,
        "narrowed": narrowed,
        "summary": f"{matched} of {total} entries",
        "recordHref": record if may_record else "",
        "recordLabel": "Log a dice roll" if may_record else "",
        "filters": {
            "player": _choice(filters, "player", "log-player"),
            "gang": _choice(filters, "gang", "log-gang"),
            "kind": _choice(filters, "kind", "log-kind"),
            "fromDate": _date_field(filters, "from_date", "log-from-date"),
            "toDate": _date_field(filters, "to_date", "log-to-date"),
        },
        "days": [
            {
                "label": capfirst(str(naturalday(day.date, "j F Y"))),
                "acts": [_act(act, people) for act in day.acts],
            }
            for day in days
        ],
        "empty": (
            ""
            if days
            else (
                "No activity matches these filters."
                if narrowed
                else "Nothing recorded yet. Every change to the campaign is added here."
            )
        ),
        "pages": pages,
    }


def _roll_source(form):
    rolled = form["rolled"].value()
    return {
        "requestKey": str(form["request_key"].value()),
        "source": form["source"].value() or "",
        "rolled": "" if rolled is None else str(rolled),
        "choices": _options(form.fields["source"].choices),
        "sourceErrors": [str(error) for error in form["source"].errors],
        "rolledErrors": [str(error) for error in form["rolled"].errors],
        "count": str(form["count"].value() or 1),
        "countErrors": [str(error) for error in form["count"].errors],
        "maxDice": CampaignRoll.MAX_DICE,
        "modifier": str(form["modifier"].value() or ""),
        "modifierErrors": [str(error) for error in form["modifier"].errors],
        "modifierApplication": form["modifier_application"].value() or "total",
        "modifierApplicationErrors": [
            str(error) for error in form["modifier_application"].errors
        ],
        "modifierChoices": _options(CampaignRoll.ModifierApplication.choices),
    }


def _roll_attribution(form):
    return {
        "gang": str(form["gang"].value() or ""),
        "miniature": str(form["miniature"].value() or ""),
        "gangErrors": [str(error) for error in form["gang"].errors],
        "miniatureErrors": [str(error) for error in form["miniature"].errors],
        "gangs": [
            {"value": str(gang.pk), "label": gang.name}
            for gang in form.fields["gang"].queryset
        ],
        "models": [
            {"value": str(pk), "label": name, "gang": str(gang_id)}
            for pk, name, gang_id in form.fields["miniature"].queryset.values_list(
                "pk", "name", "membership__gang_id"
            )
        ],
    }


def record_roll_page(request, campaign, form, *, previous=None):
    """Repeat the setup using only choices still available to this player."""
    action = reverse("n26-campaign-record-roll", args=[campaign.pk])
    source = _roll_source(form)
    attribution = _roll_attribution(form)
    battle = _choice(form, "battle", "roll-battle")
    missing = False
    if previous:
        source.update(
            source=previous.source,
            count=str(previous.count),
            modifier=str(previous.modifier or ""),
            modifierApplication=previous.modifier_application,
        )
        gang = str(previous.gang_id or "")
        model = str(previous.miniature_id or "")
        related = str(previous.battle_id or "")
        if gang and any(row["value"] == gang for row in attribution["gangs"]):
            attribution["gang"] = gang
            if any(
                row["value"] == model and row["gang"] == gang
                for row in attribution["models"]
            ):
                attribution["miniature"] = model
        if any(option["value"] == related for option in battle["options"]):
            battle["value"] = related
        missing = (gang, model, related) != (
            attribution["gang"],
            attribution["miniature"],
            battle["value"],
        )
    return {
        "kind": "new",
        "viewer": str(request.user.pk),
        "recoveryKey": f"n26:dice:{request.user.pk}:{campaign.pk}",
        "href": f"{action}?again={previous.pk}" if previous else action,
        "warning": "Some links from the last roll are no longer available. Check the gang, model and battle."
        if missing
        else "",
        "title": "Log a dice roll",
        "lead": (
            "Generate a roll or record a result you already rolled. "
            "Add an outcome note after saving."
        ),
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": "Record roll",
        "cancelUrl": reverse("n26-campaign", args=[campaign.pk]),
        "cancelLabel": "Cancel",
        "breadcrumbs": _trail(campaign, "Log a dice roll"),
        "errors": [str(error) for error in form.non_field_errors()],
        "requestKeyErrors": [str(error) for error in form["request_key"].errors],
        "reason": {
            "value": previous.reason if previous else _text(form["reason"]),
            "errors": [str(error) for error in form["reason"].errors],
        },
        "dice": {
            "value": previous.dice if previous else _text(form["dice"]),
            "errors": [str(error) for error in form["dice"].errors],
            "choices": _options(form.fields["dice"].choices),
        },
        "source": source,
        "attribution": attribution,
        "battle": battle,
    }


def _dice_groups(roll):
    results = roll.results or ([roll.rolled] if roll.count == 1 else [])
    return [
        {
            "value": result,
            "faces": (
                [str(result // 10), str(result % 10)]
                if roll.dice == CampaignRoll.Dice.D66
                else [str(result)]
            ),
        }
        for result in results
    ]


def outcome_revision(roll):
    return f"{roll.pk}:{roll.modified.isoformat()}"


def recorded_roll_page(request, campaign, roll, form, *, may_note):
    """The saved roll, and the outcome note when this player may edit it."""
    groups = _dice_groups(roll)
    details = []
    if roll.gang_id:
        details.append(f"Gang: {roll.gang.name}")
    if roll.miniature_id:
        details.append(f"Model: {roll.miniature.name}")
    modifier = ""
    if roll.modifier and roll.count > 1:
        modifier = (
            f"Modifier: {roll.modifier} · {roll.get_modifier_application_display()}"
        )
    battle = None
    if roll.battle_id:
        battle = {
            "label": roll.battle.title,
            "href": reverse("n26-battle", args=[campaign.pk, roll.battle.pk]),
        }
    outcome = _text(form["outcome"])
    action = reverse("n26-campaign-roll", args=[campaign.pk, roll.pk])
    record = reverse("n26-campaign-record-roll", args=[campaign.pk])
    return {
        "kind": "result",
        "viewer": str(request.user.pk),
        "href": action,
        "againUrl": f"{record}?again={roll.pk}" if may_note else "",
        "revision": outcome_revision(roll) if may_note else "",
        "requestKey": str(uuid4()) if may_note else "",
        "recoveryKey": f"n26:dice-note:{request.user.pk}:{roll.pk}" if may_note else "",
        "title": roll.reason,
        "lead": "Dice roll recorded",
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": "Save note",
        "cancelUrl": reverse("n26-campaign", args=[campaign.pk]),
        "cancelLabel": "Done",
        "breadcrumbs": _trail(campaign, "Dice roll"),
        "errors": [str(error) for error in form.non_field_errors()],
        "sourceLine": f"Result · {roll.get_source_display()}",
        "groups": groups,
        "beforeModifier": "" if groups else f"Total before modifier: {roll.rolled}",
        "total": roll.total,
        "calculation": roll.calculation,
        "modifierLine": modifier,
        "details": details,
        "battle": battle,
        "mayNote": may_note,
        "outcome": {
            "value": outcome,
            "errors": [str(error) for error in form["outcome"].errors],
        },
        "savedOutcome": roll.outcome,
        "faces": [face for group in groups for face in group["faces"]],
    }
