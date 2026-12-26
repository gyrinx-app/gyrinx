"""Manage stored possessions and counter values through owner-authorised operations.

Possession routes identify assignments, which can belong to models, stashes
or weapons. Exclude foundational assignments such as a model's profile and
a gang's type from equipment actions.

Sale, refund and removal are distinct: sales return rating-based proceeds,
refunds return recorded payments, and removal returns nothing. Reassignment
preserves pricing; option changes settle their difference on the owned item.
Accessory purchases attach to a particular weapon.

Confirmation state comes from URL parameters. Ordinary POST responses redirect
to the source page; htmx responses update its existing hosts and deliver
messages as toasts. Determine source rows before operations move or archive
assignments. See n26.core.views.htmx.
"""

from django.contrib import messages
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST

from n26.core.hire_policy import fixed_equipment
from n26.core.model_card_commands import MOST_A_TALLY_MOVES
from n26.core.owned import (
    DIALOGS,
    EquipHost,
    can_unbolt,
    is_built_in_profile,
    is_possession,
    thing_key,
    weapons_on,
    with_query,
)
from n26.core.owned_actions import refund_words, refunded_credits, removal_words
from n26.core.views.htmx import is_htmx, no_update
from n26.core.views.permissions import (
    _campaign_form_json,
    _campaign_form_login,
    _own_assignment_or_404,
    _safe_redirect,
)
from n26.library.models import marked_name
from n26.library.staged import sees_staged


def link_counters(card, back="", *, adjust=False):
    """Add controls for drawn, assigned counters without querying.

    Use the supplied source-page ``back`` rather than the request path: card
    updates can run under POST-only operation URLs. Undrawn counters remain
    available for conditions but receive no editing control.
    """
    for line in card.counters:
        if line.drawn and line.assignment_id:
            line.href = reverse("n26-tally", args=[line.assignment_id])
            line.back = back
            if adjust:
                line.adjust_href = with_query(line.href, back=back)


def _possession_or_404(request, pk):
    """Resolve an owned assignment and reject non-possession kinds with 404.

    Profiles and gang-type assignments are foundational records, so equipment
    routes must not expose sale or removal for them.
    """
    assignment = _own_assignment_or_404(request, pk)
    if not is_possession(assignment.assignable):
        raise Http404("Not something the gang owns")
    return assignment


def _held(host, pk):
    """Find an actionable possession in the host's loaded assignment tree.

    Ignore broadcast and suppressed nodes. Gang-broadcast equipment belongs to
    the gang, not the model whose card includes it.
    """
    for root in host.roots:
        for node in root.walk():
            if node.broadcast or node.suppressed:
                continue
            if node.assignment is None:
                continue
            if str(node.assignment.pk) != pk:
                continue
            if not is_possession(node.assignable):
                continue
            return node.assignment
    return None


def _roster(gang):
    from n26.core.models import Miniature

    return list(
        Miniature.objects.filter(membership__gang=gang, membership__archived=False)
        .exclude(pk__in=fixed_equipment(gang))
        .order_by("name", "pk")
    )


def _other_models(gang, miniature):
    """List alternative live models on the gang's roster."""
    if miniature is None:
        return _roster(gang)
    return [model for model in _roster(gang) if model.pk != miniature.pk]


def _gang_weapons(gang):
    from n26.core.models import Assignment

    return list(
        Assignment.objects.filter(gang_root=gang, archived=False)
        .exclude(weapon=None)
        .exclude(miniature_root_id__in=fixed_equipment(gang))
        .select_related("weapon", "miniature_root")
        .order_by("miniature_root__name", "weapon__name")
    )


def accessory_catalogue(*, include_staged=False):
    """Load selectable accessories and their fit categories once for all weapons.

    Fit checks run in Python; preloading categories prevents a query per accessory.
    """
    from n26.library.models import WeaponAccessory

    return list(
        WeaponAccessory.objects.selectable(include_staged=include_staged)
        .select_related("fits_category")
        .order_by("name", "pk")
    )


def fitting_accessories(weapon, catalogue=None, *, include_staged=False):
    """Price selectable accessories compatible with a weapon.

    Reuse ``catalogue`` for multiple weapons. Compatibility narrows suggestions;
    the purchase operation does not prohibit other combinations.
    """
    if catalogue is None:
        catalogue = accessory_catalogue(include_staged=include_staged)
    return [
        {"pk": str(accessory.pk), "name": accessory.name, "price": accessory.price}
        for accessory in catalogue
        if accessory.fits(weapon)
    ]


def _asked(request):
    """Select the first named confirmation in DIALOGS order when several parameters exist."""
    for kind in DIALOGS:
        named = request.GET.get(kind)
        if named:
            return kind, named
    return None, None


#: Fit and Detach confirmation panels submit to the shared reassignment route.
ROUTES = {"fit": "reassign", "detach": "reassign"}


def _panel(request, assignment, kind, at):
    """Build shared confirmation fields, preserving catalogue and section navigation state."""
    from n26.core.views.choose import SHOWING, showing_dismissed

    return {
        "kind": kind,
        # Keep the two-slot marker used by the clicked listing label.
        "name": marked_name(assignment.assignable),
        "cancel_url": at,
        "action": reverse(f"n26-{ROUTES.get(kind, kind)}", args=[assignment.pk]),
        "list": request.GET.get("list", ""),
        # Preserve the catalogue section in this separate confirmation form.
        "section": request.GET.get("section", ""),
        "dismissed": SHOWING if showing_dismissed(at) else "",
    }


def panel_response(request, dialog, *, htmx=True):
    """Render a confirmation partial for htmx GETs, otherwise return ``None``.

    Replace the URL so reloads reproduce the open panel. Only callers containing
    all required update hosts may permit partial form submission.
    """
    if request.method != "GET" or not is_htmx(request):
        return None
    response = render(
        request, "n26/includes/equip_panel.html", {"dialog": dialog, "htmx": htmx}
    )
    response["HX-Replace-Url"] = request.get_full_path()
    return response


