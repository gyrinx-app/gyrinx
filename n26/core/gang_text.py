"""Display props for the public gang lore and notes pages.

Models with neither writing nor a picture are left off: the page is a reading
list, not the roster. A gang-wide gap stays named even when a model still has
writing, because the two are separate texts.
"""

from django.urls import reverse

from n26.badges import svg_tree
from n26.core.confirm_page import page_owner
from n26.core.hire_display import figures_data
from n26.core.render import roster, summarise_roster
from n26.core.templatetags.artwork import safe_artwork
from n26.core.templatetags.richtext import rich_text_nodes
from n26.core.templatetags.theme import css_color
from n26.core.views.permissions import credits_href, trade_points_href

_LABELS = {"lore": "Lore", "notes": "Notes"}
_GAPS = {
    "lore": "No gang-wide lore yet. Add it via ",
    "notes": "No gang-wide notes yet. Add them via ",
}


def writing_props(request, gang, field):
    """JSON props for one writing page. ``field`` is ``lore`` or ``notes``."""
    yours = gang.owner_id is not None and gang.owner_id == getattr(
        request.user, "id", None
    )
    members = roster(gang)
    prose = getattr(gang, field) or ""
    image = gang.image.url if gang.image else ""
    edit = reverse("n26-edit-gang", args=[gang.pk]) + "?tab=notes" if yours else ""
    entries = []
    for model in members:
        written = getattr(model, field) or ""
        picture = model.image.url if model.image else ""
        if not written and not picture:
            continue
        profile = ""
        if (
            model.membership
            and model.membership.profile
            and str(model.membership.profile) != model.name
        ):
            profile = str(model.membership.profile)
        entries.append(
            {
                "name": model.name,
                "profile": profile,
                "imageUrl": picture,
                "imageAlt": f"A picture of {model.name}" if picture else "",
                "prose": rich_text_nodes(written),
                "editUrl": reverse("n26-edit-fighter", args=[model.pk])
                if yours
                else "",
            }
        )
    return {
        "kind": field,
        "title": gang.name,
        "pageLabel": _LABELS[field],
        "colour": css_color(gang.colour) if gang.colour else "",
        "owner": page_owner(gang.owner) if gang.owner_id else None,
        "gangHref": reverse("n26-gang", args=[gang.pk]),
        "gangType": {
            "name": gang.gang_type.name,
            "artwork": svg_tree(str(safe_artwork(gang.gang_type.artwork))),
        },
        "figures": figures_data(
            gang,
            summarise_roster(members),
            trade_points_href=trade_points_href(gang, request.user),
            credits_href=credits_href(gang, request.user),
        ),
        "imageUrl": image,
        "imageAlt": f"A picture of {gang.name}" if image else "",
        "prose": rich_text_nodes(prose),
        "editUrl": edit,
        # Follow the stored field, not the sanitised tree, so script-only
        # writing can still be opened and cleared.
        "showEdit": bool(yours and prose),
        "gap": _GAPS[field] if yours and not prose else "",
        "gapLink": "the edit page",
        "editAction": "Edit",
        "empty": "" if entries or prose or image or yours else "Nothing written yet.",
        "entries": entries,
    }
