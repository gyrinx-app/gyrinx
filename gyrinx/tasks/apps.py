import logging

from django.apps import AppConfig

logger = logging.getLogger(__name__)


class TasksConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gyrinx.tasks"
    verbose_name = "Background Tasks"

    def ready(self):
        from gyrinx.tasks import signals  # noqa: F401  # isort: skip

        from gyrinx.tasks import checks  # noqa: F401  # isort: skip
