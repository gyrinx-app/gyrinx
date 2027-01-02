"""Display props for editing a modifier and attaching one to selected content."""

from django.middleware.csrf import get_token
from django.template.defaultfilters import capfirst
from django.urls import reverse

from n26.library.props.modifier_create import (
    conditions_props,
    field_props,
    form_fields,
)


def edit_page_props(
    request,
    *,
    modifier,
    composer,
    who_card,
    what_card,
    carriers,
    carrier_said,
    shared,
    add_condition_href,
):
    """Build the modifier-edit island props from the view's composer state."""
    return {
        "action": reverse("authoring-modifier", args=[modifier.pk]),
        "csrfToken": get_token(request),
        "carriersTitle": "Carried by",
        "carriers": [_carrier_props(carrier) for carrier in carriers],
        "shared": shared,
        "sharedTitle": "This modifier is shared",
        "sharedText": (
            f"{carrier_said}, and a change here changes what every one of them does."
        ),
        "emptyCarriers": (
            "Nothing carries this yet — it is waiting in the attach picker on "
            "every page that can take a modifier."
        ),
        "editTitle": "Correct this modifier",
        "editDescription": (
            "Its scope and effect stay the kinds they are; everything inside "
            "them can be changed."
        ),
        "errors": [str(error) for error in composer.non_field_errors()],
        "whoTitle": "Who it reaches",
        "whatTitle": "What it does",
        "whoCard": _kind_card(who_card),
        "whatCard": _kind_card(what_card),
        "whoFields": form_fields(composer.who_form),
        "whatFields": form_fields(composer.what_form),
        "conditions": conditions_props(composer),
        "addConditionHref": add_condition_href,
        "addConditionLabel": "Add a condition",
        "removeConditionLabel": "Remove this condition",
        "name": field_props(composer["name"]),
        "submitLabel": "Save changes",
        "deleteTitle": "Delete",
        "deleteText": (
            "Deleting removes the modifier itself, so everything that carries "
            "it loses what it does."
        ),
        "deleteHref": reverse("authoring-modifier-delete", args=[modifier.pk]),
        "deleteLabel": "Delete this modifier",
    }


def attach_page_props(
    request,
    *,
    kind,
    verbose_name,
    verbose_name_plural,
    noun,
    rows,
    attachable_modifiers,
    selection,
):
    """Build the attach-modifier island props for a reviewed selection."""
    count = len(rows)
    plural = capfirst(verbose_name_plural)
    return {
        "title": f"Attach a modifier to {count} {noun}",
        "lead": (
            f"This attaches the modifier to each {verbose_name} below. One that "
            "already carries it is left as it is."
        ),
        "breadcrumbs": [
            {"label": "Content management", "href": reverse("authoring-index")},
            {"label": plural, "href": reverse("authoring-leaf", args=[kind])},
            {"label": "Attach a modifier"},
        ],
        "action": reverse("authoring-attach-modifier", args=[kind]),
        "csrfToken": get_token(request),
        "selection": selection or "",
        "pks": [] if selection else [str(row["pk"]) for row in rows],
        "attachTitle": "What to attach",
        "modifierLabel": "Modifier",
        "modifierPlaceholder": "Pick a modifier",
        "modifiers": [
            {"pk": str(modifier["pk"]), "label": modifier["label"]}
            for modifier in attachable_modifiers
        ],
        "rowsTitle": f"{plural} it goes on",
        "rows": [_attach_row_props(row) for row in rows],
        "submitLabel": f"Attach to {count} {noun}",
        "cancelUrl": reverse("authoring-leaf", args=[kind]),
    }


def _kind_card(card):
    if not card:
        return None
    return {"label": capfirst(card["label"]), "blurb": card["blurb"]}


def _carrier_props(carrier):
    return {
        "pk": str(carrier["pk"]),
        "label": carrier["label"],
        "qualifier": carrier.get("qualifier") or "",
        "url": carrier.get("url") or "",
        "staged": bool(carrier.get("staged")),
        "kindName": carrier["kind_name"],
        "help": carrier.get("help") or "",
    }


def _attach_row_props(row):
    return {
        "pk": str(row["pk"]),
        "label": row["label"],
        "qualifier": row.get("qualifier") or "",
        "url": row.get("url") or "",
        "staged": bool(row.get("staged")),
        "help": row.get("help") or "",
    }
