from django.urls import include, path

from gyrinx.admin_site import admin_gated_patterns

from . import editor
from .drafts import api

urlpatterns = admin_gated_patterns(
    [
        path("", editor.index, name="flatpage-list"),
        path("new/", editor.edit, name="flatpage-new"),
        path("drafts/<uuid:draft_id>/edit/", editor.edit, name="flatpage-draft-edit"),
        path("<int:pk>/edit/", editor.edit, name="flatpage-edit"),
    ]
) + [
    path("<int:page_id>/draft/", include(api.urlpatterns)),
    path("drafts/<uuid:draft_id>/", include(api.urlpatterns)),
]
