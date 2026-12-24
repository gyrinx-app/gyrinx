from django.urls import path

from gyrinx.admin_site import admin_gated_patterns

from . import editor

urlpatterns = admin_gated_patterns(
    [
        path("", editor.index, name="flatpage-list"),
        path("<int:pk>/edit/", editor.edit, name="flatpage-edit"),
        path("<int:pk>/preview/", editor.preview, name="flatpage-preview"),
        path("<int:pk>/save/", editor.save, name="flatpage-save"),
        path("<int:pk>/restore/", editor.restore, name="flatpage-restore"),
        path("<int:pk>/upload/", editor.upload, name="flatpage-upload"),
    ]
)
