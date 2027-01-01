"""Edit a model's characteristics, skills, traits, notes and owned-content controls."""

from dataclasses import dataclass
from typing import NamedTuple

from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers

from n26.core.views.gangs import _confirmation_login
from n26.core.views.permissions import (
    _own_miniature_or_404,
    credits_href,
    link_model_cards,
    may_mark_status,
    may_see_founding,
    status_href,
    trade_points_href,
)
from n26.library.staged import sees_staged

#: Editable form sections mapped to their assignment fields.
EDITABLE_KINDS = {"subtypes": "subtype", "rules": "rule"}


@dataclass(frozen=True)
class _EditState:
    """Content offered, stored, granted, manually changed or fixed for one editable kind.

    Track provenance because clearing an owner addition archives it, while clearing
    inherited content requires a stored removal. Fixed purchased content cannot
    be cleared through these controls.
    """

    #: Current selectable content of this kind.
    offered: list
    #: Stored assignments by content key.
    stored: dict
    #: Stored owner additions by content key.
    own_adds: dict
    #: Gang-broadcast content keys applying to this model.
    gang_held: set
    #: Computed grant sources by content key.
    granted: dict
    #: Owner removal assignments by content key.
    removed: dict
    #: Content keys immune to removal while purchased assignments remain.
    fixed: set


def _edit_state(own, computed, field, *, include_staged=False):
    """Classify offered content and card provenance for an editable kind.

    Ignore suppressed assignments. Distinguish broadcast content, owner additions,
    computed grants, owner removals and content immune to removal.
    """
    from n26.core.effects import stands_whatever_happens
    from n26.core.models import Assignment, Reason
    from n26.core.views.skills import _key
    from n26.library.models.base import Content

    kind_class = Assignment._meta.get_field(field).related_model
    if not isinstance(kind_class, type) or not issubclass(kind_class, Content):
        raise TypeError(field)
    # Apply archive and staged-content discovery rules to editable choices.
    offered = list(kind_class.objects.selectable(include_staged=include_staged))
    stored, own_adds, gang_held = {}, {}, set()
    for node in own.all_nodes():
        if node.suppressed or node.assignment is None:
            continue
        if not isinstance(node.assignable, kind_class):
            continue
        key = _key(node.assignable)
        stored.setdefault(key, node.assignment)
        if node.broadcast:
            # A model-specific removal can suppress broadcast content only for this model.
            gang_held.add(key)
            continue
        entry = getattr(node.assignment, "ledger_entry", None)
        if entry is not None and entry.reason == Reason.EDITED:
            own_adds.setdefault(key, node.assignment)
    granted = {
        _key(contribution.thing): contribution.source
        for contribution in getattr(computed, f"{field}s")
    }
    removed = {
        _key(row.assignable): row
        for row in own.removals
        if isinstance(row.assignable, kind_class)
    }
    # Use the effects engine's removal rule so fixed controls match actual behaviour.
    fixed = {
        key
        for key, assignment in stored.items()
        if stands_whatever_happens(own, assignment.assignable)
    }
    return _EditState(
        offered=offered,
        stored=stored,
        own_adds=own_adds,
        gang_held=gang_held,
        granted=granted,
        removed=removed,
        fixed=fixed,
    )


def _edits_offer(own, computed, field, heading, *, include_staged=False):
    """Build current editable checkboxes and remaining searchable options.

    Keep owner removals visible for restoration. Granted content can be cleared
    through a stored removal; fixed purchased content has no clearable control.
    """
    from n26.core.render import ChoiceOffer, Choosable, ChoosableGroup
    from n26.core.views.skills import _key

    state = _edit_state(own, computed, field, include_staged=include_staged)
    current, rest = [], []
    for thing in state.offered:
        key = _key(thing)
        fixed_because = ""
        if key in state.fixed:
            # Direct purchased-content removal through equipment sale controls.
            fixed_because = "bought — sell it to take it away"
        if key in state.own_adds:
            detail = "added by you"
        elif key in state.removed:
            detail = "taken away by you"
        elif key in state.granted and key not in state.stored:
            detail = f"from {state.granted[key]}"
        elif key in state.gang_held:
            detail = "from the gang"
        else:
            detail = ""
        option = Choosable(
            key=key,
            name=str(thing),
            thing=thing,
            is_current=key in state.stored or key in state.granted,
            detail=detail,
            fixed_because=fixed_because,
        )
        if option.is_current or detail:
            current.append(option)
        else:
            rest.append(option)

    held = (
        ChoiceOffer(label="", groups=[ChoosableGroup(name=heading, options=current)])
        if current
        else None
    )
    return held, rest, bool(state.own_adds or state.removed)


#: Supported skill-tab values carried by the URL.
OWN_SETS, ALL_SETS = "their-sets", "all-sets"


def _skills_tabs(miniature, current):
    """Link the placed-or-held and complete skill offers through stable URL values."""
    here = reverse("n26-edit-fighter", args=[miniature.pk])
    return [
        {
            "label": "Their sets",
            "href": f"{here}?skills={OWN_SETS}",
            "current": current == OWN_SETS,
        },
        {
            "label": "All sets",
            "href": f"{here}?skills={ALL_SETS}",
            "current": current == ALL_SETS,
        },
    ]


