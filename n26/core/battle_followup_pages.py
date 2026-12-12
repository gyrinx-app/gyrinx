"""Display props for the post-battle list that React draws.

The view still validates and writes. This module only describes the
rows and fields that view has already chosen.
"""

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.formats import date_format
from django.utils.timezone import localtime

from n26.core.models.post_battle import PostBattleReport


def _crumb(label, href=""):
    crumb = {"label": label}
    if href:
        crumb["href"] = href
    return crumb


def _errors(bound):
    return [str(error) for error in bound.errors]


def _text(value):
    return "" if value is None else str(value)


def _when(value, fmt):
    if hasattr(value, "hour"):
        value = localtime(value)
    return date_format(value, fmt)


def _saved(report):
    state = (
        "Draft saved"
        if report.state == PostBattleReport.State.DRAFT
        else "Results recorded"
    )
    return f"{state} {_when(report.modified, 'j M, H:i')}"


def _pager(request, page, key, anchor):
    if page.paginator.num_pages <= 1:
        return None

    def href(number):
        query = request.GET.copy()
        query[key] = str(number)
        return f"?{query.urlencode()}#{anchor}"

    return {
        "previous": href(page.previous_page_number()) if page.has_previous() else "",
        "next": href(page.next_page_number()) if page.has_next() else "",
        "label": f"Page {page.number} of {page.paginator.num_pages}",
    }


def _campaign_entry(entry):
    battle = entry["battle"]
    report = entry.get("report")
    row = {
        "title": battle.title,
        "titleHref": (
            ""
            if battle.campaign.archived
            else reverse("n26-battle", args=[battle.campaign_id, battle.pk])
        ),
        "meta": f"{battle.campaign.name} · {_when(battle.date, 'j F Y')}",
        "saved": _saved(report) if report else "",
        "unavailable": entry.get("unavailable", ""),
        "href": entry.get("href", ""),
        "label": entry.get("label", ""),
        "startUrl": entry.get("start_url", ""),
        "requestKey": _text(entry.get("request_key", "")),
        "primary": True,
    }
    if row["startUrl"] and not row["label"]:
        row["label"] = "Record results"
    return row


def _standalone_report(report):
    draft = report.state == PostBattleReport.State.DRAFT
    return {
        "title": report.reference or "Post-battle report",
        "meta": f"{_when(report.date, 'j F Y')} · {_saved(report)}",
        "href": reverse(
            "n26-post-battle-editor" if draft else "n26-post-battle-receipt",
            args=[report.pk],
        ),
        "label": "Continue draft" if draft else "View results",
        "primary": draft,
    }


def post_battle_list_page(request, gang, form, entries, campaign_page, standalone_page):
    """Campaign battles, standalone reports, and the form that starts one."""
    reference = form["reference"]
    return {
        "gangName": gang.name,
        "csrfToken": get_token(request),
        "breadcrumbs": [
            _crumb(gang.name, reverse("n26-gang", args=[gang.pk])),
            _crumb("Post-battle"),
        ],
        "campaign": {
            "id": "campaign-battles",
            "title": "Campaign battles",
            "empty": (
                ""
                if entries
                else "No campaign battles yet. You can start a standalone report below."
            ),
            "entries": [_campaign_entry(entry) for entry in entries],
            "pages": _pager(
                request, campaign_page, "campaign_page", "campaign-battles"
            ),
        },
        "standalone": {
            "id": "standalone-reports",
            "title": "Standalone reports",
            "intro": "For battles that are not recorded in a Gyrinx campaign.",
            "empty": ""
            if standalone_page.object_list
            else "No standalone reports yet.",
            "reports": [_standalone_report(report) for report in standalone_page],
            "pages": _pager(
                request, standalone_page, "standalone_page", "standalone-reports"
            ),
        },
        "start": {
            "action": request.get_full_path(),
            "csrfToken": get_token(request),
            "recoveryKey": f"post-battle-list:{request.user.pk}:{gang.pk}",
            "requestKey": _text(form["request_key"].value()),
            "date": form.date_value,
            "reference": _text(reference.value()),
            "errors": [str(error) for error in form.non_field_errors()],
            "dateErrors": _errors(form["date"]),
            "referenceErrors": _errors(reference),
        },
    }
