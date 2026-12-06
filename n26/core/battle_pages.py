"""Props for the campaign battle list and its archive.

Each island posts the form the view already validates. These functions only
describe the rows and fields that view has already chosen.
"""

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.formats import date_format

from n26.core.confirm_page import page_owner
from n26.core.templatetags.theme import css_color


def _crumb(label, href=""):
    crumb = {"label": label}
    if href:
        crumb["href"] = href
    return crumb


def _trail(campaign, current):
    return [
        _crumb("Campaigns", reverse("n26-campaigns")),
        _crumb(campaign.name, reverse("n26-campaign", args=[campaign.pk])),
        _crumb(current),
    ]


def _errors(bound):
    return [str(error) for error in bound.errors]


def _text(bound):
    value = bound.value()
    if value is None:
        return ""
    return str(value)


def _choice(form, name, field_id, *, value=None):
    bound = form[name]
    return {
        "id": field_id,
        "name": name,
        "label": bound.label,
        "value": _text(bound) if value is None else value,
        "errors": _errors(bound),
        "options": [
            {
                "value": "" if choice in (None, "") else str(choice),
                "label": str(label),
            }
            for choice, label in form.fields[name].choices
        ],
    }


def battle_outcome_page(request, campaign, battle, form):
    """Project the bound outcome form, including its original battle revision."""
    route = [campaign.pk, battle.pk]
    back = reverse("n26-battle", args=route)
    winners = form["winners"]
    checked = {str(value) for value in winners.value() or []}
    breadcrumbs = _trail(campaign, "Record outcome")
    breadcrumbs.insert(-1, _crumb(battle.title, back))
    return {
        "action": reverse("n26-campaign-battle-outcome", args=route),
        "cancelUrl": back,
        "battleTitle": battle.title,
        "breadcrumbs": breadcrumbs,
        "csrfToken": get_token(request),
        "revision": _text(form["revision"]),
        "result": _choice(form, "result", "battle-result"),
        "winners": {
            "name": winners.name,
            "label": winners.label,
            "errors": _errors(winners),
            "options": [
                {
                    "value": str(value),
                    "label": str(label),
                    "checked": str(value) in checked,
                }
                for value, label in winners.field.choices
            ],
        },
        "errors": [*form.non_field_errors(), *_errors(form["revision"])],
    }


def _person(user, cache):
    if user is None:
        return None
    found = cache.get(user.pk)
    if found is None:
        found = page_owner(user)
        cache[user.pk] = found
    return found


def _day(value):
    return {"date": date_format(value, "j M Y"), "dateIso": value.isoformat()}


def battles_page(*, campaign, filters, headings, sort, lines, matched, total, narrowed):
    """The active battle list: sort, gang filter and one row per battle."""
    people = {}
    at = reverse("n26-campaign-battles", args=[campaign.pk])
    word = "battle" if total == 1 else "battles"
    rows = [_active_line(campaign, line, people) for line in lines]
    if rows:
        empty = ""
    elif total:
        empty = "No battles match."
    else:
        empty = "No battles yet."
    return {
        "listing": "active",
        "title": "Battles",
        "lead": f"Every battle recorded in {campaign.name}, except archived ones.",
        "breadcrumbs": _trail(campaign, "Battles"),
        "action": at,
        "clearHref": at,
        "narrowed": narrowed,
        "summary": f"{matched} of {total} {word}",
        "sort": _choice(filters, "sort", "battles-sort", value=sort),
        "gang": _choice(filters, "gang", "battles-gang"),
        "headings": headings,
        "lines": rows,
        "empty": empty,
    }


def _active_line(campaign, line, people):
    battle = line.battle
    awarded = battle.stake_awarded_to
    stake = None
    if line.stake:
        stake = {
            "name": str(line.stake),
            "kind": line.stake.asset.asset_type.label_singular,
            "awardedTo": awarded.name if awarded else "",
        }
    return {
        "href": reverse("n26-battle", args=[campaign.pk, battle.pk]),
        "title": battle.title,
        "result": battle.result_label,
        **_day(battle.date),
        "gangs": [
            {
                "id": str(entry.gang.pk),
                "name": entry.gang.name,
                "colour": css_color(entry.gang.colour) if entry.gang.colour else "",
                "typeName": entry.gang.gang_type.name,
                "starting": entry.starting,
                "won": entry.won,
                "owner": _person(entry.gang.owner, people),
            }
            for entry in line.gangs
        ],
        "stake": stake,
    }


def _page_href(request, number):
    query = request.GET.copy()
    query["page"] = number
    return f"?{query.urlencode()}"


def archived_battles_page(request, campaign, page):
    """The arbitrator's archived battles, one page at a time."""
    rows = []
    for battle in page:
        rows.append(
            {
                "href": reverse("n26-battle", args=[campaign.pk, battle.pk]),
                "title": battle.title,
                "result": battle.result_label,
                **_day(battle.date),
                "gangs": ", ".join(gang.name for gang in battle.gangs.all()),
            }
        )
    pages = None
    if page.has_other_pages():
        pages = {
            "previous": (
                _page_href(request, page.previous_page_number())
                if page.has_previous()
                else ""
            ),
            "next": (
                _page_href(request, page.next_page_number()) if page.has_next() else ""
            ),
            "label": f"Page {page.number} of {page.paginator.num_pages}",
            "numbers": [],
        }
    return {
        "listing": "archived",
        "title": "Archived battles",
        "lead": campaign.name,
        "intro": "Open a battle to view its saved records or restore it.",
        "breadcrumbs": _trail(campaign, "Archived battles"),
        "lines": rows,
        "empty": "" if rows else "No archived battles.",
        "pages": pages,
    }
