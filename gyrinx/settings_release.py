"""Production database setup runs on one physical session for the entire job."""

from .settings_prod import *  # noqa: F403
from .settings_prod import DATABASES as _DATABASES

DATABASES = {"default": {**_DATABASES["default"], "OPTIONS": {"connect_timeout": 3}}}
