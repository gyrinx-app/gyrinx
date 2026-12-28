"""A deferred gyrinx.site.models import is a different edge."""


def live_entries():
    from gyrinx.site.models import ChangelogEntry

    return ChangelogEntry