def _accessory_panel(request, host, node, catalogue):
    from n26.core.equip_display import owned_description

    panel = _panel(request, node.assignment, "accessorise", host.at)
    accessories = fitting_accessories(node.assignable, catalogue)
    panel.update(
        id=str(node.assignment.pk),
        title=f"Add an accessory to {panel['name']}",
        accessories=accessories,
        submit_label="Add accessory" if accessories else "",
        submit_variant="success",
    )
    return panel | {"lead": owned_description(panel)}


def accessorise_dialogs(request, host: EquipHost):
    """Pre-render the native panels with one shared accessory catalogue."""
    kind, named = _asked(request)
    weapons = weapons_on(host)
    if not weapons:
        return []
    catalogue = accessory_catalogue(include_staged=sees_staged(request.user))
    return [
        _accessory_panel(request, host, node, catalogue)
        | {"open": kind == "accessorise" and named == str(node.assignment.pk)}
        for node in weapons
    ]


def selected_dialog(request, host):
    """Build just the requested equipment panel for a React page."""
    kind, named = _asked(request)
    if not kind:
        return None
    return _selected_dialog(request, host, kind, named)


def _selected_dialog(request, host, kind, named):
    from n26.core.equip_display import owned_description
    from n26.core.equipment_review import contents_of, fighter_revision, load_contents

    item = _held(host, named)
    if item is None:
        return None
    parts = load_contents(item) if not host.is_stash else []
    if kind == "accessorise":
        weapon = next(
            (node for node in weapons_on(host) if node.assignment.pk == item.pk), None
        )
        if weapon is None:
            return None
        catalogue = accessory_catalogue(include_staged=sees_staged(request.user))
        panel = _accessory_panel(request, host, weapon, catalogue)
        panel["open"] = True
    else:
        panel = _owned_dialog(request, host, assignment=item, kind=kind)
        if panel is None:
            return None
        panel["lead"] = owned_description(panel)
    if not host.is_stash:
        contents, attached = contents_of(item, parts)
        panel["review"] = fighter_revision(host, item, contents, panel)
        if attached and kind in {"refund", "remove", "reassign"}:
            panel["lead"] += f" Includes {', '.join(attached)}."
    return panel


def locked_fighter_dialog(request):
    """Rebuild the displayed decision from the locked holder, including suppressed rows."""
    from n26.core.card import build_card

    def read(gang, item, action):
        model = item.miniature_root
        card = build_card(model, with_options=True)
        host = EquipHost.fighter(gang, card, model, at="")
        if action == "reassign":
            action = {"weapon": "fit", "held": "detach"}.get(
                request.POST.get("to"), action
            )
        return _selected_dialog(request, host, action, str(item.pk))

    return read


def owned_dialog(request, host: EquipHost):
    """Return a selected panel with consequences shared by both renderers."""
    from n26.core.equip_display import owned_description

    dialog = _owned_dialog(request, host)
    return dialog | {"lead": owned_description(dialog)} if dialog is not None else None


def stash_confirmation(request, gang, at, host=None):
    """Build the same reviewed question for a direct link and a live sheet."""
    from dataclasses import asdict
    from uuid import uuid4

    from django.core.exceptions import ValidationError

    from n26.core.gang_sheet_changes import SheetChanged
    from n26.core.models import Assignment
    from n26.core.stash_review import ACTIONS, review_for

    kind, named = _asked(request)
    if kind not in ACTIONS:
        return None, None
    if host:
        assignment = _held(host, named)
    else:
        try:
            assignment = (
                Assignment.objects.filter(pk=named, stash__gang=gang, archived=False)
                .select_related("ledger_entry")
                .first()
            )
        except ValidationError:
            return None, None
        host = EquipHost(gang=gang, at=at, roots=())
    try:
        review = review_for(gang, assignment, kind)
    except SheetChanged:
        return None, None
    dialog = _owned_dialog(request, host, assignment=assignment, review=review)
    if dialog is None:
        return None, None
    lead = _stash_lead(gang, dialog, review)
    attached = ", ".join(review.attached)
    dialog.update(lead=lead, revision=review.revision, request_key=str(uuid4()))
    if attached and attached != dialog.get("keepable"):
        dialog["lead"] += f" Includes {attached}."
    return dialog, {
        "kind": kind,
        "assignment": named,
        "title": dialog["title"],
        "lead": lead,
        "submit": dialog["submit_label"],
        "revision": review.revision,
        "requestKey": dialog["request_key"],
        "attached": review.attached,
        "destination": review.destination,
        "choices": [asdict(choice) for choice in review.choices],
        "sale": {
            key: dialog[key]
            for key in (
                "keepable",
                "keep_label",
                "keep_detail",
                "sell_all_label",
                "sell_all_detail",
            )
        }
        if review.sell_options
        else None,
    }


def _stash_lead(gang, dialog, review):
    kind = dialog["kind"]
    if kind == "reassign":
        weapon = review.destination == "weapon"
        dialog["prompt"] = "Choose a weapon" if weapon else "Choose a model"
        if review.choices:
            lead = (
                f"This accessory adds {review.rating}¢ to the weapon’s rating."
                if weapon
                else f"This equipment keeps its {review.rating}¢ rating when it moves."
            )
        else:
            lead = (
                "There is no weapon to fit this accessory to."
                if weapon
                else "There is no model to move this equipment to."
            )
            dialog["submit_label"] = ""
    elif kind == "sell":
        if review.sell_options:
            lead = (
                f"With everything fitted, this item has a rating of {review.rating}¢."
            )
        elif not dialog["proceeds"]:
            lead = "You get no credits for this sale."
        elif dialog["proceeds"] * 2 > review.rating + 1:
            lead = f"You get the minimum sale price of {dialog['proceeds']}¢."
        else:
            lead = f"You get {dialog['proceeds']}¢. The sale price is half the {review.rating}¢ rating, rounded up."
    elif kind == "refund":
        if dialog["proceeds"] or dialog["trade_points"]:
            amount = refund_words(gang, dialog["proceeds"], dialog["trade_points"])
            lead = f"This undoes the purchase and returns {amount}."
            if dialog["trade_points"]:
                lead += " Trade Points return to the original allowance."
        else:
            lead = "The gang paid nothing for this item. There is nothing to refund."
    else:
        lead = f"This permanently removes {dialog['name']} from the stash. {dialog['remove_note']}"
    return lead


