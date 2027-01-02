"""JSON-safe display props for the built-in weapon profile pages."""

from django.middleware.csrf import get_token
from django.urls import reverse


def built_in_profiles_props(request, context):
    """Project a built-in or set weapon-profile page as island props."""
    holders = context["holders"]
    holder = holders[0] if len(holders) == 1 and holders[0].get("kind") else None
    weapon = context["weapon"]
    picker = context["picker"]
    return {
        "csrfToken": get_token(request),
        "title": f"Add a weapon profile to {context['set_name']}",
        "indexUrl": reverse("authoring-index"),
        "holder": (
            {"label": holder["label"], "url": context["back"]} if holder else None
        ),
        "backUrl": context["back"],
        "reachSaid": context["reach_said"],
        "landingSaid": context["landing_said"],
        "weaponPk": str(weapon.pk) if weapon is not None else "",
        "weaponLabel": str(weapon) if weapon is not None else "",
        "picker": (
            [{"pk": str(gun.pk), "label": gun.authoring_label} for gun in picker]
            if picker is not None
            else None
        ),
        "rows": [
            {
                "pk": str(row["pk"]),
                "label": row["label"],
                "notes": row["notes"],
            }
            for row in context["rows"]
        ],
    }
