from django.urls import include, path

from n26.core import views
from n26.library import action_builder_views
from n26.library import views as authoring_views

urlpatterns = [
    path("authoring/", authoring_views.index, name="authoring-index"),
    path("authoring/pages/", include("gyrinx.pages.editor_urls")),
    path(
        "authoring/action/<str:pk>/grant/",
        action_builder_views.grant_action,
        name="authoring-action-grant",
    ),
    path("authoring/recipes/", authoring_views.recipes, name="authoring-recipes"),
    path("preview/", views.preview_view, name="preview"),
    path("design/", include("n26.designsystem.urls")),
    path("gangs/", views.gangs, name="n26-gangs"),
]
