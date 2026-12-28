from django.urls import path

from gyrinx.admin_site import admin_gated_patterns

from . import editor
from .drafts import api

urlpatterns = admin_gated_patterns(
    [
        path("", editor.index, name="flatpage-list"),
        *api.patterns,
        path("new/", editor.edit, name="flatpage-new"),
        path("new/preview/", editor.preview, name="flatpage-new-preview"),
        path("new/publish/", editor.save, name="flatpage-new-save"),
        path("new/upload/", editor.upload, name="flatpage-new-upload"),
        path("<int:pk>/edit/", editor.edit, name="flatpage-edit"),
        path("<int:pk>/preview/", editor.preview, name="flatpage-preview"),
        path("<int:pk>/save/", editor.save, name="flatpage-save"),
        path("<int:pk>/restore/", editor.restore, name="flatpage-restore"),
        path("<int:pk>/upload/", editor.upload, name="flatpage-upload"),
    ]
)
