"""The owner's gang editor, including independent writing and image saves."""

import hashlib
import json
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.analytics import EventVerb, N26Noun, record
from n26.core.confirm_page import page_owner
from n26.core.edit_revisions import bump_edit_version, edit_snapshot, edit_version
from n26.core.forms import EditGangForm, GangLoreForm, GangNotesForm
from n26.core.images import LANDSCAPE, MAX_PX
from n26.core.navigation import gang_switcher, switcher_props
from n26.core.operations import NotEnoughCredits, Refusal, operation
from n26.core.views.permissions import _own_gang_or_404
from n26.core.widgets import rich_text_field_props


def _values(gang):
    return {
        "name": gang.name,
        "starting_credits": gang.starting_credits,
        "colour": gang.colour,
    }


def _revision(gang):
    # Include the figures used for affordability. A rejected budget cannot
    # become valid on delayed delivery after the gang loses value. Edits to
    # Notes, Lore or a picture still leave the General draft valid.
    data = (
        gang.pk,
        edit_version(gang, "general"),
        _values(gang),
        gang.wealth,
        gang.credits,
    )
    return hashlib.sha256(json.dumps(data, default=str).encode()).hexdigest()


def _base(request, gang, tab):
    return {
        "tab": tab,
        "viewer": str(request.user.pk),
        "action": reverse("n26-edit-gang", args=[gang.pk]),
        "csrfToken": get_token(request),
    }


def _general(request, gang, form=None):
    if form is None:
        form = EditGangForm(gang, initial=_values(gang))
    return {
        **_base(request, gang, "general"),
        "revision": _revision(gang),
        "cancelUrl": reverse("n26-gang", args=[gang.pk]),
        "name": _gang_field_value(form["name"]),
        "nameMaxLength": _name_max(form),
        "gangType": str(gang.gang_type),
        "budget": _gang_field_value(form["starting_credits"]),
        "wealth": gang.wealth,
        "credits": None if gang.credits_unlimited else gang.credits,
        "colour": _gang_field_value(form["colour"]),
        "errors": _gang_form_errors(form),
    }


class _Unchanged(Exception):
    """Leave the lock without settling a rejected or repeated operation."""


def _save_general(request, gang, form, *, as_json):
    previous = request.POST.get("revision")
    changed = False
    conflict = False
    terminal = False
    try:
        with operation(gang, actor=request.user) as op:
            # Refresh the whole row and clear the cached stash before the
            # form compares the submitted budget to current wealth.
            gang.refresh_from_db()
            if gang.owner_id != request.user.pk or gang.archived:
                raise Http404
            if (as_json or previous is not None) and previous != _revision(gang):
                # An interrupted save can be retried. A matching state needs
                # no second event, even if the original reply was lost.
                conflict = not (form.is_valid() and form.cleaned_data == _values(gang))
                raise _Unchanged
            if not form.is_valid():
                raise _Unchanged
            values = form.cleaned_data
            changed = values != _values(gang)
            op.rename_gang(values["name"])
            op.set_budget(values["starting_credits"])
            balance = gang.recompute_credits()
            if balance is not None and balance > 2147483647:
                form.add_error(
                    "starting_credits",
                    "This budget would leave too many credits in hand.",
                )
                raise _Unchanged
            gang.colour = values["colour"]
            bump_edit_version(gang, "general")
            gang.save(update_fields=["colour", "edit_versions", "modified"])
    except _Unchanged:
        gang.refresh_from_db()
        if conflict:
            message = "These settings changed before you saved."
            if as_json:
                return JsonResponse(
                    {
                        "code": "revision_conflict",
                        "previousRevision": previous,
                        "errors": {"__all__": [message]},
                        "current": _general(request, gang),
                    },
                    status=409,
                )
            form.add_error(None, message)
        elif form.is_valid():
            return _saved(request, gang, previous, as_json, changed=False)
        else:
            terminal = True
    except Refusal as error:
        # Settlement rolled back. This shortfall cannot change without
        # changing the budget or credits covered by the submitted revision.
        terminal = isinstance(error, NotEnoughCredits)
        gang.refresh_from_db()
        form.add_error(
            "starting_credits" if terminal else None,
            error.public_message,
        )
    else:
        if changed:
            record(
                request,
                N26Noun.GANG,
                EventVerb.UPDATE,
                gang,
                starting_credits=gang.starting_credits,
            )
        return _saved(request, gang, previous, as_json, changed=changed)
    if as_json:
        return JsonResponse(
            {
                "previousRevision": previous,
                "errors": _gang_form_errors(form),
                "terminal": terminal,
            },
            status=422,
        )
    return None