def _owned_dialog(request, host: EquipHost, *, assignment=None, review=None, kind=None):
    """Build the URL-selected confirmation for an actionable possession on this host.

    Unknown assignments and invalid actions display no panel. Accessory purchase
    panels are built separately by ``accessorise_dialogs`` to avoid duplication.
    """
    from n26.core.operations import (
        MINIMUM_PROCEEDS,
        detachable_children,
        refund_of,
        sale_of,
        trade_points_in,
    )

    if kind is None:
        kind, _ = _asked(request)
    if kind is None or kind == "accessorise":
        return None

    gang = host.gang
    if assignment is None:
        assignment = _held(host, request.GET.get(kind))
    if assignment is None:
        return None
    if kind == "reassign" and assignment.pk in host.bound_items:
        return None
    # Suppress separate removal confirmations for bundled profiles.
    if kind in {"sell", "refund", "remove"} and is_built_in_profile(assignment):
        return None

    # Read recorded payments only when they affect refund availability or wording.
    asks_figures = kind == "refund" or (kind == "remove" and gang.credits_unlimited)
    refunding, paid = refund_of(assignment) if asks_figures else ((), 0)
    points = trade_points_in(refunding)
    # Unlimited-credit purchases with no refundable Trade Points use removal.
    if kind == "refund" and gang.credits_unlimited and not points:
        kind = "remove"

    name = marked_name(assignment.assignable)
    # Use Remove for nested possessions because their top-level weapon remains.
    is_part = assignment.parent_id is not None
    dialog = _panel(request, assignment, kind, host.at) | {
        "stash_host": host.is_stash,
        # Compute removal wording here using the already-loaded payment figures.
        "remove_note": removal_words(gang, paid, points),
    }

    if kind == "sell":
        # Default proceeds to keeping detachable accessories in the stash.
        # Offer that choice only when a stash exists, matching the sale route.
        keepable = (
            detachable_children(assignment)
            if getattr(gang, "stash", None) is not None
            else []
        )
        _, rating, proceeds = sale_of(assignment, keeping=keepable)
        # Explain whether rounding or the minimum sale price determined proceeds.
        halved = proceeds * 2 <= rating + 1
        sale = dialog | {
            "title": f"Sell {name}?",
            "proceeds": proceeds,
            "rating": rating,
            "sum": (
                f"Half of its {rating}¢ rating, rounded up — {proceeds}¢."
                if halved
                else f"{proceeds}¢: half of its {rating}¢ rating is below the "
                f"{MINIMUM_PROCEEDS}¢ minimum sale price."
            ),
            "submit_label": "Sell",
            "submit_variant": "danger",
        }
        if not keepable:
            return sale
        # Show separate proceeds for selling the detachable accessories too.
        _, _, with_extras = sale_of(assignment)
        word = "accessory" if len(keepable) == 1 else "accessories"
        if review:
            return sale | {
                "keepable": ", ".join(str(child.assignable) for child in keepable),
                "keep_label": f"Sell {name} for {proceeds}¢",
                "keep_detail": f"Keep the {word} in the stash.",
                "sell_all_label": f"Sell everything for {with_extras}¢",
                "sell_all_detail": f"Include the {word} in the sale.",
            }
        return sale | {
            # Name the accessories being kept or sold so the choice identifies its contents.
            "keepable": ", ".join(str(child.assignable) for child in keepable),
            "keep_label": f"Stash the {word}",
            "keep_detail": f"Keep to refit later. {proceeds}¢ for the gun alone.",
            "sell_all_label": f"Sell the {word} too",
            "sell_all_detail": f"Everything goes together. {with_extras}¢.",
        }

    if kind == "reassign":
        if host.is_stash and assignment.weapon_accessory_id:
            if review:
                weapons = [
                    {"pk": choice.pk, "label": choice.name} for choice in review.choices
                ]
            else:
                weapons = [
                    {
                        "pk": str(weapon.pk),
                        "label": (
                            f"{marked_name(weapon.assignable)} "
                            f"({weapon.miniature_root.name})"
                            if weapon.miniature_root_id
                            else f"{marked_name(weapon.assignable)} (stash)"
                        ),
                    }
                    for weapon in _gang_weapons(gang)
                ]
            return dialog | {
                "title": f"Fit {name} to a weapon",
                "weapons": weapons,
                "submit_label": "Fit" if weapons else "",
                "submit_variant": "primary",
            }
        models = review.choices if review else _other_models(gang, host.miniature)
        return dialog | {
            "title": f"Move {name}",
            "models": models,
            "submit_label": "Move" if host.is_stash or models else "To the stash",
            "submit_variant": "primary",
        }

    if kind == "fit":
        # Reject Fit panels for non-accessories to prevent invalid self-attachment choices.
        if assignment.weapon_accessory_id is None:
            return None
        # Bundled accessories stay with their granting weapon.
        # Enforce this here because the reassignment operation does not reject them.
        if assignment.caused_by_id is not None:
            return None
        # Offer other weapons without compatibility gating, excluding the current parent.
        weapons = [
            node
            for node in weapons_on(host)
            if node.assignment.pk != assignment.parent_id
        ]
        # Hide Fit when an attached accessory has no alternative weapon; loose ones show the empty state.
        if not weapons and assignment.parent_id is not None:
            return None
        return dialog | {
            "title": f"Fit {name} to a weapon",
            "weapons": [
                {"pk": str(node.assignment.pk), "label": marked_name(node.assignable)}
                for node in weapons
            ],
            "submit_label": "Fit" if weapons else "",
            "submit_variant": "primary",
        }

    if kind == "detach":
        # Detach applies only to independently bought, currently attached accessories.
        if not can_unbolt(assignment):
            return None
        parent = assignment.parent.assignable
        return dialog | {
            "title": f"Take {name} off {parent}?",
            "submit_label": "Detach",
            "submit_variant": "primary",
        }

    if kind == "rechoose":
        from n26.core.browse import offered_choices
        from n26.core.listing import pick_group_props, pick_groups
        from n26.core.operations import option_refunds
        from n26.library.models.assignable import Optioned

        thing = assignment.assignable
        if not isinstance(thing, Optioned) or not thing.offers_a_choice:
            return None
        recorded = list(assignment.chosen_options.select_related("default_set"))
        taken = {row.default_set_id for row in recorded}
        choices = pick_groups(offered_choices(thing), thing_key(thing), taken=taken)
        refunds = option_refunds(assignment, [row.default_set for row in recorded])
        return dialog | {
            "title": f"Change {name}'s options",
            "choices": choices,
            "price_preview": {
                "changing": True,
                "choices": pick_group_props(choices),
                "before": sum(row.default_set.price for row in recorded),
                "held": sorted(str(key) for key in taken),
                "refunds": [
                    {
                        "setKey": str(key),
                        "entries": [
                            {"key": str(row.pk), "paid": entry.paid}
                            for row in rows
                            if (entry := getattr(row, "ledger_entry", None)) is not None
                            and entry.paid
                        ],
                    }
                    for key, rows in refunds.items()
                ],
                "resolution": [
                    {
                        "choose": group.choose if group is not None else "one",
                        "options": [
                            {"setKey": str(option.pk), "price": option.price}
                            for option in options
                        ],
                    }
                    for group, options in thing.grouped_options()
                ],
            },
            "submit_label": "Save options",
            "submit_variant": "success",
        }

    if kind == "refund":
        # Refunds use recorded payments rather than catalogue prices, including founding trade points.
        credits = refunded_credits(gang, paid)
        return dialog | {
            "title": f"Refund {name}?",
            "proceeds": credits,
            "trade_points": points,
            "sum": (
                f"You get {refund_words(gang, paid, points)} back — the amount "
                "paid, not its rating."
                if credits or points
                else "Nothing was paid for this, so nothing comes back."
            ),
            "submit_label": "Refund",
            "submit_variant": "danger",
        }

    return dialog | {
        "title": f"{'Remove' if is_part else 'Delete'} {name}?",
        "submit_label": "Remove" if is_part else "Delete",
        "submit_variant": "danger",
    }


