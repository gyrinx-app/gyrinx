"""Configure and render printable gang sheets using n26.core.printing layouts.

Signed-in readers may print any shareable gang. Only its owner may save a
PrintConfig; other readers submit their selections through the print URL.
Owner POSTs reuse named or unnamed configurations instead of adding a row
for every print.
"""

from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.template.defaultfilters import pluralize
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.people import person_link
from n26.core.print_setups import (
    SetupChanged,
    SetupForm,
    save_setup,
    selected_ids,
    selected_weapons,
    version,
)
from n26.core.status import Status
from n26.core.views.permissions import _any_gang_or_404, _own_gang_or_404


class _Selection:
    """Adapt weapon identifiers to the AssignmentSet selected_ids interface.

    Filter before effect computation so excluded weapons and their dependent
    grants cannot affect the printed card.
    """

    def __init__(self, ids):
        self._ids = ids

    def selected_ids(self):
        return self._ids


def _roster(gang):
    """Use the gang sheet's roster and ordering for print cards."""
    from n26.core.render import roster

    return roster(gang)


def _print_rows(
    gang,
    gang_card,
    miniatures,
    weapon_ids=None,
    brought_in=None,
    *,
    include_campaign=False,
):
    """Build filtered and computed model cards with print detail columns.

    Reuse gang_card and one modifier index. None weapon_ids includes all weapons;
    a supplied set narrows weapon assignments while retaining wargear.
    Read brought_in from the complete roster so omitted pets remain identified
    on their owner's card.
    """
    from n26.core.card import build_card, build_modifier_index, carriers
    from n26.core.effects import compute, compute_gang
    from n26.core.models import Assignment, DismissedOffer
    from n26.core.printing import detail_columns
    from n26.core.progression import progression_summaries
    from n26.core.render import (
        build_campaign_block,
        build_model_card,
        hide_dismissed,
        hide_dismissed_choices,
    )

    selection = None
    if weapon_ids is not None:
        wargear = Assignment.objects.filter(
            gang_root=gang, wargear__isnull=False
        ).values_list("pk", flat=True)
        selection = _Selection(set(weapon_ids) | set(wargear))

    # Reuse fetched assignments and one modifier index across all selected cards.
    cards = dict(gang_card.members_under(selection))
    for miniature in miniatures:
        if miniature.pk not in cards:
            # Build the member card omitted by the gang derivation.
            cards[miniature.pk] = build_card(
                miniature, with_statlines=True, assignment_set=selection
            )
    index = build_modifier_index(carriers(gang_card, *cards.values()))
    gang_computed = compute_gang(gang_card, index)
    campaign = (
        build_campaign_block(gang_card, index=index, computed=gang_computed)
        if include_campaign
        else None
    )
    computed = {
        miniature.pk: compute(cards[miniature.pk], index) for miniature in miniatures
    }
    ranks = progression_summaries(cards, miniatures, computed)
    # Hide dismissed choices with one shared lookup for the print.
    dismissed = DismissedOffer.keys_for(gang)
    if campaign is not None:
        hide_dismissed_choices(dismissed, campaign.choices)

    rows = []
    for miniature in miniatures:
        model_card = build_model_card(
            miniature,
            card=cards[miniature.pk],
            computed=computed[miniature.pk],
            brought_in=brought_in,
            rank_summaries=ranks[miniature.pk],
        )
        hide_dismissed(dismissed, model_card)
        rows.append(
            {
                "card": model_card,
                "subtitle": " · ".join(
                    part
                    for part in (
                        model_card.status_label,
                        model_card.profile_name,
                        model_card.owner_line,
                    )
                    if part
                ),
                "columns": detail_columns(model_card),
            }
        )
    return rows, campaign


def _config_for(request, gang):
    """Resolve the URL-selected print config within this gang."""
    return _gang_config(gang, request.GET.get("config"))


def _gang_config(gang, config_id):
    """Find a gang-owned print configuration, returning None for missing or invalid identifiers."""
    if not config_id:
        return None
    try:
        return gang.print_configs.filter(pk=config_id).first()
    except ValidationError:
        return None


