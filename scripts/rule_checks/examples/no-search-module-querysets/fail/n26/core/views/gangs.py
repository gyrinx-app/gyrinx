"""Module-level gyrinx.querysets imports this rule owns."""

from typing import TYPE_CHECKING

import gyrinx.querysets
import gyrinx.querysets as search_helpers
from gyrinx import querysets
from gyrinx import querysets as search_mod
from gyrinx.querysets import search_queryset, toggle_membership
from gyrinx.querysets import search_queryset as search

USED = (
    gyrinx.querysets,
    search_helpers,
    querysets,
    search_mod,
    search_queryset,
    search,
    toggle_membership,
)


class Loader:
    from gyrinx.querysets import search_queryset as class_search

    marker = class_search


if TYPE_CHECKING:
    from gyrinx.querysets import search_queryset as typed_search

    TYPED = typed_search
