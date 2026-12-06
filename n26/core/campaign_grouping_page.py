"""Display props for selecting a campaign's default grouping and colours."""

from django.middleware.csrf import get_token
from django.urls import reverse


def campaign_grouping_page(request, campaign, form, back):
    grouping = form["grouping"]
    return {
        "action": reverse("n26-campaign-grouping", args=[campaign.pk]),
        "cancelUrl": back,
        "csrfToken": get_token(request),
        "errors": list(form.non_field_errors()),
        "grouping": {
            "label": grouping.label,
            "value": grouping.value() or "",
            "errors": list(grouping.errors),
            "options": [
                {"value": value, "label": label}
                for value, label in grouping.field.choices
            ],
        },
        "groups": [
            {
                "id": group["slot"],
                "label": group["label"],
                "rows": [
                    {
                        "name": field.name,
                        "label": field.label,
                        "value": field.value() or "",
                        "errors": list(field.errors),
                    }
                    for field in (row["field"] for row in group["rows"])
                ],
            }
            for group in form.groups
        ],
        "addLabelHref": reverse("n26-campaign-add-label", args=[campaign.pk]),
    }