def link_stash_actions(sheet, at, *, refunds=True, bound_items=frozenset()):
    """Add stash action URLs from loaded line data, without querying.

    Offer refunds when credits can return or a founding allowance paid trade points.
    """
    from n26.core.listing import DANGER, LINK, SECONDARY, Action

    bound_ids = {str(pk) for pk in bound_items}
    for line in sheet.stash:
        if not line.id:
            continue
        menu = []
        if line.id not in bound_ids:
            menu.append(
                Action(
                    "Fit to a weapon" if line.is_accessory else "Reassign",
                    LINK,
                    with_query(at, reassign=line.id),
                    SECONDARY,
                )
            )
        menu.append(Action("Sell", LINK, with_query(at, sell=line.id), DANGER))
        if refunds or line.paid_trade_points:
            menu.append(
                Action("Refund", LINK, with_query(at, refund=line.id), SECONDARY)
            )
        menu.append(Action("Delete", LINK, with_query(at, remove=line.id), DANGER))
        line.menu = stash_menu(menu)


def stash_menu(actions):
    """Order ordinary links before destructive links, separating each destructive action."""
    from n26.core.listing import DANGER, LINK

    def entry(action, separator_before=False):
        if action.kind != LINK:
            raise ValueError(f"A stash menu draws links only, not {action.kind!r}")
        return {
            "label": action.label,
            "href": action.target,
            "tone": "danger" if action.tone == DANGER else "default",
            "separator_before": separator_before,
        }

    actions = tuple(actions)
    separate = len(actions) > 1
    return tuple(entry(a) for a in actions if a.tone != DANGER) + tuple(
        entry(a, separate) for a in actions if a.tone == DANGER
    )


def link_possession_actions(model_card, host, *, refunds=True):
    """Add equipment action links from the host's loaded possession tree.

    Unassigned grants and preview content remain unlinked. Refund availability
    uses the same credit and founding-allowance rules as catalogue listings.
    """
    from dataclasses import replace

    from n26.core.listing import copy_row
    from n26.core.owned import possessions

    copies, parts = {}, {}
    for held in possessions(host).values():
        for copy in held:
            row = copy_row(copy, refunds=refunds)
            copies[row.id] = row
            for part in row.parts:
                parts[part.id] = part

    def linked(lines):
        return [
            replace(line, sell=row.sell, more=row.more)
            if (row := copies.get(line.id))
            else line
            for line in lines
        ]

    model_card.equipment = linked(model_card.equipment)
    # Apply possession menus to category-specific gear groups too.
    for group in model_card.gear_groups:
        group.lines = linked(group.lines)
    for weapon in model_card.weapons:
        if row := copies.get(weapon.id):
            weapon.sell = row.sell
            weapon.more = row.more
            weapon.accessorise = row.accessorise
        weapon.accessories = [
            replace(line, sell=part.sell, more=part.more)
            if (part := parts.get(line.id))
            else line
            for line in weapon.accessories
        ]
        for profile in weapon.profiles:
            if part := parts.get(profile.id):
                profile.sell = part.sell
                profile.more = part.more


