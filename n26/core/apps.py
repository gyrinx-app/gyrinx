from django.apps import AppConfig


class N26Config(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    #: Pinned for the same reason as library's — see LibraryConfig.
    name = "n26.core"
    label = "n26"
    #: The edition prefix keeps the admin index legible: two editions'
    #: apps interleave there, and "Core" next to "Content" says nothing
    #: about which game a row belongs to. Display only — the label above
    #: is the contract.
    verbose_name = "N26 · Core"

    def ready(self):
        from n26 import (
            analytics,  # noqa: F401  — claims this edition's event nouns
            creation_counts,  # noqa: F401
            flags,  # noqa: F401  — claims this edition's gated features
            profiles,  # noqa: F401 — registers public account records
            write_pause,  # noqa: F401  — registers this edition's write scope
        )
        from n26.core import checks  # noqa: F401  — registers startup checks