def _weapons_named(gang, values, models):
    return set(
        selected_weapons(gang, values, selected_ids(models)).values_list(
            "pk", flat=True
        )
    )


def _orientation(value):
    """Validate paper orientation, defaulting to portrait."""
    from n26.core.models import PrintConfig

    if value in PrintConfig.Orientation.values:
        return value
    return PrintConfig.Orientation.PORTRAIT


def _what_to_print(request, gang, config):
    """Resolve a saved setup, explicit URL selection or whole-gang defaults, in that order.

    The pick marker distinguishes an explicit empty selection from no filter.
    Canonicalise model and assignment identifiers. None means unrestricted selection.
    """
    if config is not None:
        return (
            {str(pk) for pk in config.miniatures.values_list("pk", flat=True)},
            set(config.assignments.values_list("pk", flat=True)),
            config.include_header,
            config.include_stash,
            config.include_notes,
            config.orientation,
        )
    if request.GET.get("pick"):
        return (
            {
                str(model_id)
                for model_id in selected_ids(request.GET.getlist("fighters"))
            },
            _weapons_named(
                gang,
                request.GET.getlist("weapons"),
                request.GET.getlist("fighters"),
            ),
            bool(request.GET.get("include_header")),
            bool(request.GET.get("include_stash")),
            bool(request.GET.get("include_notes")),
            _orientation(request.GET.get("orientation")),
        )
    return None, None, True, True, True, _orientation(None)


#: The picker submits this marker in both server and island renderings.
#: Missing selection fields without it indicate a failed picker, not an empty choice.
PICKER_MARKER = "picker"

#: Validation message for submissions missing the picker marker.
PICKER_MISSING = (
    "The model list did not load, so nothing was saved. "
    "Check the models below and print again."
)


def _print_picker(sheet, ticked_models, ticked_weapons, slot_budget, marker):
    """Build picker props with stored weapons and each model's weaponless base rating.

    The client adds selected weapons to the base for a preview total; printing
    recomputes its own cards. Computed weapons have no selectable assignment ID.
    """
    return {
        "marker": marker,
        "slotBudget": slot_budget,
        "models": [
            {
                "id": str(card.id),
                "name": card.name,
                "profileName": card.profile_name,
                "rating": card.rating,
                "baseRating": card.rating
                - sum(weapon.total_rating for weapon in card.weapons),
                "ticked": card.id in ticked_models,
                "hasWeapons": bool(card.weapons),
                "weapons": [
                    {
                        "id": str(weapon.id),
                        "label": (
                            f"{weapon.name}{weapon.slot_mark}"
                            f"{weapon.total_brought_mark}"
                        ),
                        "slots": weapon.slots,
                        "slotsLabel": (
                            ""
                            if weapon.slots == 1
                            else f"{weapon.slots} slot{pluralize(weapon.slots)}"
                        ),
                        "rating": weapon.total_rating,
                        "ticked": str(weapon.id) in ticked_weapons,
                    }
                    for weapon in card.weapons
                    if weapon.id
                ],
            }
            for card in sheet.models
        ],
    }


def _picker_fallback(picker):
    """Build server controls and totals using the island's initial selection data.

    Preserve selections if the form submits before the island mounts.
    """
    budget = picker["slotBudget"]
    rows = []
    total = 0
    for model in picker["models"]:
        ticked = [weapon for weapon in model["weapons"] if weapon["ticked"]]
        slots = sum(weapon["slots"] for weapon in ticked)
        rows.append({"model": model, "slots": slots, "over": slots > budget})
        if model["ticked"]:
            total += model["baseRating"] + sum(weapon["rating"] for weapon in ticked)
    return {"rows": rows, "total": total}


def _setup_summary(config, count, *, editor_id):
    def link(name):
        return reverse(name, args=[config.gang_id]) + f"?config={config.pk}"

    return {
        "id": str(config.pk),
        "name": config.name,
        "href": link("n26-print-setup") if editor_id else "",
        "printHref": link("n26-print"),
        "revision": version(config, editor_id) if editor_id else "",
        "count": count,
        "header": config.include_header,
        "stash": config.include_stash,
        "notes": config.include_notes,
        "orientation": config.orientation,
    }


