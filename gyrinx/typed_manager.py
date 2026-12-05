"""Static contract for ``Model.objects``.

Django attaches ``objects`` in the model metaclass, and ``Manager`` is not
generic, so a type checker cannot see ``.get()`` or ``.first()`` as the
model. ``ModelObjects`` names that contract: ``get`` returns the model,
``first`` and ``last`` may return ``None``, and ``values`` / ``values_list``
return rows rather than model instances.

Never assign one of these classes as a model's manager. An explicit manager
is stored on the model and can be written into migrations. The module lives
in the platform package so a model file can name the contract without
importing an edition's model package. Annotate ``objects`` on each concrete
model, as a bare annotation: ``objects: ModelObjects[Self]``. Django ignores
annotations, so the real manager stays in place.

``HistoryAwareObjects`` is that contract for ``HistoryAwareManager``, including
``create_with_user``. ``ContentObjects`` adds ``all_content`` and
``with_packs``. A subclass that adds queryset methods gets its own subclass
of those contracts. Do not put the annotation on ``AppBase`` or ``Content``:
a subclass that assigns its own manager would keep the base annotation and
lose those methods. Checked modules would also see field values as
``CharField`` or ``ForeignKey``, and reverse relations such as
``Crew.members`` would disappear, until Django field descriptors are visible
to the type checker.
"""

from collections.abc import Iterator
from typing import Self, overload

from django.db import models


