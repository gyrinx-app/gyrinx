from typing import TYPE_CHECKING, Self

from gyrinx.history_aware_manager import HistoryAwareManager
from gyrinx.history_mixin import HistoryMixin
from gyrinx.models import Archived, Base, Owned


class AppBase(HistoryMixin, Base, Owned, Archived):
    """An AppBase object is a base class for all application models.

    This base class provides:
    - UUID primary key (from Base)
    - Owner tracking (from Owned)
    - Archive functionality (from Archived)
    - History tracking with user information (from HistoryMixin)
    - History-aware manager for better user tracking
    """

    # A manager in the class body is a descriptor. ty then checks a subclass
    # ``objects`` annotation against instance access and rejects it. The
    # assignment still runs; ty sees the annotation, specialised per model.
    objects: HistoryAwareManager[Self]
    if not TYPE_CHECKING:
        objects = HistoryAwareManager()

    class Meta:
        abstract = True