def _json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
def print_setup(request, pk):
    """Read the print editor or save the owner's selection for later use."""
    if not request.user.is_authenticated:
        if _json(request):
            return JsonResponse({"error": "Sign in to print this gang."}, status=401)
        return redirect_to_login(request.get_full_path())

    if request.method != "POST":
        gang = _any_gang_or_404(request, pk)
        loaded = _config_for(request, gang)
        if _json(request) and request.GET.get("config") and loaded is None:
            raise Http404
        return _setup_page(request, gang, loaded)

    gang = _own_gang_or_404(request, pk)
    data = request.POST
    json = _json(request)
    fields = data.copy()
    if not json:
        fields["orientation"] = _orientation(data.get("orientation"))
    form = SetupForm(fields)
    review = ""
    status = 422
    if not data.get(PICKER_MARKER):
        form.add_error(None, PICKER_MISSING)
    if json and (
        "revision" not in data
        or "scratch_revision" not in data
        or data.get("intent") not in ("print", "save")
    ):
        form.add_error(None, "Reload this page to check the current setup.")
    if form.is_valid():
        try:
            setup, count = save_setup(gang, request.user, form, reviewed=json)
        except SetupChanged as changed:
            status = 409
            form.add_error(
                None if changed.field == "__all__" else changed.field, str(changed)
            )
            review = reverse("n26-print-setup", args=[gang.pk])
            target = changed.config or _gang_config(gang, data.get("config"))
            if target:
                review += f"?config={target.pk}"
        else:
            saved = _setup_summary(setup, count, editor_id=request.user.pk)
            if json:
                return JsonResponse(
                    {
                        "outcome": "saved",
                        "message": f"Saved {setup.name}."
                        if setup.name
                        else "Print setup saved.",
                        "setup": saved,
                    }
                )
            return redirect(saved["printHref"])

    if json:
        return JsonResponse(
            {
                "outcome": "conflict" if review else "invalid",
                "errors": dict(form.errors),
                "reviewHref": review,
            },
            status=status,
        )
    loaded = _gang_config(gang, data.get("config"))
    if loaded is None and data.get("name", "").strip():
        loaded = gang.print_configs.filter(name__iexact=data["name"].strip()).first()
    return _setup_page(request, gang, loaded, errors=form, posted=data)


