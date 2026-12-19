"""Owner-only management of a model's named equipment cards."""

from dataclasses import dataclass
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.assignment_set_forms import ModelCardForm, RemoveModelCardForm
from n26.core.assignment_sets import (
    change_model_card,
    equipment_for,
    equipment_revision,
    save_model_card,
)
from n26.core.assignment_sets import remove_model_card as remove_card
from n26.core.card import assemble, build_card, build_modifier_index, carriers
from n26.core.crews import ALL_EQUIPMENT
from n26.core.effects import compute
from n26.core.fields import to_ulid
from n26.core.model_card_display import model_card_props
from n26.core.models import Assignment, AssignmentSet, DismissedOffer, Miniature
from n26.core.progression import progression_summaries_for_cards
from n26.core.render import ModelCard, brought_in_by, build_model_card, hide_dismissed
from n26.core.views.permissions import _own_miniature_or_404


def _model(request, pk, miniature_pk):
    miniature = _own_miniature_or_404(request, miniature_pk)
    try:
        if miniature.gang.pk != to_ulid(pk):
            raise Http404("No such model")
    except ValueError, TypeError, ValidationError:
        raise Http404("No such model") from None
    return miniature


def _card(miniature, pk):
    try:
        return get_object_or_404(AssignmentSet, miniature=miniature, pk=pk)
    except ValidationError:
        raise Http404("No such model card") from None


def _back(miniature):
    return reverse(
        "n26-model-cards",
        kwargs={"pk": miniature.gang.pk, "miniature_pk": miniature.pk},
    )


@dataclass(frozen=True)
class _Selection:
    ids: set

    def selected_ids(self):
        return self.ids


@dataclass(frozen=True)
class NamedCard:
    name: str
    card: ModelCard
    id: str = ""
    note: str = ""
    #: Where the reader goes to act on the note.
    note_href: str = ""

    @property
    def warning(self):
        """Props for the warning icon beside the card's name."""
        return {
            "label": "Why this card needs attention",
            "paragraphs": [self.note],
            "tone": "warning",
            "cta": {"label": "Add a model card", "href": self.note_href},
        }


#: The rules limit one card to three weapon slots. A two-slot weapon takes
#: two; a grenade is wargear and takes none.
MOST_WEAPON_SLOTS_ON_A_CARD = 3


def _previews(miniature, assignment_sets):
    """Build equipment-card previews from one set of hydrated assignments."""
    base = build_card(miniature, with_statlines=True)
    own_rows = [
        node.assignment for node in base.all_nodes() if not node.broadcast
    ] + base.removals
    cards = [base] + [
        assemble(
            miniature,
            own_rows,
            assignment_set=_Selection({row.pk for row in named.selected_equipment}),
            broadcast=base.gang_card.shared_rows,
            gang_card=base.gang_card,
            stat_overrides=base.stat_overrides,
        )
        for named in assignment_sets
    ]
    index = build_modifier_index(carriers(base.gang_card, *cards))
    computed = [compute(card, index) for card in cards]
    ranks = progression_summaries_for_cards(
        (position, miniature, card, effects)
        for position, (card, effects) in enumerate(zip(cards, computed, strict=True))
    )
    brought = brought_in_by(
        Miniature.objects.filter(
            membership__caused_by__miniature_root=miniature,
            membership__archived=False,
        ).select_related("membership__profile")
    )
    dismissed = DismissedOffer.keys_for(miniature.gang)
    weapon_slots = sum(
        row.weapon.slots
        for row in own_rows
        if row.weapon_id is not None and not row.removes
    )
    previews = []
    for position, (named, card, effects) in enumerate(
        zip([None, *assignment_sets], cards, computed, strict=True)
    ):
        drawn = build_model_card(
            miniature,
            card=card,
            computed=effects,
            brought_in=brought,
            rank_summaries=ranks[position],
        )
        hide_dismissed(dismissed, drawn)
        # Previews have no edit controls or duplicate model/tab anchors.
        drawn.id = ""
        previews.append(
            NamedCard(
                name=named.name if named else ALL_EQUIPMENT,
                card=drawn,
                id=str(named.pk) if named else "",
                note=""
                if named or weapon_slots <= MOST_WEAPON_SLOTS_ON_A_CARD
                else (
                    "This model has more weapons than one card can hold. Add a "
                    "model card to use it in a battle."
                ),
                note_href=reverse(
                    "n26-model-card-create", args=[miniature.gang.pk, miniature.pk]
                ),
            )
        )
    return previews


def _project(card):
    return model_card_props(card, rename_href="", status_href="", mode="view")


def _collection(request, miniature, *, action="", current=None, form=None):
    named = list(
        miniature.assignment_sets.prefetch_related(
            Prefetch(
                "assignments",
                queryset=Assignment.objects.only("pk"),
                to_attr="selected_equipment",
            )
        )
    )
    if current is not None and current not in named:
        raise Http404("No such model card")
    version = equipment_revision(miniature)
    equipment = list(equipment_for(miniature))
    selected = {str(row.pk) for row in equipment}
    cards = _previews(miniature, named)
    gang = miniature.gang
    base = [gang.pk, miniature.pk]
    rows = []
    for row, card in zip(cards, [None, *named], strict=True):
        ids = (
            selected
            if not card
            else selected.intersection(str(item.pk) for item in card.selected_equipment)
        )
        rows.append(
            {
                "id": row.id,
                "name": row.name,
                "card": _project(row.card),
                "warning": row.warning if row.note else None,
                "selected": sorted(ids),
                "revision": card.modified.isoformat() if card else "",
                "editHref": reverse("n26-model-card-edit", args=[*base, row.id])
                if card
                else "",
                "removeHref": reverse("n26-model-card-remove", args=[*base, row.id])
                if card
                else "",
            }
        )

    page = {
        "href": _back(miniature),
        "createHref": reverse("n26-model-card-create", args=base),
        "viewer": str(request.user.pk),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"n26:model-cards:{request.user.pk}:{miniature.pk}",
        "gangName": gang.name,
        "gangHref": reverse("n26-gang", args=[gang.pk]),
        "modelName": miniature.name,
        "modelHref": reverse("n26-edit-fighter", args=[miniature.pk]),
        "equipmentRevision": version,
        "equipment": [
            {"id": str(item.pk), "name": str(item.weapon or item.wargear)}
            for item in equipment
        ],
        "cards": rows,
        "action": action,
        "current": str(current.pk) if current else "",
        "draft": None,
    }
    if form is not None and form.is_bound:
        page["draft"] = {
            "name": form.data.get("name", current.name if current else ""),
            "selected": request.POST.getlist("assignments"),
            "revision": form.data.get("revision", ""),
            "errors": {key: list(messages) for key, messages in form.errors.items()},
        }
    return page, cards


def _render(request, miniature, **kwargs):
    page, cards = _collection(request, miniature, **kwargs)
    if (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return JsonResponse(page)
    return render(
        request,
        "n26/model_cards.html",
        {
            "miniature": miniature,
            "gang": miniature.gang,
            "cards": cards,
            "form": kwargs.get("form"),
            "page": page,
        },
    )


@dataclass(frozen=True)
class _Draft:
    selected_equipment: list
    name: str = ""
    pk: str = ""


def _preview(request, miniature):
    version = equipment_revision(miniature)
    equipment = list(equipment_for(miniature))
    ids = set(request.GET.getlist("assignments"))
    selected = [item for item in equipment if str(item.pk) in ids]
    if version != request.GET.get("equipment_revision") or len(selected) != len(ids):
        page, _ = _collection(request, miniature)
        return JsonResponse(
            {
                "page": page,
                "error": "This model’s equipment changed. Review the new choices before saving.",
            },
            status=409,
        )
    # Use the same assembly, modifiers and rank summaries as a saved card.
    _, draft = _previews(miniature, [_Draft(selected)])
    return JsonResponse(
        {
            "href": _back(miniature),
            "viewer": str(request.user.pk),
            "equipmentRevision": version,
            "selected": sorted(ids),
            "card": _project(draft.card),
        }
    )


@login_required
def _read(request, pk, miniature_pk):
    miniature = _model(request, pk, miniature_pk)
    if (
        request.GET.get("preview") == "1"
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return _preview(request, miniature)
    return _render(request, miniature)


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "HEAD", "POST"])
def model_cards(request, pk, miniature_pk):
    if request.method != "POST":
        return _read(request, pk, miniature_pk)
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in again to save this change."}, status=401)
    miniature = _model(request, pk, miniature_pk)
    action = request.POST.get("action")
    if action not in ("create", "edit", "remove"):
        return JsonResponse({"error": "Choose a model card action."}, status=400)
    try:
        key = UUID(request.POST.get("request_key", ""))
        card = request.POST.get("card", "")
        if action == "create" and card:
            raise ValueError
        card_id = None if action == "create" else to_ulid(card)
    except ValueError, TypeError:
        return JsonResponse(
            {"error": "Reload the model cards before saving."}, status=400
        )
    try:
        result = change_model_card(
            miniature,
            actor=request.user,
            action=action,
            card_id=card_id,
            request_key=key,
            data=request.POST,
        )
    except ValidationError:
        # A gang can change owner or a model can leave while this request waits for the lock.
        raise Http404("No such model") from None
    miniature = _model(request, pk, miniature_pk)
    page, _ = _collection(request, miniature)
    response = {**result, "requestKey": request.POST["request_key"], "page": page}
    if result.get("status") == 200 and action != "remove":
        saved = next(
            (item for item in page["cards"] if item["id"] == result["card"]), None
        )
        if not saved or saved["revision"] != result["revision"]:
            response["warning"] = (
                "Your save succeeded, but the card has since changed. The latest cards are shown."
            )
    return JsonResponse(response, status=result["status"])


@never_cache
@vary_on_headers("Accept")
@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def edit_model_card(request, pk, miniature_pk, set_pk=None):
    miniature = _model(request, pk, miniature_pk)
    named = _card(miniature, set_pk) if set_pk is not None else None
    form = ModelCardForm(
        request.POST if request.method == "POST" else None,
        miniature=miniature,
        assignment_set=named,
    )
    if request.method == "POST" and form.is_valid():
        try:
            save_model_card(miniature, assignment_set=named, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Model card saved.")
            return redirect(_back(miniature))
    return _render(
        request,
        miniature,
        action="edit" if named else "create",
        current=named,
        form=form,
    )


@never_cache
@vary_on_headers("Accept")
@login_required
@require_http_methods(["GET", "HEAD", "POST"])
def remove_model_card(request, pk, miniature_pk, set_pk):
    miniature = _model(request, pk, miniature_pk)
    named = _card(miniature, set_pk)
    form = RemoveModelCardForm(
        request.POST if request.method == "POST" else None, assignment_set=named
    )
    if request.method == "POST" and form.is_valid():
        try:
            remove_card(miniature, named, **form.cleaned_data)
        except ValidationError as exc:
            form.add_error(None, exc)
        else:
            messages.success(request, "Model card removed.")
            return redirect(_back(miniature))
    return _render(request, miniature, action="remove", current=named, form=form)