def _skills_here(request, miniature):
    """Return a skills save to its supported tab on this model's edit page.

    Select only predefined route and tab values; never use submitted destinations
    directly in a link.
    """
    here = reverse("n26-edit-fighter", args=[miniature.pk])
    asked = request.POST.get("tab")
    for tab in (OWN_SETS, ALL_SETS):
        if asked == tab:
            return f"{here}?skills={tab}"
    return here


def _apply_edits(op, miniature, own, computed, field, ticked, *, include_staged=False):
    """Match an editable kind to the submitted checkboxes using current library content.

    Archive cleared owner additions and create removals for other cleared content.
    Restore re-ticked content by archiving its removal; add newly ticked content
    through the operation. Skip fixed content.
    """
    from n26.core.models import Reason
    from n26.core.views.skills import _key

    state = _edit_state(own, computed, field, include_staged=include_staged)
    added, taken, restored = [], [], []
    for thing in state.offered:
        key = _key(thing)
        if key in state.fixed:
            # Fixed boxes submit no value; do not interpret their absence as a removal.
            continue
        shown = key in state.stored or key in state.granted
        if key in ticked:
            if key in state.removed and not shown:
                op.remove(state.removed[key], note="restored")
                restored.append(str(thing))
            elif not shown and key not in state.removed:
                op.assign(thing, miniature=miniature, paid=0, reason=Reason.EDITED)
                added.append(str(thing))
        elif key in state.own_adds:
            op.remove(state.own_adds[key])
            if key in state.granted and key not in state.removed:
                # Clearing an owner addition must also suppress a simultaneous grant.
                op.take_away(miniature, thing)
            taken.append(str(thing))
        elif shown and key not in state.removed:
            op.take_away(miniature, thing)
            taken.append(str(thing))
    return added, taken, restored


def link_model_card(
    gang,
    miniature,
    own,
    computed,
    host,
    *,
    back,
    among=None,
    dismissal_at=None,
    choice_back=None,
    rank_summaries=None,
    amount_dialog=False,
):
    """Build a model card and link controls consistently across Edit, Equip and Options.

    Use host.at for equipment panels and back for counters. Options keeps its own picker return address.
    Amount-dialog controls require explicit opt-in by pages hosting that dialog.
    Reuse collection data through among and dismissal state through dismissal_at.
    """
    from n26.core.access import model_collections
    from n26.core.alliance_display import managed_choices
    from n26.core.owned import with_query
    from n26.core.render import build_model_card
    from n26.core.views.choose import link_slots, settle_dismissed
    from n26.core.views.owned import link_counters, link_possession_actions
    from n26.core.views.skills import link_skills

    # Keep separate owned assignments so each equipment menu targets one copy.
    card = build_model_card(
        miniature,
        card=own,
        computed=computed,
        collapse_repeats=False,
        rank_summaries=rank_summaries,
        open_lasting_effects=True,
        managed=managed_choices(gang, computed, for_owner=True, offers=False),
    )
    dismissal_at = back if dismissal_at is None else dismissal_at
    settle_dismissed(
        gang,
        *_dismissal_holders(miniature, card),
        hide_only=_dismissal_hidden(miniature, card),
    )
    from n26.core.hire_policy import equipment_is_fixed

    card.equipment_fixed = equipment_is_fixed(miniature)
    link_slots(gang, card, back=choice_back or back, dismiss_back=dismissal_at)
    link_skills(card, among=model_collections() if among is None else among)
    link_counters(card, back=back)
    if any(line.is_xp and line.href for line in card.counters):
        from n26.core.hire_policy import xp_restricted_ids

        if str(miniature.pk) in xp_restricted_ids(gang):
            for line in card.counters:
                if line.is_xp:
                    line.href = ""
    # Only pages with the amount-dialog host opt into counter pencil controls.
    if amount_dialog:
        for line in card.counters:
            if line.href:
                line.adjust_href = with_query(line.href, back=back)
    if not card.equipment_fixed:
        link_possession_actions(card, host, refunds=not gang.credits_unlimited)
    # Preserve dismissal state on Options even when other controls return to Edit.
    if dismissal_at.split("?")[0] == reverse("n26-edit-fighter", args=[miniature.pk]):
        addresses = edit_dialog_addresses(miniature, dismissal_at)
        if card.skills_href:
            card.skills_href = f"{addresses.back}#n26-skills-box"
        card.base_rating_href = addresses.rating
        card.rename_href = addresses.rename
    return card


class CardScreen(NamedTuple):
    """Supported card-surface navigation state and whether it hosts equipment dialogs."""

    #: Whether equipment dialogs can open on this surface; otherwise use Edit.
    hosts_dialogs: bool
    #: Shareable navigation keys retained after a card action, excluding open dialogs.
    carries: tuple[str, ...]


