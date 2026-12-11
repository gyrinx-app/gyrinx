from collections.abc import Iterator
from typing import Protocol

from django.contrib.flatpages.models import FlatPage
from django.db.models import Q


class FlatPageQuery(Protocol):
    def filter(self, *args: object, **kwargs: object) -> FlatPageQuery:
        pass

    def exclude(self, *args: object, **kwargs: object) -> FlatPageQuery:
        pass

    def distinct(self, *args: object) -> FlatPageQuery:
        pass

    def only(self, *fields: str) -> FlatPageQuery:
        pass

    def order_by(self, *fields: str) -> FlatPageQuery:
        pass

    def first(self) -> FlatPage | None:
        pass

    def __iter__(self) -> Iterator[FlatPage]:
        pass

    def __contains__(self, item: object) -> bool:
        pass


class FlatPageReader(Protocol):
    """Someone the flat-page policy can accept or refuse.

    ``groups`` is the field descriptor on ``User`` and a manager on
    ``AnonymousUser``. The loaded value is what ``all()`` reads.
    """

    @property
    def is_authenticated(self) -> bool:
        pass

    @property
    def groups(self) -> object:
        pass


def _flatpages() -> FlatPageQuery:
    # Django's metaclass attaches the manager. The class body does not.
    name = "objects"
    found = getattr(FlatPage, name)
    return found


def _reader_groups(user: FlatPageReader) -> object:
    name = "groups"
    found = getattr(user, name)
    return found.all()


def accessible_flatpages(
    *,
    site_id: int,
    user: FlatPageReader | None,
    include_registration_required: bool = True,
) -> FlatPageQuery:
    pages = _flatpages().filter(sites__id=site_id)
    if user is not None and user.is_authenticated:
        pages = pages.filter(
            Q(flatpagevisibility__isnull=True)
            | Q(flatpagevisibility__groups__in=_reader_groups(user))
        )
    else:
        pages = pages.filter(flatpagevisibility__isnull=True)

    if not include_registration_required:
        pages = pages.filter(registration_required=False)

    return pages.distinct()
