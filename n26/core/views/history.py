"""Show owner-only gang history, filtered and paginated through URL state.

History includes earlier names and note-edit activity, so it is not part of
the shareable roster. Filter by query, kind and model before paginating
complete acts newest first.
"""

from dataclasses import dataclass

from django.contrib.auth.decorators import login_required
from django.contrib.humanize.templatetags.humanize import naturalday
from django.core.paginator import Paginator
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateformat import DateFormat
from django.utils.text import capfirst

from n26.core import history
from n26.core.confirm_page import page_owner
from n26.core.views.gangs import _pages
from n26.core.views.permissions import _own_gang_or_404

#: Complete history acts per page, after folding their events.
PER_PAGE = 50

#: User-facing filter categories in menu order.
KINDS = {
    "credits": "Credits",
    "kit": "Equipment",
    "model": "Models",
    "gang": "The gang",
}


@dataclass
class Day:
    """History acts grouped by local date, retaining newest-first order."""

    date: object
    acts: list


def _signed(value, suffix):
    if not value:
        return ""
    sign = "+" if value > 0 else ""
    return f"{sign}{value}{suffix}"


def _act_props(act):
    local = timezone.localtime(act.when)
    figures = []
    credits = _signed(act.credits, "¢")
    if credits:
        figures.append(
            {
                "text": credits,
                "title": "What this did to the gang's credits",
                "emphasis": act.credits > 0,
                "muted": False,
            }
        )
    trade = _signed(act.trade_points, " TP")
    if trade:
        figures.append(
            {
                "text": trade,
                "title": "What this spent of a Visit Trading Post action's Trade Points",
                "emphasis": False,
                "muted": True,
            }
        )
    rating = _signed(act.rating, " rating")
    if rating:
        figures.append(
            {
                "text": rating,
                "title": (
                    "What this did to the gang's rating — set when the thing was "
                    "acquired, and never re-priced"
                ),
                "emphasis": False,
                "muted": True,
            }
        )
    return {
        "time": DateFormat(local).format("H:i"),
        "datetime": DateFormat(local).format("c"),
        "when": act.when.isoformat(),
        "actor": act.actor,
        "spans": [{"text": span.text, "href": span.href} for span in act.spans],
        "note": act.note,
        "subs": [{"name": sub.name, "detail": sub.detail} for sub in act.subs],
        "figures": figures,
        "category": act.category,
        "miniatureId": act.miniature_pk,
    }


def _choice_field(field_id, name, label, value, blank, options):
    return {
        "id": field_id,
        "name": name,
        "label": label,
        "value": value,
        "blank": blank,
        "options": [
            {"value": option_value, "label": option_label}
            for option_value, option_label in options
        ],
    }