def _back_to(request, assignment, gang):
    """Infer the source screen and navigation state before an assignment moves."""
    if assignment.stash_root_id or assignment.stash_id:
        base = reverse("n26-equip-gang", args=[gang.pk])
    elif assignment.miniature_root_id:
        base = reverse("n26-equip", args=[assignment.miniature_root_id])
    else:
        base = reverse("n26-gang", args=[gang.pk])
    where = {
        key: value
        for key in ("list", "section", "owned", "dismissed")
        if (value := request.POST.get(key, ""))
    }
    return with_query(base, **where) if where else base


def _return_to(request, fallback):
    return _safe_redirect(request, request.POST.get("return"), fallback_url=fallback)


def _unchanged(request, back):
    """Return queued messages without a row update, or redirect an ordinary submission."""
    if not is_htmx(request):
        return _return_to(request, back)
    return no_update(request)


def _acted(request, touched, gang, back, also=""):
    """Update affected htmx rows and close the panel, or redirect to the source page.

    Preserve expanded-row state from POST. ``also`` identifies another changed
    row on that same screen.
    """
    from n26.core.views.equip import render_update

    if not is_htmx(request):
        return _return_to(request, back)

    response = render_update(
        request,
        gang,
        touched.key,
        miniature=touched.miniature,
        list_param=request.POST.get("list", "")[:100],
        expanded_key=request.POST.get("owned", "")[:200],
        at=back,
        closed=True,
        also=also,
    )
    response["HX-Replace-Url"] = back
    return response


def _owned_action(request, pk, action):
    """Adapt one shared equipment action to native redirects or htmx updates."""
    from uuid import UUID

    from n26.core.equip_purchase import UnavailableEquipment
    from n26.core.models import Assignment, EquipReceipt
    from n26.core.owned_actions import change
    from n26.core.views.permissions import _own_gang_or_404

    if _campaign_form_json(request):
        from n26.core.fighter_edit_commands import equipment_command

        return equipment_command(request, pk, action)

    try:
        request_key = UUID(request.POST.get("request_key", ""))
    except ValueError, AttributeError:
        request_key = None
    receipt = (
        EquipReceipt.objects.select_related("gang")
        .filter(
            request_key=request_key,
            actor=request.user,
            payload__assignment=str(pk),
            result__has_key="touched",
            gang__owner=request.user,
            gang__archived=False,
        )
        .first()
        if request_key
        else None
    )
    if receipt is not None:
        gang = _own_gang_or_404(request, receipt.gang_id)
        source_model = receipt.result["touched"]["miniature"]
        base = (
            reverse("n26-equip", args=[source_model])
            if source_model
            else reverse("n26-equip-gang", args=[gang.pk])
        )
        where = {
            name: request.POST[name]
            for name in ("list", "section", "owned", "dismissed")
            if request.POST.get(name)
        }
        back = with_query(base, **where) if where else base
    else:
        if request_key:
            from django.core.exceptions import ValidationError

            try:
                assignment = Assignment.objects.select_related("gang_root").get(pk=pk)
            except Assignment.DoesNotExist, ValidationError:
                raise Http404("No such possession") from None
            gang = _own_gang_or_404(request, assignment.gang_root_id)
        else:
            assignment = _possession_or_404(request, pk)
            gang = assignment.gang_root
        back = _back_to(request, assignment, gang)
    try:
        result = change(
            gang,
            request.user,
            action,
            pk,
            request.POST,
            include_staged=sees_staged(request.user),
            review_stash="stash_review" in request.POST,
        )
    except UnavailableEquipment as error:
        raise Http404(error.public_message) from None
    if result.refused:
        messages.error(request, result.refused)
        return _unchanged(request, back)
    owned_feedback(request, result)
    if not result.changed:
        return _unchanged(request, back)
    if result.detached_to_stash and is_htmx(request):
        response = HttpResponse(status=200)
        response["HX-Redirect"] = back
        return response
    return _acted(request, result.touched, gang, back, also=result.also)


def owned_feedback(request, result, *, notify=True):
    """Deliver shared action feedback without repeating analytics on replay."""
    from n26.analytics import EventVerb, N26Noun, record

    if notify:
        getattr(messages, result.tone)(request, result.message)
    if result.facts is not None:
        record(
            request,
            N26Noun.ASSIGNMENT,
            {
                "create": EventVerb.CREATE,
                "update": EventVerb.UPDATE,
                "archive": EventVerb.ARCHIVE,
            }[result.verb],
            result.assignment,
            **result.facts,
        )


@_campaign_form_login
@require_POST
def sell_assignment(request, pk):
    """Sell a possession through the shared equipment command."""
    return _owned_action(request, pk, "sell")


@_campaign_form_login
@require_POST
def reassign_assignment(request, pk):
    """Reassign a possession through the shared equipment command."""
    return _owned_action(request, pk, "reassign")


@_campaign_form_login
@require_POST
def rechoose_assignment(request, pk):
    """Rechoose a possession through the shared equipment command."""
    return _owned_action(request, pk, "rechoose")


@_campaign_form_login
@require_POST
def accessorise_assignment(request, pk):
    """Accessorise a possession through the shared equipment command."""
    return _owned_action(request, pk, "accessorise")


@_campaign_form_login
@require_POST
def remove_assignment(request, pk):
    """Remove a possession through the shared equipment command."""
    return _owned_action(request, pk, "remove")


@_campaign_form_login
@require_POST
def refund_assignment(request, pk):
    """Refund a possession through the shared equipment command."""
    return _owned_action(request, pk, "refund")


