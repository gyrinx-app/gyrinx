"""Staff editing for one ally. The URL selects the list and entry to edit."""

from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponseBadRequest
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import capfirst

from n26.flags import ALLIANCES, enabled
from n26.library import authoring
from n26.library.forms import generate_form
from n26.library.models import (
    AllianceInput,
    AllianceOffer,
    AllianceRule,
    AllianceTerms,
    FighterGroup,
    FighterGroupLine,
    HirePolicy,
)
from n26.library.specs import specs

SECTIONS = {
    "terms": "Terms",
    "formation": "Formation choices",
    "benefits": "Benefits",
    "drawbacks": "Drawbacks",
}
SIDES = {"benefits": AllianceRule.Side.BENEFIT, "drawbacks": AllianceRule.Side.DRAWBACK}


def available(request):
    """One feature check shared by both navigation menus and the page."""
    if not hasattr(request, "_alliance_authoring"):
        request._alliance_authoring = enabled(ALLIANCES, request.user)
    return request._alliance_authoring


def hidden_models(request):
    if available(request):
        return ()
    return (
        AllianceOffer,
        AllianceTerms,
        AllianceRule,
        AllianceInput,
        FighterGroup,
        FighterGroupLine,
        HirePolicy,
    )


def _detail(kind, content):
    return reverse("authoring-detail", args=[kind, content.pk])


def _members(terms):
    return (
        terms.pick.listed_on.outside_campaign_packs()
        .filter(
            archived=False,
            pack_id=terms.pack_id,
            picklist__archived=False,
            picklist__pack_id=terms.pack_id,
        )
        .select_related("picklist")
    )


def _publication(terms):
    """Show the dependencies in release order, including separately staged lines."""
    rows = []

    def add(kind, label, item, *, member=None):
        rows.append(
            {
                "label": label,
                "name": str(item),
                "url": _detail(kind, item),
                "status": "Archived"
                if item.archived
                else "Staged"
                if item.staged or (member and member.staged)
                else "Live",
                "release": str(member.pk)
                if member and member.staged and not item.staged and not terms.staged
                else "",
            }
        )

    if terms.group_id:
        add("fighter-group", "Delegation", terms.group)
    if terms.pick.staged:
        add("pickable", "Alliance pick", terms.pick)
    members = list(_members(terms))
    for member in members:
        add("picklist", "Picklist entry", member.picklist, member=member)
    offers = AllianceOffer.objects.filter(
        slot__picklist_id__in=[m.picklist_id for m in members],
        pack_id=terms.pack_id,
        archived=False,
    ).select_related("slot")
    for offer in offers:
        add("alliance-offer", "Offer", offer)
    return {"rows": rows, "hasList": bool(members), "hasOffer": bool(offers)}


def _release_member(terms, key):
    current = AllianceTerms.objects.select_for_update().get(pk=terms.pk)
    if current.staged:
        raise ValidationError("Put the terms live before adding the ally to the list.")
    current.check_complete()
    members = _members(current).select_for_update(of=("self",))
    selected = next((row for row in members if str(row.pk) == key), None)
    if not selected or selected.picklist.staged:
        raise ValidationError("Choose a current entry on a live picklist.")
    authoring.put_live(selected)


def _entries(terms, section):
    if section == "formation":
        return list(terms.active_inputs())
    if section in SIDES:
        return list(
            terms.rules.filter(archived=False, side=SIDES[section]).select_related(
                "action"
            )
        )
    return []


def _row(entry, path):
    row = {
        "name": str(entry),
        "position": entry.position,
        "url": f"{path}&entry={entry.pk}",
    }
    if isinstance(entry, AllianceRule):
        row.update(
            detail=entry.summary,
            timing=entry.get_timing_display() if entry.timing else "",
        )
        if entry.action_id:
            row.update(
                link=_detail("action", entry.action), linkLabel=str(entry.action)
            )
    else:
        row.update(detail=entry.get_kind_display())
        if entry.slot_id:
            row.update(link=_detail("slot", entry.slot), linkLabel=str(entry.slot))
        elif entry.power_picklist_id:
            row.update(
                link=_detail("picklist", entry.power_picklist),
                linkLabel=str(entry.power_picklist),
            )
    return row


def _form(terms, section, entries, editing, data):
    if section == "terms":
        form = generate_form(specs()["create_alliance_terms"]).opened_on(terms, data)
    else:
        form = _part_form(terms, section, entries, editing, data)
    for field in form.fields.values():
        if isinstance(field, forms.ModelChoiceField):
            field.queryset = field.queryset.filter(
                pack_id=terms.pack_id, archived=False
            )
    return form


