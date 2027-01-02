"""JSON-safe display props for the authoring detail overview.

The detail view still owns staff access, staging writes and the editable
sections. This module turns the page heading, sibling switcher, staging
controls and the read-only action strip into island props.
"""

from django.middleware.csrf import get_token
from django.template.defaultfilters import capfirst
from django.urls import reverse

from n26.library.staged import stageable
from n26.library.templatetags.authoring_nav import siblings_switcher


def detail_overview_props(request, *, kind, thing, model, gang_action):
    """Heading, breadcrumbs, sibling switcher and the overview strip."""
    from n26.core.navigation import switcher_props
    from n26.library.views import NESTED_KINDS, _parent_of

    parent = _parent_of(kind, thing)
    nested = kind in NESTED_KINDS
    listing_kind = parent["kind"] if nested else kind
    listing_label = (
        parent["verbose_name_plural"] if nested else model._meta.verbose_name_plural
    )
    breadcrumbs = [
        {"label": "Content management", "href": reverse("authoring-index")},
        {
            "label": capfirst(listing_label),
            "href": reverse("authoring-leaf", args=[listing_kind]),
        },
    ]
    if parent:
        breadcrumbs.append(
            {
                "label": str(parent["thing"]),
                "href": reverse(
                    "authoring-detail",
                    args=[parent["kind"], parent["thing"].pk],
                ),
            }
        )
    breadcrumbs.append({"label": str(thing)})

    overview = None
    if gang_action:
        overview = {
            "kind": "gang-action",
            "editUrl": (
                "?edit=builder"
                if not thing.archived and not thing.pack.archived
                else ""
            ),
            "timing": capfirst(thing.get_timing_display()),
            "recipesUrl": f"{reverse('authoring-recipes')}#create-a-gang-action",
            "recipesLabel": "See how to grant a gang action",
        }
    elif kind == "action":
        overview = {
            "kind": "action",
            "grantUrl": reverse("authoring-action-grant", args=[thing.pk]),
            "grantLabel": "Grant to fighter entries →",
        }

    staging = None
    if stageable(model):
        staged = bool(thing.staged)
        staging = {
            "csrfToken": get_token(request),
            "staged": staged,
            "badge": "Staged" if staged else "Live",
            "badgeColor": "amber" if staged else "green",
            "act": "put_live" if staged else "stage",
            "submitLabel": "Put live" if staged else "Stage",
            "submitVariant": "success" if staged else "ghost",
        }

    return {
        "title": str(thing),
        "breadcrumbs": breadcrumbs,
        "switcher": switcher_props(siblings_switcher(kind, thing), hotkey="r"),
        "staging": staging,
        "overview": overview,
    }