def _campaign_counter_update(request, assignment, gang, back, *, close=False):
    """Refresh a gang counter and, when displayed, its campaign table."""
    from n26.core.card import build_gang_card, build_modifier_index, carriers
    from n26.core.effects import compute_gang
    from n26.core.render import build_campaign_block
    from n26.core.views.htmx import with_toasts

    card = build_gang_card(gang)
    index = build_modifier_index(carriers(card, *card.members.values()))
    block = build_campaign_block(card, index=index, computed=compute_gang(card, index))
    if block is None:
        return no_update(request)
    link_counters(block, back=back, adjust=True)
    counter = next(
        (line for line in block.counters if line.assignment_id == str(assignment.pk)),
        None,
    )
    if counter is None:
        return no_update(request)
    messages.success(request, f"{counter.name} is now {counter.value}.")

    from n26.core.views.campaigns import refreshed_gang_table

    sheet = refreshed_gang_table(
        request, block.campaign_id, back, str(assignment.pk) if close else ""
    )
    return with_toasts(
        request,
        render(
            request,
            "n26/includes/campaign_counter_update.html",
            {
                "counter": counter,
                "sheet": sheet,
                "redrawn": True,
                "close_dialog": close,
                "steps": back == reverse("n26-gang", args=[gang.pk]),
            },
        ),
    )


def _counter_snapshot(assignment, gang, miniature):
    from n26.core.models import CounterValue

    value = (
        CounterValue.objects.filter(assignment=assignment)
        .values_list("value", flat=True)
        .first()
    )
    if value is None:
        value = assignment.assignable.minimum
    return {
        "recorded": value,
        "value": _shown_counter_value(assignment, gang, miniature, value),
    }


def _shown_counter_value(assignment, gang, miniature, recorded):
    """Read the displayed total including computed contributions, falling back to storage."""
    if miniature is None:
        from n26.core.card import build_gang_card, build_modifier_index, carriers
        from n26.core.effects import compute_gang
        from n26.core.render import build_campaign_block

        card = build_gang_card(gang)
        index = build_modifier_index(carriers(card, *card.members.values()))
        block = build_campaign_block(
            card, index=index, computed=compute_gang(card, index)
        )
        lines = () if block is None else block.counters
    else:
        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute
        from n26.core.render import build_model_card

        own = build_card(miniature)
        card = build_model_card(
            miniature,
            card=own,
            computed=compute(own, build_modifier_index(carriers(own))),
            rank_summaries=(),
        )
        lines = card.counters
    line = next(
        (item for item in lines if item.assignment_id == str(assignment.pk)),
        None,
    )
    return recorded if line is None else line.value


def _model_step(request, pk):
    """A step from the Options card needs a receipt, without an equipment read."""
    from n26.core.equip_purchase import UnavailableEquipment
    from n26.core.fighter_edit_commands import refused, terminal_refusal
    from n26.core.model_card_commands import tally_step
    from n26.core.views.permissions import _own_gang_or_404, model_card_key

    data = request.POST
    gang = _own_gang_or_404(request, data.get("gang"))
    model = data.get("model", "")
    card = model_card_key(request, gang, model)
    if data.get("change") not in {"1", "-1"}:
        return refused("Add or remove one point at a time.")
    try:
        result = tally_step(
            gang,
            request.user,
            pk,
            data,
            model_key=model,
            require_key=True,
            settle_unavailable=True,
        )
    except UnavailableEquipment as error:
        return refused(error.public_message)
    if result.terminal:
        return terminal_refusal(
            data["request_key"],
            {"__all__": [result.refused]},
            cardKey=card,
        )
    if result.refused:
        return refused(result.refused, status=409 if result.conflict else 422)
    counter_feedback(request, gang, result)
    return JsonResponse(
        {
            "requestKey": data["request_key"],
            "cardKey": card,
            "notice": "This change was already saved."
            if result.replayed
            else f"{result.name} saved.",
        }
    )