def _saved(request, gang, previous, as_json, *, changed):
    message = f"Saved {gang.name}." if changed else "These settings are already saved."
    if as_json:
        return JsonResponse(
            {
                "message": message,
                "previousRevision": previous,
                "form": _general(request, gang),
            }
        )
    messages.success(request, message)
    return redirect("n26-gang", pk=gang.pk)


def _writing(request, gang, notes_at, saved, notes_form):
    lore_form = GangLoreForm(initial={"lore": saved.subject.lore})
    return {
        **_base(request, gang, "notes"),
        "readUrl": notes_at,
        "recoveryKey": f"gang-edit:{request.user.pk}:{gang.pk}",
        "revisions": saved.revisions,
        "notes": rich_text_field_props(
            notes_form["notes"], description=notes_form.fields["notes"].help_text
        ),
        "lore": rich_text_field_props(
            lore_form["lore"], description=lore_form.fields["lore"].help_text
        ),
        "picture": {
            "id": "gang-image",
            "alt": f"A picture of {gang.name}",
            "ratio": str(LANDSCAPE),
            "maxPx": MAX_PX,
            "imageUrl": _gang_image_url(saved.subject),
        },
    }


def dismissed_panel(request, gang):
    return {
        **_base(request, gang, "dismissed"),
        "choices": [
            {
                "key": line.key,
                "dismissal": str(dismissal),
                "label": line.kind_label,
                "restoreHref": reverse("n26-restore-offer", args=[gang.pk, line.key]),
                "requestKey": str(uuid4()),
            }
            for line, dismissal in _dismissed_gang_choices(gang)
        ],
    }


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def edit_gang(request, pk):
    """Render one selected tab or return its state to the mounted editor."""
    as_json = (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    if not request.user.is_authenticated:
        if as_json:
            return JsonResponse(
                {"error": "Sign in again to edit this gang."}, status=401
            )
        return redirect_to_login(request.get_full_path())

    gang = _own_gang_or_404(request, pk)
    at = reverse("n26-edit-gang", args=[gang.pk])
    notes_at = f"{at}?tab=notes"
    tab = request.GET.get("tab", "general")
    if tab not in {"general", "notes", "dismissed"} or request.method == "POST":
        tab = "general"
    form = notes_form = None
    if request.method == "POST":
        action = request.POST.get("act")
        if action in {"notes", "lore", "picture"}:
            return _save_gang_detail(request, gang, action, notes_at, as_json)
        if as_json and action == "check-edit":
            return _check_gang_detail(request, gang)
        if action == "general" or (not action and not as_json):
            if as_json and not request.POST.get("revision"):
                return JsonResponse(
                    {"errors": {"__all__": ["Reload the editor before saving."]}},
                    status=422,
                )
            form = EditGangForm(gang, request.POST)
            response = _save_general(request, gang, form, as_json=as_json)
            if response is not None:
                return response
        elif as_json:
            return JsonResponse(
                {"errors": {"__all__": ["Choose a gang edit to save."]}}, status=422
            )
    if tab == "notes":
        saved = edit_snapshot(gang)
        if as_json and request.GET.get("panel") != "1":
            return JsonResponse(_gang_writing_state(saved))
        notes_form = GangNotesForm(initial={"notes": saved.subject.notes})
        props = _writing(request, gang, notes_at, saved, notes_form)
    elif tab == "dismissed":
        props = dismissed_panel(request, gang)
    else:
        if form is None:
            form = EditGangForm(gang, initial=_values(gang))
        props = _general(request, gang, form)
        if form.is_bound and "revision" in request.POST:
            props["revision"] = request.POST["revision"]
    if as_json:
        return JsonResponse(props)

    return render_gang_editor(request, gang, props, form=form, notes_form=notes_form)


def render_gang_editor(request, gang, props, *, form=None, notes_form=None):
    """Mount the selected editor panel with shared navigation and script URLs."""
    tab = props["tab"]
    tabs = edit_tabs(gang, tab)
    if tab == "trade-points":
        for item in tabs:
            if item["id"] == tab:
                item["href"] = props["visit"]["href"]
    props["page"] = {
        "name": gang.name,
        "gangHref": reverse("n26-gang", args=[gang.pk]),
        "owner": page_owner(gang.owner),
        "switcher": switcher_props(gang_switcher(request, gang), hotkey="f"),
        "tabs": tabs,
        "editorScripts": [
            static("n26/richtext.js"),
            static("tinymce/tinymce.min.js"),
            static("designsystem/vendor/cropper.min.js"),
        ],
    }
    return render(
        request,
        "n26/edit_gang.html",
        {
            "gang": gang,
            "form": form,
            "notes_form": notes_form,
            "edit_props": props,
            "edit_url": props["action"],
            "tab": tab,
            "edit_tabs": tabs,
        },
    )


def _name_max(form: forms.BaseForm) -> int:
    field = form.fields["name"]
    assert isinstance(field, forms.CharField)
    assert field.max_length is not None
    return field.max_length


def _gang_field_value(field):
    value = field.value()
    return "" if value is None else str(value)


def _gang_form_errors(form):
    return {name: list(errors) for name, errors in form.errors.items()}


def _gang_image_url(gang):
    return gang.image.url if gang.image else ""


def _check_gang_edit_owner(gang, actor, *fields):
    gang.refresh_from_db(fields=["owner", "archived", *fields])
    if gang.owner_id != actor.pk or gang.archived:
        raise Http404("No such gang")


def _gang_detail_state(snapshot, field):
    return {
        "revision": snapshot.revisions[field],
        **(
            {"imageUrl": _gang_image_url(snapshot.subject)}
            if field == "picture"
            else {field: getattr(snapshot.subject, field)}
        ),
    }


def _gang_writing_state(saved):
    return {
        "notes": saved.subject.notes,
        "lore": saved.subject.lore,
        "imageUrl": _gang_image_url(saved.subject),
        "revisions": saved.revisions,
    }


def _check_gang_detail(request, gang):
    from n26.core.edit_revisions import confirm_edit_version

    field = request.POST.get("field")
    expected = request.POST.get("revision")
    if field not in {"notes", "lore", "picture"} or not expected:
        return JsonResponse(
            {"errors": {"__all__": ["Choose a gang edit to check."]}}, status=422
        )
    with operation(gang, actor=request.user):
        _check_gang_edit_owner(gang, request.user, "edit_versions")
        unchanged, _ = confirm_edit_version(gang, field, expected)
        data = _gang_writing_state(edit_snapshot(gang))
    return JsonResponse({**data, "unchanged": unchanged})


def _save_gang_detail(request, gang, action, notes_at, json_requested):
    """Run one independent edit for the HTML and JSON transports."""
    from n26.core.forms import PictureForm
    from n26.core.views.htmx import stay_or_redirect

    if action == "picture":
        form = PictureForm(request.POST, request.FILES, ratio=LANDSCAPE)
    else:
        form = (GangNotesForm if action == "notes" else GangLoreForm)(request.POST)
    if not form.is_valid():
        if json_requested:
            return JsonResponse({"errors": _gang_form_errors(form)}, status=422)
        for error_list in form.errors.values():
            for message in error_list:
                messages.error(request, str(message))
        return stay_or_redirect(request, notes_at)

    with operation(gang, actor=request.user) as op:
        _check_gang_edit_owner(
            gang, request.user, "image" if action == "picture" else action
        )
        saved = edit_snapshot(gang)
        current = saved.revisions[action]
        expected = request.POST.get("revision")
        # Cached HTML forms can submit before the first save of this field.
        if expected != current and (expected or json_requested or current != "v2:0"):
            if not json_requested:
                messages.error(request, "Reload the editor before saving this change.")
                return stay_or_redirect(request, notes_at)
            label = {"notes": "Notes", "lore": "Lore", "picture": "The picture"}[action]
            return JsonResponse(
                {
                    "errors": {
                        "__all__": [
                            f"{label} changed. Review your draft before saving again."
                        ]
                    },
                    **_gang_detail_state(saved, action),
                },
                status=409,
            )
        if action == "picture":
            image = form.cleaned_data["image"]
            clear = form.cleaned_data["remove_image"]
            removed = bool(gang.image and clear and not image)
            op.set_gang_image(image, clear=clear)
            tracked = {"image": bool(image or removed)}
            if image:
                message = "Picture saved."
            elif removed:
                message = "Picture removed."
            else:
                message = "Nothing changed."
        else:
            if action == "notes":
                op.edit_gang_notes(form.cleaned_data["notes"])
                message = "Notes saved."
            else:
                op.edit_gang_lore(form.cleaned_data["lore"])
                message = "Lore saved."
            tracked = {action: True}
        if json_requested:
            result = {
                "message": message,
                **_gang_detail_state(edit_snapshot(gang), action),
            }
    record(request, N26Noun.GANG, EventVerb.UPDATE, gang, **tracked)
    if json_requested:
        return JsonResponse(result)
    messages.success(request, message)
    if action == "picture":
        return redirect(notes_at)
    return stay_or_redirect(request, notes_at)


def _dismissed_gang_choices(gang):
    """The gang's live dismissed choices, without loading its models or stash."""
    from n26.core.alliance_display import managed_choices
    from n26.core.card import (
        build_gang_cards,
        build_modifier_index,
        carriers,
        held_assets,
    )
    from n26.core.effects import compute
    from n26.core.models import DismissedOffer
    from n26.core.render import GANG_SLOT_HOST, choice_lines, hide_dismissed_choices

    card = build_gang_cards([gang], {gang.pk: held_assets(gang)})[gang.pk]
    computed = compute(card, build_modifier_index(carriers(card)))
    choices = choice_lines(
        computed, host=GANG_SLOT_HOST, managed=managed_choices(gang, computed)
    )
    dismissed = []
    ids = dict(DismissedOffer.objects.filter(gang=gang).values_list("slot_key", "pk"))
    hide_dismissed_choices(ids, choices, removed=dismissed)
    return [(line, ids[line.key]) for line in dismissed]


def edit_tabs(gang, current):
    """Build gang edit navigation, showing Trade Points only when relevant or already open."""
    at = reverse("n26-edit-gang", args=[gang.pk])
    tabs = [
        {
            "id": "general",
            "label": "General",
            "href": at,
            "current": current == "general",
        },
        {
            "id": "notes",
            "label": "Notes and Lore",
            "href": f"{at}?tab=notes",
            "current": current == "notes",
        },
        {
            "id": "trade-points",
            "label": "Trade Points",
            "href": reverse("n26-gang-trade-points", args=[gang.pk]),
            "current": current == "trade-points",
        },
        {
            "id": "dismissed",
            "label": "Dismissed choices",
            "href": f"{at}?tab=dismissed",
            "current": current == "dismissed",
        },
    ]

    from n26.core.built_in_actions import trading_post_visit_relevant

    if (
        current != "trade-points"
        and not trading_post_visit_relevant(gang)
        and not gang.visiting_trading_post
    ):
        tabs = [tab for tab in tabs if tab["id"] != "trade-points"]
    return tabs
