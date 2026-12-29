from django.urls import path

from . import views

urlpatterns = [
    path(f"{action}/", views.save, name=f"flatpage-draft-{action}")
    for action in ("save",)
]