@_campaign_form_login
@require_http_methods(["GET", "POST"])
def tally_counter(request, pk):
    """Adjust an authorised counter through an operation, respecting its minimum.

    Ordinary changes use a bounded signed amount. Income editing targets the
    displayed total and derives its stored adjustment from contributions under
    the gang lock; reset restores its minimum. Recheck archived assignments
    inside the operation.

    Gang owners can adjust their counters. Campaign arbitrators can also adjust
    counters caused by the gang's active campaign membership.
    """
    from uuid import UUID

    from n26.analytics import EventVerb, N26Noun, record
    from n26.core.forms import CounterAdjustmentForm, IncomeValueForm
    from n26.core.operations import Refusal, operation
    from n26.core.views.edit import render_card_update
    from n26.core.views.permissions import _campaign_counter_or_404
    from n26.library.models import Counter

    if request.method == "POST" and request.POST.get("source") == "model":
        return _model_step(request, pk)

    if (
        request.method == "POST"
        and "adjust" not in request.POST
        and "reset" not in request.POST
    ):
        from n26.core.equip_purchase import UnavailableEquipment
        from n26.core.model_card_commands import tally_step
        from n26.core.models import EquipReceipt, Miniature
        from n26.core.views.permissions import _own_gang_or_404

        try:
            request_key = UUID(request.POST.get("request_key", ""))
        except ValueError, AttributeError:
            request_key = None
        receipt = (
            EquipReceipt.objects.filter(
                request_key=request_key,
                actor=request.user,
                gang__owner=request.user,
                gang__archived=False,
                payload__format="counter-step-v1",
                payload__assignment=str(pk),
            ).first()
            if request_key
            else None
        )
        if receipt is not None:
            gang = _own_gang_or_404(request, receipt.gang_id)
            model_key = receipt.payload["model"]
            miniature = (
                Miniature.objects.filter(
                    pk=model_key, membership__gang=gang, membership__archived=False
                ).first()
                if model_key
                else None
            )
            try:
                result = tally_step(
                    gang,
                    request.user,
                    pk,
                    request.POST,
                    require_key=True,
                    model_key=model_key,
                )
            except UnavailableEquipment as error:
                raise Http404(error.public_message) from None
            return _counter_step_response(
                request, gang, miniature, result, request.POST.get("back", "")[:500]
            )

    assignment = _campaign_counter_or_404(request, pk)
    if not isinstance(assignment.assignable, Counter):
        raise Http404("Not a counter")
    gang = assignment.gang_root
    miniature = assignment.miniature_root
    name = str(assignment.assignable)
    from n26.library.income import is_income_counter

    income = miniature is None and is_income_counter(assignment.assignable)
    resetting = request.method == "POST" and "reset" in request.POST
    if resetting and not income:
        raise Http404("Not an income adjustment")
    data = request.GET if request.method == "GET" else request.POST
    back = data.get("back", "")[:500]
    here = reverse("n26-gang", args=[gang.pk])
    adjusting = request.method == "GET" or "adjust" in request.POST
    setting_income = (
        income
        and not resetting
        and (request.method == "GET" or (adjusting and "value" in request.POST))
    )
    wants_json = (
        adjusting
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )
    if adjusting:
        back = _safe_redirect(request, back, here).url
        if setting_income:
            form = IncomeValueForm(request.POST if request.method == "POST" else None)
        else:
            # Calculate reset under the gang lock; use a valid negative step to enter that branch.
            form = CounterAdjustmentForm(
                {"change": -1}
                if resetting
                else request.POST
                if request.method == "POST"
                else None,
                maximum=MOST_A_TALLY_MOVES,
            )
        field_name = "value" if setting_income else "change"

        def adjustment_page():
            from uuid import uuid4

            if wants_json and request.method == "POST":
                return JsonResponse({"errors": dict(form.errors)}, status=422)
            snapshot = _counter_snapshot(assignment, gang, miniature)
            total = snapshot["value"]
            value = snapshot["recorded"]
            preview = {
                "value": total,
                "recorded": value,
                "minimum": assignment.assignable.minimum,
                "change": "" if setting_income else str(form["change"].value() or ""),
                "inputValue": str(form["value"].value() or "")
                if setting_income and form.is_bound
                else str(total),
                "errors": list(form[field_name].errors),
                "maximum": MOST_A_TALLY_MOVES,
                "isIncome": income,
            }
            if wants_json or not is_htmx(request):
                from django.middleware.csrf import get_token

                preview["page"] = {
                    "requestKey": str(uuid4()),
                    "recoveryKey": f"counter-adjust:{request.user.pk}:{assignment.pk}",
                    "title": f"Edit {name}",
                    "action": reverse("n26-tally", args=[assignment.pk]),
                    "csrfToken": get_token(request),
                    "submitLabel": "Save",
                    "cancelUrl": back,
                    "back": back,
                    "breadcrumbs": [
                        {
                            "label": gang.name,
                            "href": reverse("n26-gang", args=[gang.pk]),
                        },
                        {"label": f"Edit {name}"},
                    ],
                }
            if wants_json:
                return JsonResponse(preview)
            response = render(
                request,
                "n26/includes/campaign_counter_dialog.html"
                if is_htmx(request)
                else "n26/adjust_counter.html",
                {
                    "form": form,
                    "assignment": assignment,
                    "gang": gang,
                    "name": name,
                    "value": value,
                    "counter_preview": preview,
                    "back": back,
                    "maximum": MOST_A_TALLY_MOVES,
                    "reopened": request.method == "POST",
                },
            )
            if is_htmx(request) and request.method == "GET":
                response["HX-Replace-Url"] = request.get_full_path()
            return response

        if request.method == "GET" or not form.is_valid():
            return adjustment_page()
        change = 0 if setting_income else form.cleaned_data["change"]
    else:
        try:
            change = int(request.POST.get("change", ""))
        except ValueError:
            raise Http404("Not a change to make") from None
    if not setting_income and (not change or abs(change) > MOST_A_TALLY_MOVES):
        # Reject zero and oversized direct steps to avoid empty history events and integer overflow.
        raise Http404("Not a change to make")

    if miniature is not None and not adjusting and gang.owner_id == request.user.pk:
        from n26.core.equip_purchase import UnavailableEquipment
        from n26.core.model_card_commands import tally_step

        try:
            result = tally_step(
                gang, request.user, pk, request.POST, model_key=str(miniature.pk)
            )
        except UnavailableEquipment as error:
            raise Http404(error.public_message) from None
        return _counter_step_response(request, gang, miniature, result, back)

    if wants_json:
        from n26.core.models import EquipReceipt

        try:
            key = UUID(request.POST.get("request_key", ""))
        except ValueError:
            return JsonResponse(
                {"errors": {"__all__": ["Reopen the counter to save this change."]}},
                status=422,
            )
        payload = {
            "format": "counter-adjustment-v1",
            "assignment": str(pk),
            "intent": "reset" if resetting else field_name,
            "amount": None if resetting else form.cleaned_data[field_name],
            "baseline": request.POST.get("baseline", ""),
        }
    try:
        with operation(gang, actor=request.user) as op:
            if (
                type(assignment)
                .objects.filter(pk=assignment.pk, archived=True)
                .exists()
            ):
                raise Refusal(f"{name} is no longer on {gang.name}.")
            assignment = _campaign_counter_or_404(request, pk)
            if assignment.gang_root_id != gang.pk:
                raise Http404
            if wants_json:
                receipt = EquipReceipt.objects.filter(
                    gang=gang, request_key=key
                ).first()
                if receipt:
                    if (
                        receipt.actor_id != request.user.pk
                        or receipt.payload != payload
                    ):
                        return JsonResponse(
                            {
                                "errors": {
                                    "__all__": [
                                        "This save key was used for another change. Reopen the counter."
                                    ]
                                }
                            },
                            status=409,
                        )
                    return _counter_result(
                        request, assignment, gang, miniature, back, key
                    )
                if income:
                    current = _counter_snapshot(assignment, gang, miniature)
                    if (
                        payload["baseline"]
                        != f"{current['value']}:{current['recorded']}"
                    ):
                        return JsonResponse(
                            {
                                "current": current,
                                "errors": {
                                    "__all__": [
                                        "Income changed. Review the current amounts before saving."
                                    ]
                                },
                            },
                            status=409,
                        )
            if setting_income or (adjusting and change < 0):
                from n26.core.models import CounterValue

                value = (
                    CounterValue.objects.filter(assignment=assignment)
                    .values_list("value", flat=True)
                    .first()
                )
                if value is None:
                    value = assignment.assignable.minimum
                if setting_income:
                    contributions = _shown_counter_value(
                        assignment, gang, miniature, value
                    ) - max(assignment.assignable.minimum, value)
                    adjustment = form.cleaned_data["value"] - contributions
                    if adjustment < assignment.assignable.minimum:
                        raise Refusal(
                            f"Income cannot be lower than {contributions + assignment.assignable.minimum}¢ from contributions and the counter minimum."
                            if assignment.assignable.minimum
                            else f"Income cannot be lower than the total contributions of {contributions}¢."
                        )
                    if adjustment > 2147483647:
                        raise Refusal("The adjustment cannot exceed 2147483647¢.")
                    change = adjustment - value
                elif value == 0 and assignment.assignable.minimum == 0:
                    raise Refusal(
                        "This counter is already 0. Enter a positive amount to increase it."
                    )
                if resetting:
                    change = assignment.assignable.minimum - value
            standing = op.tally(assignment, change) if change else value
            if wants_json:
                op.record_equip_receipt(key, payload, {"standing": standing})
    except Refusal as refusal:
        if adjusting:
            form.add_error(field_name, str(refusal))
            return adjustment_page()
        messages.error(request, str(refusal))
        if is_htmx(request):
            # Keep existing page state and deliver the refusal as a toast.
            return no_update(request)
        return _safe_redirect(request, back, here)

    record(
        request,
        N26Noun.ASSIGNMENT,
        EventVerb.UPDATE,
        assignment,
        gang_id=str(gang.pk),
        miniature_id=str(miniature.pk) if miniature else None,
        thing=name,
        action="tally",
        change=change,
    )
    if wants_json:
        return _counter_result(request, assignment, gang, miniature, back, key)
    if miniature is not None and is_htmx(request):
        # Inline steps update without a toast; dialog adjustments announce the result and close the panel.
        landing = back or reverse("n26-edit-fighter", args=[miniature.pk])
        if adjusting:
            response = render_card_update(
                request,
                miniature,
                landing,
                close_counter_dialog=True,
                announce_counter=str(assignment.pk),
            )
            response["HX-Replace-Url"] = landing
            return response
        return render_card_update(request, miniature, landing)
    if miniature is None and is_htmx(request):
        response = _campaign_counter_update(
            request, assignment, gang, back or here, close=adjusting
        )
        if adjusting:
            response["HX-Replace-Url"] = back or here
        return response
    if adjusting:
        if setting_income:
            messages.success(request, f"{name} is now {form.cleaned_data['value']}¢.")
        else:
            messages.success(request, f"{name}: recorded value is now {standing}.")
    else:
        messages.success(request, f"{name} is now {standing}.")
    return _safe_redirect(request, back, here)


