"""Prepare Fighter Edit facts for the initial page and in-place reads."""

from urllib.parse import urlencode

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.departure_display import editor_departure
from n26.core.equip_display import choices_data, dialog_data
from n26.core.fighter_edit_activity import activity_props
from n26.core.fighter_edit_status import status_dialog_props
from n26.core.hire_display import figures_data
from n26.core.model_card_display import choice_control, model_card_props
from n26.core.navigation import (
    fighter_switcher,
    model_navigation_key,
    model_screen_tabs,
    switcher_props,
)
from n26.core.owned import DIALOGS, with_query
from n26.core.people import person_link
from n26.core.templatetags.pick_list import pick_list_props
from n26.core.views.edit import card_screen, request_edit_dialog_addresses
from n26.core.widgets import rich_text_field_props


def _edits(context, name, label):
    offer, more = context[f"{name}_edits"], context[f"{name}_more"]
    if not offer and not more:
        return None
    return pick_list_props(
        offer,
        more,
        name=name + "s",
        add_label=f"Add a {label}",
        placeholder=f"Search {label}s",
        save=f"Save {label}s",
        reset_form=f"reset-{name}s" if context[f"{name}_edits_dirty"] else "",
    )


def _equipment_dialog(request, context, host):
    dialog = context["dialog"]
    if not dialog:
        return None
    _, key = next(
        ((kind, request.GET[kind]) for kind in DIALOGS if request.GET.get(kind)),
        ("", ""),
    )
    choices = None
    if dialog["kind"] == "rechoose":
        from n26.core.browse import offered_choices
        from n26.core.views.owned import _held

        assignment = _held(host, key)
        if assignment is not None:
            taken = {
                option.default_set_id for option in assignment.chosen_options.all()
            }
            choices = choices_data(offered_choices(assignment.assignable), taken=taken)
    return dialog_data(dialog, key, choices=choices)


def _counter_dialog(request, miniature):
    key = request.GET.get("counter")
    if not key:
        return None
    from django.http import Http404

    from n26.core.model_card_commands import MOST_A_TALLY_MOVES
    from n26.core.models import CounterValue
    from n26.core.views.owned import _shown_counter_value
    from n26.core.views.permissions import _campaign_counter_or_404
    from n26.library.models import Counter

    try:
        assignment = _campaign_counter_or_404(request, key)
    except Http404:
        return None
    counter = assignment.assignable
    if assignment.miniature_root_id != miniature.pk or not isinstance(counter, Counter):
        return None
    recorded = (
        CounterValue.objects.filter(assignment=assignment)
        .values_list("value", flat=True)
        .first()
    )
    if recorded is None:
        recorded = counter.minimum
    return {
        "assignment": str(assignment.pk),
        "name": str(counter),
        "value": _shown_counter_value(assignment, miniature.gang, miniature, recorded),
        "recorded": recorded,
        "minimum": counter.minimum,
        "maximum": MOST_A_TALLY_MOVES,
    }


