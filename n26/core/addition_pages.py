"""Props for the campaign counter and label addition forms.

Each island posts the fields ``AddCounterForm`` and ``AddLabelForm`` already
validate. The owner badge is read after the page has prefetched it.
"""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.core.confirm_page import page_owner


def _field(form, name):
    bound = form[name]
    value = bound.value()
    spec = form.fields[name]
    field = {
        "label": bound.label,
        "description": bound.help_text or "",
        "errors": list(bound.errors),
        "value": "" if value is None else str(value),
    }
    if getattr(spec, "max_length", None):
        field["maxLength"] = spec.max_length
    if getattr(spec, "min_value", None) is not None:
        field["min"] = spec.min_value
    return field


def _crumb(label, href=""):
    crumb = {"label": label, "person": None}
    if href:
        crumb["href"] = href
    return crumb


def _trail(campaign, back, current):
    return [
        {"label": "", "person": page_owner(campaign.owner)},
        _crumb("Campaigns", reverse("n26-campaigns")),
        _crumb(campaign.name, reverse("n26-campaign", args=[campaign.pk])),
        _crumb("Counters and labels", back),
        _crumb(current),
    ]


def _page(
    request, campaign, form, *, title, lead, action, submit_label, section_title, back
):
    return {
        "title": title,
        "lead": lead,
        "action": action,
        "csrfToken": get_token(request),
        "submitLabel": submit_label,
        "cancelUrl": back,
        "sectionTitle": section_title,
        "errors": list(form.non_field_errors()),
        "breadcrumbs": _trail(campaign, back, title),
        "name": _field(form, "name"),
    }


def add_counter_page(request, campaign, form, back):
    """Name and starting value for a counter every gang tracks."""
    page = _page(
        request,
        campaign,
        form,
        title="Add a counter",
        lead="A value every gang in the campaign tracks, such as Reputation.",
        action=reverse("n26-campaign-add-counter", args=[campaign.pk]),
        submit_label="Add counter",
        section_title="The counter",
        back=back,
    )
    from uuid import uuid4

    page["requestKey"] = str(uuid4())
    page["recoveryKey"] = f"counter-create:{request.user.pk}:{campaign.pk}"
    page["kind"] = "counter"
    page["opening"] = _field(form, "opening")
    return page


def add_label_page(request, campaign, form, back):
    """Name and options for a label every gang picks from."""
    page = _page(
        request,
        campaign,
        form,
        title="Add a label",
        lead=(
            "An optional set of categories gangs can be placed into, such as factions."
        ),
        action=reverse("n26-campaign-add-label", args=[campaign.pk]),
        submit_label="Add label",
        section_title="The label",
        back=back,
    )
    page["kind"] = "label"
    page["options"] = _field(form, "options")
    return page
