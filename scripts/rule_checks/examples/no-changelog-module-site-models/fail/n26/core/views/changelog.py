"""Module-level gyrinx imports this rule owns."""

from typing import TYPE_CHECKING

import gyrinx
import gyrinx.site
import gyrinx.site.models
import gyrinx.site.models as changelog_models
from gyrinx import site
from gyrinx.site import models
from gyrinx.site.models import ChangelogEntry, ChangelogEntryTag
from gyrinx.site.models import ChangelogEntry as Entry

USED = (
    gyrinx,
    gyrinx.site,
    changelog_models,
    site,
    models,
    ChangelogEntry,
    ChangelogEntryTag,
    Entry,
)


class Loader:
    from gyrinx.site.models import ChangelogEntry as class_entry

    marker = class_entry


if TYPE_CHECKING:
    from gyrinx.site.models import ChangelogEntry as typed_entry

    TYPED = typed_entry
