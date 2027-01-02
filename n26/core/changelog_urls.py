from django.urls import path

from n26.core.views.changelog import changelog, changelog_entry

urlpatterns = [
    path("", changelog, name="changelog"),
    path("<uuid:pk>/", changelog_entry, name="changelog-entry"),
]