@login_required
def gang_history(request, pk):
    gang = _own_gang_or_404(request, pk)
    acts = history.build(gang, viewer=request.user)
    total = len(acts)

    query = request.GET.get("q", "").strip()
    kind = request.GET.get("kind", "")
    if kind not in KINDS:
        kind = ""
    model = request.GET.get("model", "")

    # Include archived or absent roster models still named by history.
    named = sorted(
        {(a.miniature_pk, a.miniature_name) for a in acts if a.miniature_pk},
        key=lambda pair: pair[1].casefold(),
    )

    if query:
        want = query.casefold()
        acts = [a for a in acts if want in a.search]
    if kind:
        acts = [a for a in acts if a.category == kind]
    if model:
        acts = [a for a in acts if a.miniature_pk == model]

    # Reverse before pagination so the first page contains the latest acts.
    matched = len(acts)
    page = Paginator(list(reversed(acts)), PER_PAGE).get_page(request.GET.get("page"))
    days = by_day(page.object_list)
    narrowed = bool(query or kind or model)
    at = reverse("n26-gang-history", args=[gang.pk])
    pages = _pages(request, page) if page.paginator.num_pages > 1 else None
    if pages:
        pages = {**pages, "label": f"Page {pages['number']} of {pages['of']}"}

    return render(
        request,
        "n26/gang_history.html",
        {
            "gang": gang,
            "history": {
                "title": "History",
                "lead": f"Everything done to {gang.name}, newest first.",
                "owner": page_owner(gang.owner) if gang.owner_id else None,
                "gangName": gang.name,
                "gangHref": reverse("n26-gang", args=[gang.pk]),
                "pageLabel": "History",
                "action": at,
                "query": query,
                "queryLabel": "Search the history",
                "kindField": _choice_field(
                    "history-kind",
                    "kind",
                    "Kind of act",
                    kind,
                    "Everything",
                    KINDS.items(),
                ),
                "modelField": _choice_field(
                    "history-model",
                    "model",
                    "Model",
                    model,
                    "Any model",
                    named,
                ),
                "filterLabel": "Filter",
                "clearLabel": "Clear",
                "clearHref": at,
                "showAllLabel": "Show everything",
                "narrowed": narrowed,
                "summary": (
                    f"{matched} of {total} act{'' if total == 1 else 's'}"
                    if narrowed
                    else ""
                ),
                "days": [
                    {
                        "label": capfirst(str(naturalday(day.date, "j F Y"))),
                        "acts": [_act_props(act) for act in day.acts],
                    }
                    for day in days
                ],
                "empty": (
                    ""
                    if days
                    else (
                        "Nothing matches that."
                        if narrowed
                        else "Nothing yet — the history starts with the first thing done to the gang."
                    )
                ),
                "showAll": bool(narrowed and not days),
                "pages": pages,
            },
        },
    )


def by_day(acts):
    """Group newest-first acts by local date for gang history and campaign logs."""
    days = []
    for act in acts:
        date = timezone.localtime(act.when).date()
        if not days or days[-1].date != date:
            days.append(Day(date=date, acts=[]))
        days[-1].acts.append(act)
    return days


def filter_campaign_acts(request, acts):
    """Narrow complete acts, retaining folded transfers and their identities."""
    from django.contrib.auth.models import User

    from n26.core.forms import CampaignLogFilterForm
    from n26.core.models import Gang

    def actor_of(act):
        if act.actor_pk is not None:
            return act.actor_pk
        if act.actor_user is not None:
            return act.actor_user.pk
        return request.user.pk if act.actor == "You" else None

    def gangs_of(act):
        return {act.gang_pk, *act.related_gang_pks} - {""}

    def _label_key(row: tuple[object, object]) -> str:
        label = row[1]
        if isinstance(label, str):
            return label.casefold()
        return str(label).casefold()

    people = {actor_of(act) for act in acts} - {None}
    gang_ids = {pk for act in acts for pk in gangs_of(act)}
    players = sorted(
        User.objects.filter(pk__in=people).values_list("pk", "username"),
        key=_label_key,
    )
    gangs = sorted(
        Gang.objects.filter(pk__in=gang_ids).values_list("pk", "name"),
        key=_label_key,
    )
    kinds = {**KINDS, "gang": "Gang changes", "campaign": "Campaign activity"}
    form = CampaignLogFilterForm(
        request.GET or None, players=players, gangs=gangs, kinds=kinds.items()
    )
    filtered = acts
    if form.is_bound:
        if not form.is_valid():
            filtered = []
        else:
            data = form.cleaned_data
            if data["player"]:
                filtered = [
                    act for act in filtered if str(actor_of(act)) == data["player"]
                ]
            if data["gang"]:
                filtered = [act for act in filtered if data["gang"] in gangs_of(act)]
            if data["kind"]:
                filtered = [act for act in filtered if act.category == data["kind"]]
            if data["from_date"]:
                filtered = [
                    act
                    for act in filtered
                    if timezone.localdate(act.when) >= data["from_date"]
                ]
            if data["to_date"]:
                filtered = [
                    act
                    for act in filtered
                    if timezone.localdate(act.when) <= data["to_date"]
                ]
    narrowed = any(request.GET.get(name) for name in form.fields)
    return form, filtered, narrowed