def _part_form(terms, section, entries, editing, data):
    formation = section == "formation"
    cls = generate_form(
        specs()["add_alliance_input" if formation else "add_alliance_rule"]
    )
    if editing:
        form = cls.opened_on(editing, data)
    else:
        position = entries[-1].position + 1 if entries else 1
        form = cls(data, carrier=terms, initial={"position": position, "kind": "slot"})
    grants = terms.pick.modifiers.filter(archived=False)
    if formation:
        targets = form.fields["target"]
        targets.queryset = targets.queryset.filter(terms=terms, archived=False).exclude(
            pk=getattr(editing, "pk", None)
        )
        offered = form.fields["slot"]
        others = [row for row in entries if row != editing]
        offered.queryset = offered.queryset.filter(
            pk__in=grants.values("adds_assignable__slot_id"), hidden=False
        ).exclude(pk__in=[row.slot_id for row in others if row.slot_id])
        offered.error_messages["invalid_choice"] = (
            "Choose another slot. This one is unavailable or already in use."
        )
        used = {row.purpose for row in others if row.purpose}
        purpose = form.fields["purpose"]
        purpose.choices = [
            (key, label) for key, label in purpose.choices if key not in used
        ]
        purpose.error_messages["invalid_choice"] = (
            "Choose another purpose. This one is unavailable or already in use."
        )
    else:
        # The active list owns the side, including on a forged POST.
        form.initial["side"] = SIDES[section]
        form.fields["side"].disabled = True
        offered = form.fields["action"]
        offered.queryset = offered.queryset.filter(
            pk__in=grants.values("adds_assignable__action_id")
        )
    return form


def _field(bound):
    field = bound.field
    value = bound.value()
    props = {
        "key": bound.name,
        "name": bound.html_name,
        "id": bound.auto_id,
        "label": capfirst(str(bound.label)),
        "help": str(field.help_text),
        "required": field.required,
        "errors": list(bound.errors),
        "kind": "text",
        "value": str(value) if value is not None else "",
        "maxLength": getattr(field, "max_length", None),
    }
    if isinstance(field, forms.BooleanField):
        props.update(kind="checkbox", checked=bool(value))
    elif isinstance(field, forms.IntegerField):
        props.update(kind="number", min=field.min_value, max=field.max_value)
    elif isinstance(field.widget, forms.Textarea):
        props.update(kind="textarea")
    elif isinstance(field.widget, forms.Select):
        options = [
            {"value": str(key), "label": str(label)} for key, label in field.choices
        ]
        props.update(kind="select", options=options)
        if field.widget.allow_multiple_selected:
            props.update(kind="multiple", selected=[str(item) for item in value or ()])
    return props


def terms_page(request, pk):
    """Called by the staff-only detail dispatcher."""
    terms = get_object_or_404(
        AllianceTerms.objects.select_related("pick", "group", "pack"),
        pk=pk,
        archived=False,
    )
    section = request.GET.get("section", "terms")
    if section not in SECTIONS:
        raise Http404
    entries = _entries(terms, section)
    editing = None
    if key := request.GET.get("entry"):
        editing = next((row for row in entries if str(row.pk) == key), None)
        if not editing:
            raise Http404
    url = _detail("alliance-terms", terms)
    path = f"{url}?{urlencode({'section': section})}"
    act = request.POST.get("act")
    form = _form(
        terms, section, entries, editing, request.POST if act == "save" else None
    )
    errors = []
    if request.method == "POST":
        try:
            with transaction.atomic():
                if act == "save":
                    if form.is_valid():
                        if section == "terms":
                            authoring.replace_alliance_terms(terms, **form.cleaned_data)
                        elif editing:
                            form.apply_to(editing)
                        else:
                            form.spec.verb(terms, **form.verb_data())
                        messages.success(request, "Saved.")
                        return redirect(path)
                elif act in ("stage", "put_live"):
                    if act == "stage":
                        authoring.stage(terms)
                    else:
                        authoring.put_live(terms)
                    return redirect(path)
                elif act == "release_member" and section == "terms":
                    _release_member(terms, request.POST.get("member"))
                    messages.success(request, "The picklist entry is live.")
                    return redirect(path)
                elif act == "remove" and editing:
                    authoring.remove_alliance_part(editing)
                    messages.success(request, "Entry removed.")
                    return redirect(path)
                else:
                    return HttpResponseBadRequest("Choose an available action.")
        except ValidationError as error:
            if act == "save":
                from n26.library.views import _refuse_content_form

                _refuse_content_form(form, error)
            else:
                errors.extend(error.messages)
        except IntegrityError:
            errors.append("Check the selected entries and try again.")

        # A rollback leaves submitted values on the objects. Keep them in
        # the form only, and show the saved publication state and entries.
        terms.refresh_from_db()
        entries = _entries(terms, section)

    return render(
        request,
        "authoring/alliance_terms.html",
        {
            "kind": "alliance-terms",
            "page_title": str(terms),
            "editor": {
                "csrfToken": get_token(request),
                "staged": terms.staged,
                "pickUrl": _detail("pickable", terms.pick),
                "groupUrl": _detail("fighter-group", terms.group)
                if terms.group_id
                else "",
                "publication": _publication(terms) if section == "terms" else None,
                "tabs": [
                    {
                        "label": label,
                        "href": f"{url}?section={name}",
                        "current": name == section,
                    }
                    for name, label in SECTIONS.items()
                ],
                "section": section,
                "entries": [_row(row, path) for row in entries],
                "editing": str(editing) if editing else "",
                "path": path,
                "postUrl": f"{path}&entry={editing.pk}" if editing else path,
                "fields": [_field(field) for field in form if field.name != "side"],
                "errors": errors + list(form.non_field_errors()),
            },
        },
    )