def _setup_page(request, gang, loaded, errors=None, posted=None):
    """Share the initial selection and form defaults with the native fallback."""
    from n26.core.render import WEAPON_SLOTS_PER_CARD, render_gang

    yours = gang.owner_id == request.user.pk
    sheet = render_gang(gang)
    configs = list(
        gang.print_configs.annotate(
            model_count=Count("miniatures", filter=~Q(miniatures__status=Status.LEFT))
        )
    )
    saved = [config for config in configs if config.name]
    scratch = next((config for config in configs if not config.name), None)
    if posted is not None and posted.get(PICKER_MARKER):
        ticked_models = set(posted.getlist("fighters"))
        ticked_weapons = set(posted.getlist("weapons"))
    elif loaded is not None:
        ticked_models = {
            str(pk) for pk in loaded.miniatures.values_list("pk", flat=True)
        }
        ticked_weapons = {
            str(pk) for pk in loaded.assignments.values_list("pk", flat=True)
        }
    else:
        # Default new selections to every model and stored weapon.
        ticked_models = {card.id for card in sheet.models}
        ticked_weapons = {weapon.id for card in sheet.models for weapon in card.weapons}
    # Require the marker only for owner writes; read-only selections use the URL.
    picker = _print_picker(
        sheet,
        ticked_models,
        ticked_weapons,
        WEAPON_SLOTS_PER_CARD,
        PICKER_MARKER if yours else "",
    )

    if posted is not None:
        values = {
            "setup_name": posted.get("name", "").strip(),
            "include_header": bool(posted.get("include_header")),
            "include_stash": bool(posted.get("include_stash")),
            "include_notes": bool(posted.get("include_notes")),
            "orientation": _orientation(posted.get("orientation")),
        }
    else:
        values = {
            "setup_name": loaded.name if loaded else "",
            "include_header": loaded.include_header if loaded else True,
            "include_stash": loaded.include_stash if loaded else True,
            "include_notes": loaded.include_notes if loaded else True,
            "orientation": _orientation(loaded.orientation if loaded else None),
        }

    setup_url = reverse("n26-print-setup", args=[gang.pk])
    print_url = reverse("n26-print", args=[gang.pk])
    lead = (
        "Save a crew for later or print a one-off selection."
        if yours
        else "Choose what to print. Only the gang’s owner can save setups."
    )
    owner = None
    if gang.owner:
        badges = {}
        owner = person_link(gang.owner, badges)
        owner["badge"] = badges.get(owner.get("badge"))
    editor_id = request.user.pk if yours else None
    picker.update(
        {
            "gangName": gang.name,
            "gangHref": reverse("n26-gang", args=[gang.pk]),
            "owner": owner,
            "lead": lead,
            "here": setup_url,
            "printHref": print_url,
            "canSave": yours,
            "viewerKey": f"n26-print:{request.user.pk}:{gang.pk}",
            "csrfToken": get_token(request) if yours else "",
            "saved": [
                _setup_summary(c, c.model_count, editor_id=editor_id) for c in saved
            ],
            "config": str(loaded.pk) if loaded else "",
            "revision": version(loaded, editor_id) if yours else "",
            "scratchRevision": version(scratch, editor_id) if yours else "",
            "values": values,
            "errors": dict(errors.errors) if errors is not None else {},
        }
    )
    if _json(request):
        return JsonResponse(picker)

    return render(
        request,
        "n26/print_setup.html",
        {
            "gang": gang,
            "sheet": sheet,
            "print_picker": picker,
            "print_fallback": _picker_fallback(picker),
            "setup_errors": errors,
            "saved": saved,
            **values,
            "yours": yours,
            "loaded_config": str(loaded.pk) if yours and loaded else "",
            "form_action": setup_url if yours else print_url,
            "form_method": "post" if yours else "get",
            "lead": lead,
            "setup_title": ("New setup" if saved else "Setup")
            if yours
            else "This print",
        },
    )


@login_required
def print_gang(request, pk):
    """Render a signed-in reader's selected gang cards as a standalone print document.

    Resolve the setup or URL selection, derive the gang once and record one
    export event for the whole print.
    """
    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.card import build_gang_card
    from n26.core.models import PrintConfig
    from n26.core.render import brought_in_by, stash_lines

    gang = _any_gang_or_404(request, pk)
    config = _config_for(request, gang)
    (
        wanted,
        weapon_ids,
        include_header,
        include_stash,
        include_notes,
        orientation,
    ) = _what_to_print(request, gang, config)
    # Reuse one gang derivation for header figures, stash and model cards.
    gang_card = build_gang_card(gang)
    miniatures = _roster(gang)
    # Read pet-owner labels before filtering the roster for this print.
    brought = brought_in_by(miniatures)
    if wanted is not None:
        miniatures = [m for m in miniatures if str(m.pk) in wanted]
    rows, campaign = _print_rows(
        gang,
        gang_card,
        miniatures,
        weapon_ids=weapon_ids,
        brought_in=brought,
        include_campaign=include_header,
    )

    # Record one export per sheet, including its card count, rather than one per model.
    record(
        request,
        N26Noun.PRINT_RUN,
        EventVerb.EXPORT,
        gang,
        cards=len(rows),
        saved_config=config is not None,
        include_stash=include_stash,
        own_gang=gang.owner_id == request.user.id,
    )

    return render(
        request,
        "n26/print_gang.html",
        {
            "gang": gang,
            "rows": rows,
            "campaign": campaign,
            "stash": stash_lines(gang_card, brought_in=brought),
            "stash_rating": gang_card.stash_rating,
            "include_header": include_header,
            "include_notes": include_notes,
            "include_stash": include_stash,
            "orientation": orientation,
            # Use three columns for landscape and two for portrait.
            "grid_columns": 3
            if orientation == PrintConfig.Orientation.LANDSCAPE
            else 2,
        },
    )