#: Supported card routes and navigation keys.
#: Edit retains skills and dismissed state; Equip retains its listing state;
#: Options retains dismissal state while equipment actions return to Edit.
CARD_SCREENS = {
    "n26-edit-fighter": CardScreen(hosts_dialogs=True, carries=("skills", "dismissed")),
    "n26-equip": CardScreen(
        hosts_dialogs=True, carries=("list", "section", "owned", "dismissed")
    ),
    "n26-fighter-options": CardScreen(hosts_dialogs=False, carries=("dismissed",)),
}


def card_screen(miniature, back):
    """Validate a posted card source and rebuild its address from supported routes and keys.

    Require this model's identifier and one CARD_SCREENS route. Drop unsupported
    query parameters and ignore the supplied origin. Return (address, host_at),
    falling back to Edit for unknown, malformed or unrelated sources.
    """
    from urllib.parse import parse_qsl, urlencode, urlsplit

    from django.urls import Resolver404, resolve

    edit = reverse("n26-edit-fighter", args=[miniature.pk])
    try:
        parts = urlsplit(back or "")
        match = resolve(parts.path)
    except ValueError, Resolver404:
        # Malformed or unresolved source URLs fall back to Edit without an error.
        return edit, edit
    screen = CARD_SCREENS.get(match.url_name)
    if screen is None or match.kwargs.get("pk") != str(miniature.pk):
        return edit, edit
    address = reverse(match.url_name, args=[miniature.pk])
    kept = [
        (key, value) for key, value in parse_qsl(parts.query) if key in screen.carries
    ]
    if kept:
        address = f"{address}?{urlencode(kept)}"
    return address, (address if screen.hosts_dialogs else edit)


class EditDialogAddresses(NamedTuple):
    back: str
    rating: str
    rename: str


def edit_dialog_addresses(miniature, at=None):
    """Build rename and rating URLs retaining validated Edit-page state."""
    from urllib.parse import urlencode

    edit = reverse("n26-edit-fighter", args=[miniature.pk])
    back, _ = card_screen(miniature, at)
    if back.split("?")[0] != edit:
        back = edit
    state = {"at": back} if back != edit else {}
    rating = reverse("n26-base-rating", args=[miniature.pk])
    if state:
        rating = f"{rating}?{urlencode(state)}"
    rename = reverse("n26-rename-fighter", args=[miniature.pk])
    return EditDialogAddresses(
        back, rating, f"{rename}?{urlencode({'back': 'edit', **state})}"
    )


def dialog_url(back, **state):
    from urllib.parse import urlencode

    return f"{back}{'&' if '?' in back else '?'}{urlencode(state)}"


def request_edit_dialog_addresses(request, miniature):
    return edit_dialog_addresses(
        miniature,
        request.headers.get("HX-Current-URL")
        or request.GET.get("at")
        or request.get_full_path(),
    )


def _dismissal_holders(miniature, card):
    """Collect dismissed choices only on live models' edit cards."""
    from n26.core.status import Status

    return [] if miniature.status == Status.DEAD else [card]


def _dismissal_hidden(miniature, card):
    """Hide dismissed choices without restoration controls on dead models."""
    from n26.core.status import Status

    return [card] if miniature.status == Status.DEAD else []


def action_panel_context(miniature, own, computed, *, counter_tracking_active=None):
    """Build shared action-flow and history props for Edit, Equip and partial updates."""
    from n26.core.action_flow import action_panels
    from n26.core.counter_tracking import is_active as counter_tracking_is_active
    from n26.core.views.action_flows import link_action_panels, split_action_panels

    if counter_tracking_active is None:
        counter_tracking_active = counter_tracking_is_active()
    flows, history = split_action_panels(
        link_action_panels(
            miniature,
            action_panels(
                miniature,
                card=own,
                computed=computed,
                counter_tracking_active=counter_tracking_active,
            ),
        )
    )
    return {
        "action_panels": flows,
        "action_history_panels": history,
    }


