"""JSON-safe display props for the Foundations authoring page."""

from html import unescape

from django.middleware.csrf import get_token
from django.template.defaultfilters import capfirst
from django.urls import reverse
from django.utils.html import strip_tags


def foundations_props(request, context):
    """Project the Foundations page context as island props."""
    recipes = reverse("authoring-recipes")
    return {
        "csrfToken": get_token(request),
        "action": reverse("authoring-foundations"),
        "indexUrl": reverse("authoring-index"),
        "recipesUrl": f"{recipes}#stage-and-launch-fighter-progression",
        "subtypeUrl": reverse("authoring-leaf", args=["subtype"]),
        "progression": {
            "attached": context["progression_attached"],
            "eligible": context["progression_eligible"],
            "excluded": context["progression_excluded"],
            "review": context["progression_review"],
            "ready": bool(context["progression_ready"]),
            "token": context["progression_token"],
            "liveUrl": f"{reverse('authoring-foundations')}?progression=live",
            "plan": [
                {
                    "target": str(item.target),
                    "scope": item.recipe.scope_label,
                    "setup": (
                        f"Excluded: {item.excluded}"
                        if item.excluded
                        else "Already configured"
                        if item.attached
                        else "Add progression"
                    ),
                }
                for item in context["progression_plan"]
            ],
        },
        "territoryBoons": context["territory_boon_setup"] or None,
        "entries": [
            {
                "key": entry["key"],
                "name": entry["name"],
                "help": entry["help"],
                "status": entry["status"],
                "present": entry["present"],
                "total": entry["total"],
            }
            for entry in context["entries"]
        ],
        "profileTypes": [
            {
                "name": profile_type.name,
                "url": reverse(
                    "authoring-detail", args=["profile-type", profile_type.pk]
                ),
                "statline": profile_type.statline_type.name,
                "modifiers": ", ".join(
                    str(modifier) for modifier in profile_type.modifiers.all()
                )
                or "No modifiers",
            }
            for profile_type in context["profile_types"]
        ],
        "kinds": [
            {
                "name": capfirst(entry["verbose_name"]),
                "url": reverse("authoring-leaf", args=[entry["kind"]]),
                "summary": unescape(strip_tags(str(entry["summary"]))),
                "count": entry["count"],
            }
            for entry in context["kinds"]
        ],
    }