def fighter_edit_props(request, context, host):
    """Project linked card and form controls without duplicating their domain rules."""
    miniature, gang, card = (
        context["miniature"],
        context["gang"],
        context["card"],
    )
    at, _ = card_screen(miniature, request.get_full_path())
    addresses = request_edit_dialog_addresses(request, miniature)
    badges = {}
    owner = person_link(gang.owner, badges)
    owner["badge"] = badges.get(owner.get("badge"))
    card_data = model_card_props(
        card, rename_href=addresses.rename, status_href=context["status_href"]
    )
    card_data["stored"]["baseRatingHref"] = addresses.rating
    card_data["stored"]["ratingReceipt"] = card.rating_breakdown.get("receipt")
    adjustments = {
        counter.assignment_id: counter.adjust_href for counter in card.counters
    }
    for row in card_data["details"]:
        for part in row["parts"]:
            if part["kind"] == "counter":
                control = part["control"]
                control["adjustHref"] = adjustments.get(control["assignment"], "")

    skills = None
    if context["skills"] is not None:
        skills = {
            **pick_list_props(
                context["skills"],
                context["skills_more"],
                name="skills",
                add_label="Add a skill",
                placeholder="Search skills and powers",
                grouped=True,
                added_label="From other sets",
                save="Save skills",
            ),
            "tab": context["skills_tab"],
            "tabs": [
                {
                    **tab,
                    "href": with_query(tab["href"], dismissed="show")
                    if request.GET.get("dismissed") == "show"
                    else tab["href"],
                }
                for tab in context["skills_tabs"]
            ],
            "empty": context["skills"].is_empty,
        }

    stats = [
        {
            "name": cell.name,
            "label": cell.short_name,
            "description": cell.full_name,
            "value": cell.value if cell.value is not None else "",
            "placeholder": cell.placeholder,
            "highlighted": cell.highlighted,
            "firstOfGroup": cell.first_of_group,
            "error": str(cell.error) if cell.error else "",
        }
        for cell in context["statline_cells"] or []
    ]
    gang_href = reverse("n26-gang", args=[gang.pk])
    menu = []
    if context["result_history"]:
        menu.append({"label": "Result history", "href": "#n26-result-history"})
    if context["mark_href"]:
        if miniature.status == "ransomed":
            menu.append({"label": "Pay ransom…", "href": context["status_href"]})
        menu.append({"label": "Mark as…", "href": context["mark_href"]})
    if context["may_clone"]:
        menu.append(
            {
                "label": "Clone model",
                "href": reverse("n26-clone-fighter", args=[miniature.pk]),
            }
        )
    if context["may_refund"]:
        menu.append({"label": "Refund", "href": f"{gang_href}?refund={miniature.pk}"})
    menu.append(
        {
            "label": "Delete",
            "href": f"{gang_href}?delete={miniature.pk}",
            "tone": "danger",
        }
    )

    return {
        "id": str(miniature.pk),
        "gangId": str(gang.pk),
        "gangName": gang.name,
        "gangHref": gang_href,
        "name": miniature.name,
        "role": context["role"],
        "owner": owner,
        "card": card_data,
        "tabs": model_screen_tabs(miniature, "edit"),
        "switcher": switcher_props(
            fighter_switcher(gang, miniature, route="n26-edit-fighter"), hotkey="r"
        ),
        "menu": [
            {"tone": "default", "separatorBefore": False, **item} for item in menu
        ],
        "figures": figures_data(
            gang,
            context["summary"],
            trade_points_href=context["trade_points_href"],
            credits_href=context["credits_href"],
        ),
        "notes": rich_text_field_props(
            context["form"]["notes"],
            label="Notes",
            description=(
                "Anyone who can view the gang can read these notes. "
                "They appear on the card, the gang’s notes page and printed cards."
            ),
        ),
        "lore": rich_text_field_props(
            context["lore_form"]["lore"],
            label="Lore",
            description="The model’s story is public on its card and the gang’s lore page.",
        ),
        "editRevisions": context["edit_revisions"],
        "picture": {
            "imageUrl": context["picture_url"],
            "ratio": str(context["picture_shape"]),
            "maxPx": context["picture_max"],
        },
        "stats": stats,
        "skills": skills,
        "subtypes": _edits(context, "subtype", "subtype"),
        "rules": _edits(context, "rule", "special rule"),
        "dismissed": [
            choice_control(choice) | {"href": "", "dismissHref": ""}
            for choice in card.dismissed_choices
        ],
        "activity": activity_props(context),
        "renameDialog": context["rename_dialog"],
        "ratingDialog": context["rating_dialog"],
        "equipmentDialog": _equipment_dialog(request, context, host),
        "departureDialog": editor_departure(request, miniature),
        "statusDialog": status_dialog_props(request, miniature),
        "counterDialog": _counter_dialog(request, miniature),
        "csrfToken": get_token(request),
        "recoveryKey": f"fighter-edit:{request.user.pk}:{miniature.pk}",
        "navigationKey": model_navigation_key(request.user, gang),
        "here": at,
        "signInHref": reverse("account_login")
        + "?"
        + urlencode({"next": request.get_full_path()}),
    }