def _counter_result(request, assignment, gang, miniature, back, key):
    from n26.core.campaign_table import gang_table_props
    from n26.core.models import CampaignMembership
    from n26.library.income import is_income_counter

    result = {**_counter_snapshot(assignment, gang, miniature), "requestKey": str(key)}
    counter = assignment.assignable
    unit = "¢" if miniature is None and is_income_counter(counter) else ""
    result["notice"] = f"{counter} changed to {result['value']}{unit}."
    if request.POST.get("table") and miniature is None:
        campaign_id = (
            CampaignMembership.objects.filter(gang=gang, left__isnull=True)
            .values_list("campaign_id", flat=True)
            .first()
        )
        if campaign_id:
            from n26.core.views.campaigns import refreshed_gang_table

            sheet = refreshed_gang_table(request, campaign_id, back, str(assignment.pk))
            if sheet:
                result["table"] = gang_table_props(sheet)
    return JsonResponse(result)


def counter_feedback(request, gang, result):
    """Record a direct counter step once; inline controls need no success message."""
    from n26.analytics import EventVerb, N26Noun, record

    if result.replayed:
        return
    assignment = result.assignment
    record(
        request,
        N26Noun.ASSIGNMENT,
        EventVerb.UPDATE,
        assignment,
        gang_id=str(gang.pk),
        miniature_id=str(assignment.miniature_root_id),
        thing=result.name,
        action="tally",
        change=result.change,
    )


def _counter_step_response(request, gang, miniature, result, back):
    """Refresh a model counter in place or return a native submission to its source."""
    from n26.core.views.edit import render_card_update

    fallback = reverse("n26-gang", args=[gang.pk])
    if result.refused:
        messages.error(request, result.refused)
        return (
            no_update(request)
            if is_htmx(request)
            else _safe_redirect(request, back, fallback)
        )
    counter_feedback(request, gang, result)
    if miniature is not None and is_htmx(request):
        return render_card_update(
            request, miniature, back or reverse("n26-edit-fighter", args=[miniature.pk])
        )
    messages.success(request, f"{result.name} is now {result.value}.")
    return _safe_redirect(request, back, fallback)
