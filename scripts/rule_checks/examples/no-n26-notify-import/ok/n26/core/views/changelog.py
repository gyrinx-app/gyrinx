"""Changelog helpers may import ChangelogEntry from gyrinx.site.models."""

# from gyrinx.site.models import notify
NOTE = "from gyrinx.site.models import notify"


def _live_entries():
    from gyrinx.site.models import ChangelogEntry

    return ChangelogEntry.live()