class ValueRows:
    """Rows from ``values`` or ``values_list``, not model instances."""

    def __iter__(self) -> Iterator[object]:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

    def __bool__(self) -> bool:
        raise NotImplementedError

    @overload
    def __getitem__(self, index: int) -> object: ...

    @overload
    def __getitem__(self, index: slice) -> Self: ...

    def __getitem__(self, index: int | slice) -> object | Self:
        raise NotImplementedError

    def all(self) -> Self:
        raise NotImplementedError

    def filter(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def exclude(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def order_by(self, *args: object) -> Self:
        raise NotImplementedError

    def distinct(self, *args: object) -> Self:
        raise NotImplementedError

    def annotate(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def values(self, *fields: str, **expressions: object) -> Self:
        raise NotImplementedError

    def values_list(self, *fields: str, flat: bool = False) -> Self:
        raise NotImplementedError

    def union(self, *other: object, all: bool = False) -> Self:
        raise NotImplementedError

    def none(self) -> Self:
        raise NotImplementedError

    def get(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError

    def first(self) -> object:
        raise NotImplementedError

    def last(self) -> object:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError

    def exists(self) -> bool:
        raise NotImplementedError

    def iterator(self, chunk_size: int | None = None) -> Iterator[object]:
        raise NotImplementedError


class ModelObjects[ModelT: models.Model]:
    """``Model.objects`` as seen by type checkers."""

    model: type[ModelT]

    def __iter__(self) -> Iterator[ModelT]:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

    def __bool__(self) -> bool:
        raise NotImplementedError

    def __contains__(self, item: object) -> bool:
        raise NotImplementedError

    @overload
    def __getitem__(self, index: int) -> ModelT: ...

    @overload
    def __getitem__(self, index: slice) -> Self: ...

    def __getitem__(self, index: int | slice) -> ModelT | Self:
        raise NotImplementedError

    def all(self) -> Self:
        raise NotImplementedError

    def none(self) -> Self:
        raise NotImplementedError

    def filter(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def exclude(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def annotate(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def alias(self, *args: object, **kwargs: object) -> Self:
        raise NotImplementedError

    def order_by(self, *args: object) -> Self:
        raise NotImplementedError

    def reverse(self) -> Self:
        raise NotImplementedError

    def distinct(self, *args: object) -> Self:
        raise NotImplementedError

    def using(self, alias: object) -> Self:
        raise NotImplementedError

    def select_related(self, *fields: object) -> Self:
        raise NotImplementedError

    def prefetch_related(self, *lookups: object) -> Self:
        raise NotImplementedError

    def select_for_update(
        self,
        nowait: bool = False,
        skip_locked: bool = False,
        of: object = (),
        no_key: bool = False,
    ) -> Self:
        raise NotImplementedError

    def only(self, *fields: str) -> Self:
        raise NotImplementedError

    def defer(self, *fields: str) -> Self:
        raise NotImplementedError

    def union(self, *other: object, all: bool = False) -> Self:
        raise NotImplementedError

    def intersection(self, *other: object) -> Self:
        raise NotImplementedError

    def difference(self, *other: object) -> Self:
        raise NotImplementedError

    def values(self, *fields: str, **expressions: object) -> ValueRows:
        raise NotImplementedError

    def values_list(self, *fields: str, flat: bool = False) -> ValueRows:
        raise NotImplementedError

    def get(self, *args: object, **kwargs: object) -> ModelT:
        raise NotImplementedError

    def create(self, **kwargs: object) -> ModelT:
        raise NotImplementedError

    def get_or_create(
        self, defaults: object = None, **kwargs: object
    ) -> tuple[ModelT, bool]:
        raise NotImplementedError

    def update_or_create(
        self, defaults: object = None, **kwargs: object
    ) -> tuple[ModelT, bool]:
        raise NotImplementedError

    def first(self) -> ModelT | None:
        raise NotImplementedError

    def last(self) -> ModelT | None:
        raise NotImplementedError

    def earliest(self, *fields: str) -> ModelT:
        raise NotImplementedError

    def latest(self, *fields: str) -> ModelT:
        raise NotImplementedError

    def bulk_create(
        self, objs: object, *args: object, **kwargs: object
    ) -> list[ModelT]:
        raise NotImplementedError

    def bulk_update(self, objs: object, fields: object, *args: object) -> int:
        raise NotImplementedError

    def in_bulk(
        self, id_list: object = None, *args: object, **kwargs: object
    ) -> dict[object, ModelT]:
        raise NotImplementedError

    def update(self, **kwargs: object) -> int:
        raise NotImplementedError

    def delete(self) -> tuple[int, dict[str, int]]:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError

    def exists(self) -> bool:
        raise NotImplementedError

    def aggregate(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise NotImplementedError

    def iterator(self, chunk_size: int | None = None) -> Iterator[ModelT]:
        raise NotImplementedError


class HistoryAwareObjects[ModelT: models.Model](ModelObjects[ModelT]):
    """``objects`` when the real manager is ``HistoryAwareManager``.

    Not assigned on a model. ``create_with_user`` returns the model.
    ``filter`` stays on this queryset. ``update_with_user`` counts rows.
    """

    def create_with_user(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError

    def bulk_create_with_history(
        self, objs: object, user: object = None, **kwargs: object
    ) -> list[ModelT]:
        raise NotImplementedError

    def update_with_user(self, user: object = None, **kwargs: object) -> int:
        raise NotImplementedError

    def delete_with_user(self, user: object = None) -> tuple[int, dict[str, int]]:
        raise NotImplementedError


class ContentObjects[ModelT: models.Model](ModelObjects[ModelT]):
    """``objects`` when the real manager is ``ContentManager``.

    ``all_content`` and ``with_packs`` return this queryset, including pack
    rows that the default ``get_queryset`` leaves out.
    """

    def all_content(self) -> Self:
        raise NotImplementedError

    def with_packs(self, packs: object, include_archived_items: bool = False) -> Self:
        raise NotImplementedError

    def exclude_pack_content(self) -> Self:
        raise NotImplementedError


class NotificationObjects[ModelT: models.Model](HistoryAwareObjects[ModelT]):
    """``Notification.objects``. Inbox filters return this queryset."""

    def for_recipient(self, user: object) -> Self:
        raise NotImplementedError

    def active(self) -> Self:
        raise NotImplementedError

    def archived_bucket(self) -> Self:
        raise NotImplementedError

    def unread(self) -> Self:
        raise NotImplementedError

    def unread_count_for(self, user: object) -> int:
        raise NotImplementedError

    def banners_for(self, user: object, obj: object) -> Self:
        raise NotImplementedError


class ListActionObjects[ModelT: models.Model](HistoryAwareObjects[ModelT]):
    """``ListAction.objects``. ``latest_for_list`` is the newest row, or none."""

    def latest_for_list(self, list_id: object) -> ModelT | None:
        raise NotImplementedError


class ContentFighterObjects[ModelT: models.Model](ContentObjects[ModelT]):
    """``ContentFighter.objects``, including house availability."""

    def without_stash(self) -> Self:
        raise NotImplementedError

    def available_for_house(
        self,
        house: object,
        include: object = (),
        exclude: object = (),
    ) -> Self:
        raise NotImplementedError


class ContentEquipmentUpgradeObjects[ModelT: models.Model](ContentObjects[ModelT]):
    """``ContentEquipmentUpgrade.objects``."""

    def with_cost_for_fighter(self, content_fighter: object) -> Self:
        raise NotImplementedError


class ContentWeaponProfileObjects[ModelT: models.Model](ContentObjects[ModelT]):
    """``ContentWeaponProfile.objects``."""

    def with_cost_for_fighter(self, content_fighter: object) -> Self:
        raise NotImplementedError


class ContentWeaponAccessoryObjects[ModelT: models.Model](ContentObjects[ModelT]):
    """``ContentWeaponAccessory.objects``."""

    def with_cost_for_fighter(self, content_fighter: object) -> Self:
        raise NotImplementedError


class AssignmentObjects[ModelT: models.Model](ModelObjects[ModelT]):
    """``ListFighterEquipmentAssignment.objects``."""

    def with_related_data(self) -> Self:
        raise NotImplementedError

    def create_with_facts(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError
