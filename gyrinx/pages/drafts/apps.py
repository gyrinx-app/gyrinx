from django.apps import AppConfig


class PageDraftsConfig(AppConfig):
    """Keep unpublished work outside the pages app in content exports."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "gyrinx.pages.drafts"
    label = "page_drafts"