def render_card_update(
    request, miniature, at, *, close_counter_dialog=False, announce_counter=""
):
    """Rebuild a model card and its relevant partial-update sections.

    Validate at through card_screen before linking returned controls. Reuse one
    computed card and load progression or action sections only where displayed.
    """
    from n26.core.card import build_card, build_modifier_index, carriers
    from n26.core.effects import compute
    from n26.core.owned import EquipHost
    from n26.core.progression import progression_for
    from n26.core.result_history import result_history
    from n26.core.views.htmx import with_toasts

    gang = miniature.membership.gang
    own = build_card(miniature, with_statlines=True, with_options=True)
    index = build_modifier_index(carriers(own))
    computed = compute(own, index)
    # Derive equipment action destinations from the validated source surface.
    back, host_at = card_screen(miniature, at)
    host = EquipHost.fighter(gang, own, miniature, host_at)
    on_edit = back.split("?")[0] == reverse("n26-edit-fighter", args=[miniature.pk])
    on_equip = back.split("?")[0] == reverse("n26-equip", args=[miniature.pk])
    progression = (
        progression_for(miniature, card=own, computed=computed) if on_edit else None
    )
    card = link_model_card(
        gang,
        miniature,
        own,
        computed,
        host,
        back=back,
        rank_summaries=progression.summaries if progression is not None else None,
        amount_dialog=on_edit,
    )
    link_model_cards(gang, [card], request.user)
    if announce_counter:
        # Announce the displayed counter total, including computed contributions.
        announced = next(
            (line for line in card.counters if line.assignment_id == announce_counter),
            None,
        )
        if announced is not None:
            messages.success(request, f"{announced.name} is now {announced.value}.")

    response = render(
        request,
        "n26/includes/model_card_update.html",
        {
            "card": card,
            "miniature": miniature,
            "progression": progression,
            **({"result_history": result_history(miniature)} if on_edit else {}),
            **(
                action_panel_context(miniature, own, computed)
                if on_edit or on_equip
                else {}
            ),
            "update_action_panels": on_edit or on_equip,
            "update_progression_status": on_edit,
            "update_progression_history": on_edit,
            "update_dismissed_choices": on_edit,
            "close_counter_dialog": close_counter_dialog,
            "status_href": (
                status_href(gang, miniature, back="edit")
                if may_mark_status(gang, request.user)
                else ""
            ),
        },
    )
    return with_toasts(request, response)


@never_cache
@vary_on_headers("Accept")
@_confirmation_login
def base_rating(request, pk):
    """Edit the owned model's hire-rating contribution or remove its override."""
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.fighter_details import change_detail, recall_removed_detail
    from n26.core.fighter_edit_commands import wants_fighter_json
    from n26.core.forms import BaseRatingForm
    from n26.core.operations import Refusal
    from n26.core.views.htmx import is_htmx, with_toasts

    as_json = wants_fighter_json(request)
    try:
        miniature = _own_miniature_or_404(request, pk)
    except Http404:
        if as_json and request.method == "POST":
            return recall_removed_detail(request, pk, "rating")
        raise
    gang = miniature.gang
    addresses = request_edit_dialog_addresses(request, miniature)
    back = addresses.back
    form = BaseRatingForm(
        request.POST if request.method == "POST" else None,
        initial={"rating": miniature.membership.ledger_entry.rating_contribution},
    )
    removing = request.POST.get("act") == "remove-override"
    if request.method == "POST" and (removing or form.is_valid()):
        try:
            change = change_detail(
                request,
                miniature,
                field="rating",
                value=None if removing else form.cleaned_data["rating"],
                as_json=as_json,
            )
            if isinstance(change, JsonResponse):
                return change
            miniature = change.miniature
            changed = change.changed
        except Refusal as refusal:
            form.add_error("rating" if as_json and not removing else None, str(refusal))
        else:
            if changed:
                record(request, N26Noun.MODEL, EventVerb.UPDATE, miniature, rating=True)
            messages.success(
                request,
                ("Base rating override removed." if removing else "Base rating saved.")
                if changed
                else "Nothing changed.",
            )
            if as_json:
                return change.response(request)
            if is_htmx(request):
                from n26.core.rating import read_rating_receipt
                from n26.core.render import roster, summarise_roster

                miniature.refresh_from_db()
                gang.refresh_from_db()
                response = render(
                    request,
                    "n26/includes/base_rating_saved.html",
                    {
                        "miniature": miniature,
                        "gang": gang,
                        "summary": summarise_roster(roster(gang)),
                        "rating_href": addresses.rating,
                        "rating_breakdown": read_rating_receipt(
                            miniature
                        ).popover_props(miniature.name),
                        "trade_points_href": trade_points_href(gang, request.user),
                        "credits_href": credits_href(gang, request.user),
                    },
                )
                response["HX-Replace-Url"] = back
                return with_toasts(request, response)
            return redirect(back)
    if as_json:
        return JsonResponse({"errors": dict(form.errors)}, status=422)
    if is_htmx(request):
        response = render(
            request,
            "n26/includes/base_rating_dialog.html",
            {
                "rating_dialog": _base_rating_dialog(request, miniature, form),
                "oob": True,
            },
        )
        response["HX-Replace-Url"] = dialog_url(back, rating=1)
        return response
    return render(
        request,
        "n26/base_rating.html",
        {
            "miniature": miniature,
            "gang": gang,
            "form": form,
            "back": back,
            "rating_page": _base_rating_page(request, miniature, form, back),
        },
    )


def _base_rating_page(request, miniature, form, back):
    from django.middleware.csrf import get_token

    field = form["rating"]
    entry = miniature.membership.ledger_entry
    default_rating = entry.rating_without_override
    gang = miniature.gang
    return {
        "title": "Override base rating",
        "sectionTitle": "Base rating",
        "breadcrumbs": [
            {"label": gang.name, "href": reverse("n26-gang", args=[gang.pk])},
            {"label": miniature.name, "href": back},
            {"label": "Override base rating"},
        ],
        "rating": "" if field.value() is None else str(field.value()),
        "errors": [str(error) for error in field.errors],
        "formErrors": [str(error) for error in form.non_field_errors()],
        "description": str(field.help_text),
        "cancelUrl": back,
        "defaultRating": default_rating,
        "hasOverride": entry.rating_contribution != default_rating,
        "csrfToken": get_token(request),
    }


