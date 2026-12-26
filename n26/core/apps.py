from django.apps import AppConfig


class N26Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "n26.core"
    label = "n26"
    verbose_name = "N26 · Core"

    def ready(self):
        from n26 import (
            analytics,  # noqa: F401
            creation_counts,  # noqa: F401
            flags,  # noqa: F401
            profiles,  # noqa: F401
            write_pause,  # noqa: F401
        )
        from n26.core import checks  # noqa: F401
