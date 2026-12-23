from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gyrinx.accounts"
    label = "accounts"

    def ready(self):
        from gyrinx.accounts import audience_signals  # noqa: F401
