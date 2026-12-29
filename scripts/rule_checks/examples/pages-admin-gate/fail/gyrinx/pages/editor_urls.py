from django.urls import include, path

from gyrinx.admin_site import admin_gated_patterns

from . import editor, other
from .drafts import api

urlpatterns = admin_gated_patterns(
    [
        path("", editor.index, name="flatpage-list"),
    ]
) + [
    path("new/", editor.edit, name="flatpage-new"),
    path("<int:page_id>/draft/", include(api.urlpatterns)),
    path("other/", include(other.urlpatterns)),
]
