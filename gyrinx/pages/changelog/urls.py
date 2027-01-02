from django.urls import include, path

from gyrinx.admin_site import admin_gated_patterns

from . import api, views

commands = admin_gated_patterns(
    [
        path(f"{action}/", view, name=f"changelog-draft-{action}")
        for action, view in api.actions.items()
    ]
)
urlpatterns = admin_gated_patterns(
    [
        path("", views.index, name="changelog-list"),
        path("new/", views.new, name="changelog-new"),
        path("drafts/<uuid:draft_id>/edit/", views.edit, name="changelog-draft-edit"),
        path("<uuid:pk>/edit/", views.edit, name="changelog-edit"),
    ]
) + [
    path("<uuid:entry_id>/draft/", include(commands)),
    path("drafts/<uuid:draft_id>/", include(commands)),
]
