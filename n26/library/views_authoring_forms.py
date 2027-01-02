"""Page props for the authoring create and simple form React island.

Keep these builders out of ``views.py`` so later authoring slices can reuse
the same projection without widening that module.
"""

from django.middleware.csrf import get_token
from django.urls import reverse

from n26.library.form_props import section_props


def _page(
    request,
    *,
    action,
    submit_label,
    cancel_url,
    sections,
    alert=None,
    notes=None,
):
    multipart = any(section["form"]["multipart"] for section in sections)
    return {
        "action": action,
        "csrfToken": get_token(request),
        "multipart": multipart,
        "submitLabel": submit_label,
        "cancelUrl": cancel_url,
        "sections": sections,
        "alert": alert,
        "notes": notes or [],
    }


def create_page_props(
    request, *, kind, verbose_name, form, staged_form=None, suggestion_form=None
):
    """Project the leaf create page forms."""
    sections = [section_props(form, boxed=True)]
    if staged_form is not None:
        sections.append(section_props(staged_form, title="Who can see it", boxed=True))
    if suggestion_form is not None:
        sections.append(
            section_props(
                suggestion_form,
                title="Comes with",
                description="All optional — blank to skip.",
                boxed=True,
            )
        )
    return _page(
        request,
        action=reverse("authoring-create", args=[kind]),
        submit_label=f"Create {verbose_name}",
        cancel_url=reverse("authoring-leaf", args=[kind]),
        sections=sections,
    )


def entry_edit_page_props(request, *, entry, form, item_restriction=None, cancel_url):
    """Project the collection-entry edit form."""
    alert = None
    if item_restriction:
        alert = {
            "title": "The item itself is restricted",
            "text": (
                f"{item_restriction['label']} is usable by "
                f"{item_restriction['words']} only, on every list that names it. "
                "That is set on the item's own page and not here."
            ),
            "href": item_restriction["url"],
            "linkLabel": "Change it on the item's page",
        }
    return _page(
        request,
        action=reverse("authoring-entry-edit", args=[entry.pk]),
        submit_label="Save changes",
        cancel_url=cancel_url,
        sections=[section_props(form, boxed=True)],
        alert=alert,
    )


def trading_post_visit_page_props(request, *, form):
    """Project the built-in Trading Post visit settings form."""
    return _page(
        request,
        action=reverse("authoring-trading-post-visit"),
        submit_label="Save changes",
        cancel_url=reverse("authoring-leaf", args=["action"]),
        sections=[section_props(form, boxed=True)],
        notes=[
            {
                "text": (
                    "Owners of excluded gangs can find Visit Trading Post "
                    "under More actions → Other actions."
                )
            },
            {
                "href": reverse("authoring-doc", args=["recipes"])
                + "#configure-trading-post-visits",
                "linkLabel": "Read the recipe",
            },
        ],
    )


def picklist_clone_page_props(request, *, picklist, form):
    """Project the picklist clone name form."""
    return _page(
        request,
        action=reverse("authoring-picklist-clone", args=[picklist.pk]),
        submit_label="Clone",
        cancel_url=reverse("authoring-detail", args=["picklist", picklist.pk]),
        sections=[section_props(form, boxed=True)],
    )
