"""The gang's Gang Tactics page: what it holds, and rolling for more."""

from dataclasses import asdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from tinymce.settings import get_js_url

from n26.core.tactics import check_draw_revision, collection_revision
from n26.core.views.permissions import (
    _any_gang_or_404,
    _own_gang_or_404,
    credits_href,
    trade_points_href,
)


def gang_tactics(request, pk):
    """The gang's Gang Tactics, and the form to roll for more.

    Anyone may read and print the collection. Only the owner may draw cards.
    """
    from n26.core.forms import RollTacticsForm
    from n26.core.operations import Refusal, operation
    from n26.core.render import roster, summarise_roster
    from n26.core.tactics import cards, collection_controls, held, table_choices

    gang = _any_gang_or_404(request, pk)
    yours = gang.owner_id == getattr(request.user, "id", None)
    at = reverse("n26-gang-tactics", args=[gang.pk])
    revision = collection_revision(gang) if yours else ""
    members = roster(gang)
    tactics = held(gang)
    to_generate, choices = (
        collection_controls(gang, tactics, members, request.POST.get("table", ""))
        if yours
        else (0, [])
    )

    json_request = "application/json" in request.headers.get("Accept", "")
    form = None
    if yours:
        form = RollTacticsForm(
            request.POST if request.method == "POST" else None,
            table_choices=choices,
            to_generate=to_generate,
            initial={"count": 1},
        )
        if request.method == "POST" and form.is_valid():
            try:
                with operation(gang, actor=request.user) as op:
                    check_draw_revision(gang, request.POST.get("revision"))
                    gained = op.roll_tactics(
                        form.cleaned_data["table"], form.cleaned_data["count"]
                    )
            except Refusal as refusal:
                if json_request:
                    return JsonResponse({"error": refusal.public_message}, status=400)
                messages.error(request, refusal.public_message)
                return redirect(at)
            names = [card.name for card in cards(gained)]
            message = f"Rolled {len(names)} Gang Tactic{'' if len(names) == 1 else 's'}: {', '.join(names)}."
            if json_request:
                return JsonResponse({**_tactics_state(gang), "message": message})
            messages.success(request, message)
            return redirect(at)
        if request.method == "POST" and json_request:
            first = next(iter(form.errors.values()))[0]
            return JsonResponse({"error": first}, status=400)
    elif request.method == "POST":
        if json_request:
            return JsonResponse(
                {"error": "Only the gang owner may roll tactics."}, status=404
            )
        return redirect(at)

    shown = cards(tactics)
    print_view = request.GET.get("print") == "1"
    selected = set(request.GET.getlist("selected"))
    if print_view and selected:
        shown = [card for card in shown if card.pk in selected]
    island = {
        "initialCard": request.GET.get("card", ""),
        "cards": _card_props(shown, tactics),
        "yours": yours,
        "revision": revision,
        "toGenerate": to_generate,
        "tableChoices": [asdict(choice) for choice in choices],
        "bonusChoices": [
            asdict(choice) for choice in table_choices(gang, tactics, bonus=True)
        ]
        if yours
        else [],
        "bonusUrl": reverse("n26-bonus-gang-tactics", args=[gang.pk]),
        "count": str(form["count"].value() or "") if form else "",
        "errors": dict(form.errors) if form else {},
        "csrfToken": get_token(request),
        "rollUrl": at,
        "notesActor": str(request.user.pk) if yours else "",
        "notesUrl": reverse("n26-gang-tactic-notes", args=[gang.pk, "TACTIC"])
        if yours
        else "",
        "batchUrl": reverse("n26-batch-gang-tactics", args=[gang.pk]),
        "printView": print_view,
        "initialLayout": request.GET.get("layout", ""),
    }
    return render(
        request,
        "n26/gang_tactics.html",
        {
            "gang": gang,
            "tactics_island": island,
            "print_view": print_view,
            "editor_script": get_js_url() if yours and not print_view else "",
            "summary": summarise_roster(members),
            "trade_points_href": trade_points_href(gang, request.user),
            "credits_href": credits_href(gang, request.user),
        },
    )


def _confirm_tactics(request, gang, confirmation):
    from n26.core.confirm_page import confirmation_page

    return render(
        request,
        "n26/confirm_action.html",
        {
            "page": confirmation_page(request, gang, confirmation),
            "head_title": confirmation.title,
            "nav_here": "gangs",
            "gang": gang,
        },
    )


def _card_props(shown, tactics):
    table_keys = {str(tactic.pk): str(tactic.picklist_id) for tactic in tactics}
    return [{**asdict(card), "tableKey": table_keys[card.pk]} for card in shown]


def _tactics_state(gang):
    """The current collection after an operation, without another page load."""
    from n26.core.render import roster
    from n26.core.tactics import cards, collection_controls, held, table_choices

    revision = collection_revision(gang)
    tactics = held(gang)
    to_generate, choices = collection_controls(gang, tactics, roster(gang))
    return {
        "cards": _card_props(cards(tactics), tactics),
        "revision": revision,
        "toGenerate": to_generate,
        "tableChoices": [asdict(choice) for choice in choices],
        "bonusChoices": [
            asdict(choice) for choice in table_choices(gang, tactics, bonus=True)
        ],
    }


@login_required
@require_POST
def batch_gang_tactics(request, pk):
    """Confirm and atomically change selected tactics belonging to this owner."""
    from django.http import HttpResponseBadRequest

    from n26.core.confirm import CONFIRM_FIELD, Confirmation, carried
    from n26.core.operations import Refusal, operation
    from n26.core.tactics import held, name_of, table_choices

    gang = _own_gang_or_404(request, pk)
    json_request = "application/json" in request.headers.get("Accept", "")

    def invalid(message):
        if json_request:
            return JsonResponse({"error": message}, status=400)
        return HttpResponseBadRequest(message)

    back = reverse("n26-gang-tactics", args=[gang.pk])
    action = request.POST.get("action")
    keys = set(request.POST.getlist("selected"))
    if action not in {"delete", "reroll"} or not keys:
        return invalid("Select at least one gang tactic.")
    chosen = [tactic for tactic in held(gang) if str(tactic.pk) in keys]
    if len(chosen) != len(keys):
        return invalid("Some selected tactics are no longer available.")
    table = request.POST.get("table", "")
    if action == "reroll" and table:
        from n26.core.forms import RerollTacticForm

        # Bonus cards alone may go to any table; with a counted card in
        # the selection, only the gang's own tables are offered.
        form = RerollTacticForm(
            request.POST,
            table_choices=table_choices(
                gang,
                held(gang),
                table,
                bonus=all(tactic.bonus for tactic in chosen),
            ),
        )
        if not form.is_valid():
            return invalid("Choose an available gang tactics set.")
        table = form.cleaned_data["table"]
    if json_request and request.POST.get(CONFIRM_FIELD) != "yes":
        return invalid("Confirm the selected action.")
    verb = "Delete" if action == "delete" else "Re-roll"
    if request.POST.get(CONFIRM_FIELD) == "yes":
        try:
            with operation(gang, actor=request.user) as op:
                # Re-read after acquiring the gang lock: selections can go stale.
                current = [tactic for tactic in held(gang) if str(tactic.pk) in keys]
                if len(current) != len(keys):
                    raise Refusal("Some selected tactics are no longer available.")
                for tactic in current:
                    if action == "delete":
                        op.discard_tactic(tactic, note=name_of(tactic))
                    else:
                        op.reroll_tactic(tactic, table or str(tactic.picklist_id))
        except Refusal as refusal:
            if json_request:
                return invalid(refusal.public_message)
            messages.error(request, refusal.public_message)
            return redirect(back)
        past = "Deleted" if action == "delete" else "Re-rolled"
        message = f"{past} {len(chosen)} gang tactic{'s' if len(chosen) != 1 else ''}."
        if json_request:
            return JsonResponse({**_tactics_state(gang), "message": message})
        messages.success(request, message)
        return redirect(back)
    names = ", ".join(name_of(tactic) for tactic in chosen)
    detail = (
        "They can be generated again."
        if action == "delete"
        else "Each tactic is re-rolled on its current gang tactics set."
    )
    confirmation = Confirmation(
        title=f"{verb} gang tactics",
        lead="",
        heading=f"{verb} {len(chosen)} selected gang tactics?",
        body=f"{names}. {detail} The gang's log records the change.",
        confirm_label=f"{verb} selected",
        action=reverse("n26-batch-gang-tactics", args=[gang.pk]),
        cancel_url=back,
        carry=carried(request.POST),
        confirm_value="yes",
    )
    return _confirm_tactics(request, gang, confirmation)


@login_required
@require_POST
def bonus_gang_tactics(request, pk):
    """Draw bonus tactics from any table, for the owner, as JSON.

    Bonus tactics sit outside the ranks' allowance, so nothing here asks
    how many the gang has left to roll. They still never duplicate a
    tactic the gang holds.
    """
    from n26.core.forms import BonusTacticsForm
    from n26.core.operations import Refusal, operation
    from n26.core.tactics import held, table_choices

    gang = _own_gang_or_404(request, pk)
    form = BonusTacticsForm(
        request.POST,
        table_choices=table_choices(gang, held(gang), bonus=True),
    )
    if not form.is_valid():
        first = next(iter(form.errors.values()))[0]
        return JsonResponse({"error": first}, status=400)
    try:
        with operation(gang, actor=request.user) as op:
            check_draw_revision(gang, request.POST.get("revision"))
            gained = op.roll_bonus_tactics(
                form.cleaned_data["table"], form.cleaned_data["count"]
            )
    except Refusal as refusal:
        return JsonResponse({"error": refusal.public_message}, status=400)
    names = ", ".join(tactic.pickable.name for tactic in gained)
    plural = "" if len(gained) == 1 else "s"
    return JsonResponse(
        {
            **_tactics_state(gang),
            "message": f"Drew {len(gained)} bonus card{plural}: {names}.",
        }
    )


@require_POST
def gang_tactic_notes(request, pk, tactic_pk):
    """Save a held card's notes and return the version the owner can edit next."""
    from django.core.exceptions import ValidationError

    from n26.core.forms import TacticNotesForm
    from n26.core.operations import Refusal, operation
    from n26.core.tactics import TacticNotesConflict
    from n26.core.templatetags.richtext import clean_tactics_notes, rich_text_nodes

    if not request.user.is_authenticated:
        return JsonResponse({"error": "Sign in again to save your notes."}, status=401)
    gang = _own_gang_or_404(request, pk)
    form = TacticNotesForm(request.POST)
    if "notes" not in request.POST:
        return JsonResponse({"error": "Notes are missing."}, status=400)
    if not form.is_valid():
        return JsonResponse({"error": next(iter(form.errors.values()))[0]}, status=400)
    try:
        with operation(gang, actor=request.user) as op:
            notes, revision = op.edit_tactic_notes(
                tactic_pk, form.cleaned_data["revision"], form.cleaned_data["notes"]
            )
        status = 200
    except TacticNotesConflict as conflict:
        notes, revision = clean_tactics_notes(conflict.notes), conflict.revision
        status = 409
    except Refusal, ValidationError:
        return JsonResponse(
            {"error": "This card is no longer available to edit."}, status=404
        )
    return JsonResponse(
        {"notes": notes, "content": rich_text_nodes(notes), "revision": revision},
        status=status,
    )
