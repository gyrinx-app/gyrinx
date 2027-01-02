"""Confirm-action and status props for authoring deletion pages.

The deletion plan is built on the server. Django still owns the write,
the recorded task and the redirect to the outcome page.
"""

from django.template.defaultfilters import capfirst
from django.urls import reverse
from django.utils.formats import date_format

from n26.library.props.removals import _alert, _crumb, _page, removal_page

STATUS_TEMPLATE = "authoring/deletion.html"


def _said(words):
    return f"{capfirst(words)}."


def _named(holder):
    name = holder["name"]
    if holder.get("archived"):
        return f"{name} (Archived)"
    return name


def _plan_alerts_and_sections(words, *, unused_body):
    alerts = []
    sections = []
    bullets = []
    notes = []
    refusals = words["refusals"]
    if refusals:
        alerts.append(_alert("error", "Something still holds it", ""))
        bullets.extend(_said(item) for item in refusals)
        notes.append("Nothing is deleted while any of these stands.")
        return alerts, sections, bullets, notes
    if words["counts"]:
        sections.append(
            {
                "title": "What goes",
                "lines": [
                    {
                        "label": capfirst(kind),
                        "value": str(count),
                        "muted": False,
                    }
                    for kind, count in words["counts"]
                ],
            }
        )
    if words["lines"]:
        lines_words = words["lines_words"]
        sections.append(
            {
                "title": lines_words["title"],
                "note": lines_words["description"],
                "lines": [
                    {
                        "label": _named(line),
                        "value": (
                            f"{line['owner']} · {line['fighters']}"
                            if line["fighters"]
                            else line["owner"]
                        ),
                        "muted": False,
                    }
                    for line in words["lines"]
                ],
            }
        )
    if words["test_campaigns"]:
        sections.append(
            {
                "title": "Test campaigns that go with it",
                "note": (
                    "Each is run by staff and every gang in it is a test gang. "
                    "It is deleted whole: its log, its battles, its assets, and "
                    "the campaign type and pack of its own."
                ),
                "lines": [
                    {
                        "label": _named(campaign),
                        "value": (
                            f"{campaign['owner']} · {campaign['holds']}"
                            if campaign["holds"]
                            else campaign["owner"]
                        ),
                        "muted": False,
                    }
                    for campaign in words["test_campaigns"]
                ],
            }
        )
    if words["test_gangs"]:
        sections.append(
            {
                "title": "Test gangs that go with it",
                "note": (
                    "Each is owned by staff and shares no campaign or battle "
                    "with a player's gang. It is deleted whole: its models, its "
                    "gear, its ledger and its history."
                ),
                "lines": [
                    {
                        "label": _named(gang),
                        "value": (
                            f"{gang['owner']} · {gang['holds']}"
                            if gang["holds"]
                            else gang["owner"]
                        ),
                        "muted": False,
                    }
                    for gang in words["test_gangs"]
                ],
            }
        )
    if unused_body and not (
        words["test_gangs"] or words["test_campaigns"] or words["lines"]
    ):
        alerts.append(_alert("info", "Nothing else holds it", unused_body))
    return alerts, sections, bullets, notes


def thing_delete_page(request, *, kind, thing, label, verbose_name, back, words):
    lead = f"For good: the {verbose_name} leaves the library"
    if words["test_gangs"] or words["test_campaigns"]:
        lead += ", and so do the test gangs holding it"
    if words["lines"] and not words["refusals"]:
        lead += ". The models that have it lose it"
    lead += ". You cannot undo this."
    unused = (
        f"No gang has it, no list offers it and no option brings it, "
        f"so only the {verbose_name} itself goes."
    )
    alerts, sections, bullets, notes = _plan_alerts_and_sections(
        words, unused_body=unused
    )
    page = _page(
        request,
        title=f"Delete {label}?",
        lead=lead,
        action=reverse("authoring-thing-delete", args=[kind, thing.pk]),
        submit_label=words["submit_label"],
        cancel_url=back,
        breadcrumbs=[
            _crumb("Content management", reverse("authoring-index")),
            _crumb(label, back),
            _crumb("Delete"),
        ],
        alerts=alerts,
    )
    page["sections"] = sections
    page["bullets"] = bullets
    page["notes"] = notes
    return page


def staged_delete_page(request, *, count, words):
    alerts, sections, bullets, notes = _plan_alerts_and_sections(words, unused_body="")
    page = _page(
        request,
        title="Delete everything staged?",
        lead=(
            "Every staged thing leaves the library, with the test gangs "
            "founded to check it. Live content is not touched. You cannot "
            "undo this."
        ),
        action=reverse("authoring-staged-delete"),
        submit_label=words["submit_label"],
        cancel_url=reverse("authoring-staged"),
        breadcrumbs=[
            _crumb("Content management", reverse("authoring-index")),
            _crumb("Staged content", reverse("authoring-staged")),
            _crumb("Delete everything staged"),
        ],
        alerts=alerts,
    )
    if count:
        page["sections"] = sections
        page["bullets"] = bullets
        page["notes"] = notes
    else:
        page["empty"] = "Nothing is staged, so there is nothing to delete."
    return page


def deletion_status_page(*, record, words, running, done, preview, report, error):
    if running:
        title = words["running"]
        lead = "Still running. This page reloads until it is done."
    elif done:
        title = words["done"]
        lead = "Everything below is done."
    else:
        title = words["failed"]
        lead = "Nothing was changed."
    asked_by = str(record.triggered_by) if record.triggered_by else "—"
    return {
        "title": title,
        "lead": lead,
        "refresh": running,
        "error": error or "",
        "sectionTitle": "What was done" if done else "What was asked",
        "lines": [_said(line) for line in (report or preview)],
        "asked": (
            f"Asked for by {asked_by}, {date_format(record.created, 'j M Y, H:i')}."
        ),
        "breadcrumbs": [
            _crumb("Content management", reverse("authoring-index")),
            _crumb("Deletion"),
        ],
    }


def deletion_status_response(request, page):
    from django.shortcuts import render

    return render(
        request,
        STATUS_TEMPLATE,
        {"page": page, "head_title": "Deletion"},
    )


# Re-export so views can keep one import path for confirm pages.
confirm_page = removal_page
