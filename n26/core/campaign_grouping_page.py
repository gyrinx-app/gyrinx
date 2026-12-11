"""Display props for selecting a campaign's default grouping and colours."""

import hashlib
import json

from django.middleware.csrf import get_token
from django.urls import reverse


def grouping_revision(campaign):
    values = [str(campaign.gang_grouping_id or ""), campaign.group_colours]
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def campaign_grouping_page(request, campaign, form, back):
    grouping = form["grouping"]
    return {
        "action": reverse("n26-campaign-grouping", args=[campaign.pk]),
        "cancelUrl": back,
        "csrfToken": get_token(request),
        "revision": grouping_revision(campaign),
        "recoveryKey": f"gang-grouping:{request.user.pk}:{campaign.pk}",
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