def _base_rating_dialog(request, miniature, form=None):
    """Build controls for the editable hire contribution, excluding equipment rating."""
    from django.middleware.csrf import get_token

    from n26.core.fighter_details import detail_review
    from n26.core.forms import BaseRatingForm

    if form is None:
        form = BaseRatingForm(
            initial={"rating": miniature.membership.ledger_entry.rating_contribution}
        )
    field = form["rating"]
    entry = miniature.membership.ledger_entry
    default_rating = entry.rating_without_override
    addresses = request_edit_dialog_addresses(request, miniature)
    return {
        "value": str(field.value() if field.value() is not None else ""),
        "errors": list(field.errors),
        "formErrors": list(form.non_field_errors()),
        "description": str(field.help_text),
        "actionUrl": addresses.rating,
        "review": detail_review(miniature, "rating", default_rating=default_rating),
        "cancelUrl": addresses.back,
        "csrfToken": get_token(request),
        "returnFocusId": f"n26-rating-pencil-{miniature.pk}",
        "defaultRating": default_rating,
        "hasOverride": entry.rating_contribution != default_rating,
    }


@never_cache
def edit_fighter(request, pk):
    """Render one computed model and process independently submitted edit actions.

    Route every player-data change through an operation, including notes, lore,
    images and characteristics. Unknown POST actions write nothing.
    In-place saves return acknowledgements without replacing other editors.

    Use one card for displayed facts, skill selection and manual subtype or rule
    edits. Owner removals can be reset to restore content-derived facts.
    Characteristic validation errors retain submitted values.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.access import model_collections
    from n26.core.card import build_card, build_modifier_index, carriers
    from n26.core.departure import departure_for, protected_model_ids
    from n26.core.edit_revisions import edit_snapshot, edit_version
    from n26.core.effects import compute
    from n26.core.fighter_edit_commands import (
        CARD_ACTIONS,
        card_command,
        completed,
        recall_card_command,
        recall_card_receipt,
        refused,
        stale_detail,
        wants_fighter_json,
    )
    from n26.core.fighter_edit_versions import (
        check_fighter_details,
        save_fighter_details_version,
        stale_fighter_details,
    )
    from n26.core.forms import (
        FighterLoreForm,
        FighterNotesForm,
        PictureForm,
        statline_override_form_for,
    )
    from n26.core.images import MAX_PX, PORTRAIT
    from n26.core.operations import Refusal, operation
    from n26.core.owned import DIALOGS, EquipHost
    from n26.core.render import roster, summarise_roster
    from n26.core.views.gangs import _fighter_named
    from n26.core.views.htmx import is_htmx, stay_or_redirect
    from n26.core.views.owned import panel_response, selected_dialog
    from n26.core.views.skills import apply_ticks, skills_offer

    as_json = wants_fighter_json(request)
    if not request.user.is_authenticated:
        if as_json:
            return refused("Sign in again to edit this model.", status=401)
        return redirect_to_login(request.get_full_path())
    act = request.POST.get("act", "")
    try:
        miniature = _own_miniature_or_404(request, pk)
    except Http404:
        if as_json and request.method == "POST" and act in CARD_ACTIONS:
            return recall_card_command(request, pk, act)
        if (
            not as_json
            and request.method == "GET"
            and request.GET.get("departure") in ("delete", "refund")
        ):
            from n26.core.model_choice_recovery import target_for

            if target := target_for(pk, request.user, action="departure"):
                kind = "refund" if request.GET["departure"] == "refund" else "delete"
                return redirect(
                    reverse("n26-gang", args=[target.gang.pk], query={kind: pk})
                )
        if not as_json and request.method == "GET" and request.GET.get("recover"):
            return recall_card_receipt(request, pk)
        raise
    gang = miniature.membership.gang
    profile = miniature.membership.profile
    # Reuse staged-content access for every offered list and submitted selection.
    shown = sees_staged(request.user)
    # Omit characteristic controls when there is no profile defining their shape.
    statline_class = statline_override_form_for(profile) if profile else None
    statline_edit = None
    here = reverse("n26-edit-fighter", args=[miniature.pk])
    if as_json and request.method == "POST":
        identity = request.POST.get("recovery_key")
        if (
            identity is not None
            and identity != f"fighter-edit:{request.user.pk}:{miniature.pk}"
        ):
            return refused("Reload the model before saving changes.", status=409)
        if act in CARD_ACTIONS:
            return card_command(request, miniature, act)
        if act == "check-edit":
            return check_fighter_details(request, gang, pk)

    if request.method == "POST" and act == "track-progression":
        try:
            with operation(gang, actor=request.user) as op:
                miniature = _own_miniature_or_404(request, pk)
                if conflict := stale_fighter_details(
                    request, miniature, as_json=as_json
                ):
                    return conflict
                assignment = op.track_progression_counter(
                    miniature, request.POST.get("counter", "")
                )
                revision = save_fighter_details_version(miniature)
            messages.success(request, f"{assignment.counter} tracking started at 0.")
        except Refusal as refusal:
            if as_json:
                return refused(refusal.public_message)
            messages.error(request, str(refusal))
            return redirect(here)
        return completed(request, revision=revision) if as_json else redirect(here)
    elif request.method == "POST" and act == "statline":
        if statline_class is not None:
            statline_edit = statline_class.opened_on(miniature, request.POST)
            if statline_edit.is_valid():
                with operation(gang, actor=request.user) as op:
                    miniature = _own_miniature_or_404(request, pk)
                    if conflict := stale_fighter_details(
                        request, miniature, as_json=as_json
                    ):
                        return conflict
                    op.set_stats(miniature, statline_edit.changes())
                    revision = save_fighter_details_version(miniature)
                record(
                    request, N26Noun.MODEL, EventVerb.UPDATE, miniature, statline=True
                )
                messages.success(request, "Characteristics saved.")
                return (
                    completed(request, revision=revision) if as_json else redirect(here)
                )
            if as_json:
                return JsonResponse({"errors": dict(statline_edit.errors)}, status=422)
        elif as_json:
            return refused("Characteristics are no longer available for this model.")
    elif request.method == "POST" and act == "skills":
        try:
            with operation(gang, actor=request.user) as op:
                miniature = _own_miniature_or_404(request, pk)
                if conflict := stale_fighter_details(
                    request, miniature, as_json=as_json
                ):
                    return conflict
                own = build_card(miniature)
                index = build_modifier_index(carriers(own))
                selected, cleared = apply_ticks(
                    op,
                    miniature,
                    own,
                    compute(own, index),
                    set(request.POST.getlist("skills")),
                    include_staged=shown,
                )
                revision = save_fighter_details_version(miniature)
        except Refusal as refusal:
            if as_json:
                return refused(refusal.public_message)
            messages.error(request, str(refusal))
            return redirect(_skills_here(request, miniature))
        record(
            request,
            N26Noun.MODEL,
            EventVerb.UPDATE,
            miniature,
            selected=len(selected),
            cleared=len(cleared),
        )
        # Name selected and cleared content in the confirmation.
        moved = [
            phrase
            for phrase in (
                f"selected {', '.join(selected)}" if selected else "",
                f"lost {', '.join(cleared)}" if cleared else "",
            )
            if phrase
        ]
        messages.success(
            request,
            f"{miniature.name} {' and '.join(moved)}." if moved else "Skills saved.",
        )
        return (
            completed(request, revision=revision)
            if as_json
            else redirect(_skills_here(request, miniature))
        )
    elif request.method == "POST" and act in EDITABLE_KINDS:
        field = EDITABLE_KINDS[act]
        try:
            with operation(gang, actor=request.user) as op:
                miniature = _own_miniature_or_404(request, pk)
                if conflict := stale_fighter_details(
                    request, miniature, as_json=as_json
                ):
                    return conflict
                own = build_card(miniature)
                index = build_modifier_index(carriers(own))
                added, taken, restored = _apply_edits(
                    op,
                    miniature,
                    own,
                    compute(own, index),
                    field,
                    set(request.POST.getlist(act)),
                    include_staged=shown,
                )
                revision = save_fighter_details_version(miniature)
        except Refusal as refusal:
            if as_json:
                return refused(refusal.public_message)
            messages.error(request, str(refusal))
            return redirect(here)
        record(
            request,
            N26Noun.MODEL,
            EventVerb.UPDATE,
            miniature,
            edits=field,
            added=len(added),
            taken=len(taken),
            restored=len(restored),
        )
        # Confirm only actual changes; fixed content is neither removed nor reported lost.
        moved = [
            phrase
            for phrase in (
                f"gained {', '.join(added)}" if added else "",
                f"lost {', '.join(taken)}" if taken else "",
                f"got {', '.join(restored)} back" if restored else "",
            )
            if phrase
        ]
        messages.success(
            request,
            f"{miniature.name} {' and '.join(moved)}." if moved else "Saved.",
        )
        return completed(request, revision=revision) if as_json else redirect(here)
    elif request.method == "POST" and act == "reset-edits":
        field = request.POST.get("kind")
        if field in EDITABLE_KINDS.values():
            try:
                with operation(gang, actor=request.user) as op:
                    miniature = _own_miniature_or_404(request, pk)
                    if conflict := stale_fighter_details(
                        request, miniature, as_json=as_json
                    ):
                        return conflict
                    undone = op.reset_edits(miniature, field)
                    revision = save_fighter_details_version(miniature)
            except Refusal as refusal:
                if as_json:
                    return refused(refusal.public_message)
                messages.error(request, str(refusal))
                return redirect(here)
            record(
                request,
                N26Noun.MODEL,
                EventVerb.UPDATE,
                miniature,
                reset=field,
                undone=len(undone),
            )
            messages.success(
                request,
                f"{miniature.name}'s {field} edits are undone."
                if undone
                else "Nothing to reset.",
            )
        elif as_json:
            return refused("Select Subtypes or Special rules to reset.")
        return completed(request, revision=revision) if as_json else redirect(here)
    elif request.method == "POST" and act in {"notes", "lore"}:
        form = (FighterNotesForm if act == "notes" else FighterLoreForm)(request.POST)
        if not form.is_valid():
            if as_json:
                return JsonResponse({"errors": dict(form.errors)}, status=422)
            for field_errors in form.errors.values():
                for error in field_errors:
                    messages.error(request, str(error))
            return stay_or_redirect(request, here)

        with operation(gang, actor=request.user) as op:
            miniature = _own_miniature_or_404(request, pk)
            if as_json:
                snapshot = edit_snapshot(gang, miniature=miniature)
                if request.POST.get("revision") != snapshot.revisions[act]:
                    return stale_detail(snapshot, act)
            current = getattr(miniature, act)
            value = form.cleaned_data[act]
            if act == "notes":
                op.edit_notes(miniature, value)
            else:
                op.edit_lore(miniature, value)
            if as_json:
                revision = edit_snapshot(gang, miniature=miniature).revisions[act]
        if value != current:
            record(request, N26Noun.MODEL, EventVerb.UPDATE, miniature, **{act: True})
        messages.success(request, "Notes saved." if act == "notes" else "Lore saved.")
        if as_json:
            return completed(request, revision=revision)
        return stay_or_redirect(request, here)
    elif request.method == "POST" and act == "picture":
        form = PictureForm(request.POST, request.FILES, ratio=PORTRAIT)
        if form.is_valid():
            new_picture = bool(form.cleaned_data["image"])
            with operation(gang, actor=request.user) as op:
                miniature = _own_miniature_or_404(request, pk)
                if as_json:
                    snapshot = edit_snapshot(gang, miniature=miniature)
                    if request.POST.get("revision") != snapshot.revisions[act]:
                        return stale_detail(snapshot, act)
                dropped_picture = (
                    form.cleaned_data["remove_image"]
                    and bool(miniature.image)
                    and not new_picture
                )
                op.set_image(
                    miniature,
                    form.cleaned_data["image"],
                    clear=form.cleaned_data["remove_image"],
                )
                if as_json:
                    revision = edit_snapshot(gang, miniature=miniature).revisions[act]
            record(
                request,
                N26Noun.MODEL,
                EventVerb.UPDATE,
                miniature,
                image=new_picture or dropped_picture,
            )
            if new_picture:
                messages.success(request, "Picture saved.")
            elif dropped_picture:
                messages.success(request, "Picture removed.")
            else:
                messages.success(request, "Nothing changed.")
        else:
            if as_json:
                return JsonResponse({"errors": dict(form.errors)}, status=422)
            # Report upload validation errors on the destination page.
            for wrong in form.errors.get("image", []):
                messages.error(request, str(wrong))
        if as_json:
            return completed(
                request,
                imageUrl=miniature.image.url if miniature.image else "",
                revision=revision,
            )
        return redirect(here)
    elif request.method == "POST":
        if as_json:
            return refused("Select a model edit.")
        # Unknown POST actions must not fall through to an empty notes submission.
        return redirect("n26-edit-fighter", pk=miniature.pk)

    if statline_edit is None and statline_class is not None:
        statline_edit = statline_class.opened_on(miniature)

    writing = edit_snapshot(gang, miniature=miniature)
    miniature.notes = writing.subject.notes
    miniature.lore = writing.subject.lore
    miniature.image = writing.subject.image.name

    # Reuse one model card with option provenance for the page's facts, skills and owned-copy controls.
    own = build_card(miniature, with_statlines=True, with_options=True)
    index = build_modifier_index(carriers(own))
    computed = compute(own, index)
    from n26.core.progression import progression_for

    progression = progression_for(miniature, card=own, computed=computed)

    from n26.core.counter_tracking import is_active as counter_tracking_is_active
    from n26.core.result_history import result_history

    counter_tracking_active = counter_tracking_is_active()
    panels = action_panel_context(
        miniature, own, computed, counter_tracking_active=counter_tracking_active
    )
    panels["result_history"] = result_history(miniature)

    # Link equipment controls to this page's confirmation host.
    at, _ = card_screen(miniature, request.get_full_path())
    host = EquipHost.fighter(gang, own, miniature, at)

    renaming = _fighter_named(request, gang, "rename")
    if renaming is not None and renaming.pk != miniature.pk:
        renaming = None
    from n26.core.views.gangs import rename_dialog_props

    # Give rename priority over equipment dialogs so only one modal opens.
    dialog = None
    if not renaming and any(request.GET.get(kind) for kind in DIALOGS):
        dialog = selected_dialog(request, host)
        if (panel := panel_response(request, dialog, htmx=False)) is not None:
            return panel

    # Share the collection lookup between skill offers and the card's Skills control.
    sets = model_collections()
    skills = skills_offer(own, computed, sets, include_staged=shown)
    asked = request.GET.get("skills")
    # Default to All sets when the placed-or-held partition is empty; honour explicit supported tabs.
    tab = (
        asked
        if asked in (OWN_SETS, ALL_SETS)
        else (ALL_SETS if skills.own.is_empty else OWN_SETS)
    )
    skills_box = {
        "miniature": miniature,
        "edit_url": reverse("n26-edit-fighter", args=[miniature.pk]),
        # Omit the skills box only when the complete offer is empty.
        "skills": None
        if skills.everything.is_empty
        else (skills.own if tab == OWN_SETS else skills.everything),
        # Search only options outside the currently displayed skill partition.
        "skills_more": skills.rest if tab == OWN_SETS else [],
        "skills_tab": tab,
        "skills_tabs": _skills_tabs(miniature, tab),
    }

    # Return only the htmx skills box and update URL state before building other display sections.
    if request.method == "GET" and asked and is_htmx(request):
        answer = render(
            request, "n26/includes/skills_box.html", {**skills_box, "oob": True}
        )
        answer["HX-Replace-Url"] = request.get_full_path()
        return answer

    # Build the card from the existing model computation; load only the roster summary separately.
    card = link_model_card(
        gang,
        miniature,
        own,
        computed,
        host,
        back=request.get_full_path(),
        among=sets,
        rank_summaries=progression.summaries,
        amount_dialog=True,
    )
    link_model_cards(gang, [card], request.user)

    subtype_edits, subtype_more, subtype_edits_dirty = _edits_offer(
        own, computed, "subtype", "Subtypes", include_staged=shown
    )
    rule_edits, rule_more, rule_edits_dirty = _edits_offer(
        own, computed, "rule", "Special rules", include_staged=shown
    )

    # Load the gang's shared figures and roster summary for the header.
    members = roster(gang)
    may_mark = may_mark_status(gang, request.user)
    # The card already has every slot. Check live policies only when the
    # membership supplied a slot that could hold a recruitment role.
    has_role_slot = any(
        node.assignment is not None
        and node.assignment.slot_id is not None
        and node.assignment.caused_by_id == miniature.membership_id
        for node in own.all_nodes()
    )
    may_refund = not gang.credits_unlimited
    if not may_refund:
        try:
            may_refund = departure_for(miniature).refund[1] > 0
        except Refusal:
            may_refund = False
    from n26.core.allowances import missing_progression_counters
    from n26.core.views.trade_points import hire_time_context

    context = {
        "miniature": miniature,
        **(
            hire_time_context(gang, miniature, computed)
            if may_see_founding(gang, request.user)
            else {}
        ),
        "rating_dialog": _base_rating_dialog(request, miniature)
        if request.GET.get("rating") == "1" and not renaming
        else None,
        "gang": gang,
        "card": card,
        "progression": progression,
        **panels,
        "missing_progression_counters": missing_progression_counters(
            miniature, card=own, computed=computed
        )
        if counter_tracking_active
        else [],
        "summary": summarise_roster(members),
        "trade_points_href": trade_points_href(gang, request.user),
        "credits_href": credits_href(gang, request.user),
        # Status badges can open ransom; the menu item always opens manual status editing.
        "status_href": (status_href(gang, miniature, back="edit") if may_mark else ""),
        "mark_href": (
            status_href(gang, miniature, back="edit", ransom=False) if may_mark else ""
        ),
        # Generated models share their originating purchase and cannot be cloned independently.
        "may_clone": miniature.membership.caused_by_id is None,
        # Unlimited-credit gangs refund only founding trade points, including a generated model's originating purchase.
        "may_refund": may_refund,
        "may_leave": not has_role_slot
        or str(miniature.pk) not in protected_model_ids(gang),
        # Use the profile category's bare name for the displayed rank.
        "role": profile.category.name if profile and profile.category else "",
        "form": FighterNotesForm(initial={"notes": miniature.notes}),
        "lore_form": FighterLoreForm(initial={"lore": miniature.lore}),
        "edit_revisions": writing.revisions
        | {"details": edit_version(miniature, "details")},
        # Pass prepared characteristic cells rather than form internals to the display component.
        "statline_cells": statline_edit.cells() if statline_edit else None,
        # Share skill-box props between full pages and tab partials.
        **skills_box,
        # Hide empty edit sections and show Reset only for existing owner changes.
        "subtype_edits": subtype_edits,
        "subtype_more": subtype_more,
        "subtype_edits_dirty": subtype_edits_dirty,
        "rule_edits": rule_edits,
        "rule_more": rule_more,
        "rule_edits_dirty": rule_edits_dirty,
        "renaming": renaming,
        "rename_dialog": rename_dialog_props(request, renaming) if renaming else None,
        "dialog": dialog,
        # Use the server's crop constants for browser image controls too.
        "picture_shape": PORTRAIT,
        "picture_max": MAX_PX,
        "picture_url": miniature.image.url if miniature.image else "",
    }
    from n26.core.fighter_edit_display import fighter_edit_props

    props = fighter_edit_props(request, context, host)
    if as_json:
        return JsonResponse({"page": props})
    return render(
        request, "n26/fighter_edit.html", context | {"fighter_edit_props": props}
    )
