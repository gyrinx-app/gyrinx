from django.urls import include, path

from gyrinx.admin_site import admin_gated_patterns as gated

from . import editor
from .drafts import api

urlpatterns = gated(
    [
        path("", editor.index, name="flatpage-list"),
        path("new/", editor.edit, name="flatpage-new"),
        path("<int:pk>/edit/", editor.edit, name="flatpage-edit"),
    ]
) + [
    path("<int:page_id>/draft/", include(api.urlpatterns)),
]
