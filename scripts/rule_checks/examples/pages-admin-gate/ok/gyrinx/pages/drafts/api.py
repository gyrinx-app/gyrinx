from django.urls import path

from gyrinx.admin_site import admin_gated_patterns as gated

from . import views

urlpatterns = gated(
    [
        path(f"{action}/", views.save, name=f"flatpage-draft-{action}")
        for action in ("save", "publish")
    ]
)
