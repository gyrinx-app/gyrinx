import os
import sys

from django.apps import AppConfig
from django.conf import settings


class DevServerConfig(AppConfig):
    name = "gyrinx.devserver"
    label = "gyrinx_devserver"

    def ready(self):
        if not getattr(settings, "DEV_SERVER_GUARD", False):
            return
        if os.environ.get("RUN_MAIN") != "true" and "--noreload" not in sys.argv:
            return
        from gyrinx.devserver import guard

        guard.start(
            memory_limit_mb=settings.DEV_SERVER_MEMORY_LIMIT_MB,
            idle_minutes=settings.DEV_SERVER_IDLE_MINUTES,
        )
