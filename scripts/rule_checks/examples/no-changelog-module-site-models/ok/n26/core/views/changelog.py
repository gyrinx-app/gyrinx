"""gyrinx imports this rule does not own."""

from django.shortcuts import render

# from gyrinx.site.models import ChangelogEntry
NOTE = "from gyrinx.site.models import ChangelogEntryTag"


def live_entries():
    from gyrinx.site.models import ChangelogEntry

    return ChangelogEntry.live()


async def tag_names():
    import gyrinx.site.models as changelog_models

    return changelog_models.ChangelogEntryTag


class Page:
    def entries(self):
        from gyrinx.site import models

        return models.ChangelogEntry, render
