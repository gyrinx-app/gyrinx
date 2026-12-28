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
``npm run lint:ast`` (``no-modelobjects-manager-assignment``) rejects
assigning one of these classes, including a subscript, a call, a
subscript call, and a parenthesized value. A bare annotation stays
allowed. An alias of the contract class is outside the check.

``HistoryAwareObjects`` is that contract for ``HistoryAwareManager``.
``create_with_user`` is on the manager. ``filter`` returns the queryset
contract, which has ``delete_with_user`` and not ``create_with_user``.
``ContentObjects.all_content`` is manager-only; ``with_packs`` is on both.
Polymorphic models use ``PolymorphicContentObjects``, which adds
``instance_of``. ``QueuedTaskObjects.claim_one`` leases one local queue
row. Do not put the annotation on ``AppBase`` or ``Content``:
a subclass that assigns its own manager would keep the base annotation and
lose those methods. Checked modules would also see field values as
``CharField`` or ``ForeignKey``, and reverse relations such as
``Crew.members`` would disappear, until Django field descriptors are visible
to the type checker.
"""

from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from typing import Literal, Protocol, Self, overload

from django.db import models


class _ColumnValue(Protocol):
    """One ``values_list(..., flat=True)`` cell.

    The cell is the field's Python value. ``sorted`` and ``max`` need it to
    order against its own type. A nullable column can still be ``None`` at
    runtime; this contract does not include ``None``.
    """

    def __lt__(self, other: object, /) -> bool: ...

    def __gt__(self, other: object, /) -> bool: ...


class ValueRows[RowT = object]:
    """Rows from ``values`` or ``values_list``, not model instances.

    ``values`` yields a mapping of column name to cell. ``values_list``
    yields a tuple, or one cell when ``flat=True``.
    """

    def __iter__(self) -> Iterator[RowT]:
        raise NotImplementedError

    def __len__(self) -> int:
        raise NotImplementedError

    def __bool__(self) -> bool:
        raise NotImplementedError

    @overload
    def __getitem__(self, index: int) -> RowT: ...

    @overload
    def __getitem__(self, index: slice) -> Self: ...

    def __getitem__(self, index: int | slice) -> RowT | Self:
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

    def values(
        self, *fields: str, **expressions: object
    ) -> ValueRows[Mapping[str, object]]:
        raise NotImplementedError

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object]]: ...

    @overload
    def values_list(
        self, field_1: str, field_2: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, object]]: ...

    @overload
    def values_list(
        self,
        field_1: str,
        field_2: str,
        field_3: str,
        /,
        *,
        flat: Literal[False] = False,
    ) -> ValueRows[tuple[_ColumnValue, object, object]]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, ...]]: ...

    def values_list(self, *fields: str, flat: bool = False) -> ValueRows[object]:
        raise NotImplementedError

    def union(self, *other: object, all: bool = False) -> Self:
        raise NotImplementedError

    def none(self) -> Self:
        raise NotImplementedError

    def get(self, *args: object, **kwargs: object) -> RowT:
        raise NotImplementedError

    def first(self) -> RowT | None:
        raise NotImplementedError

    def last(self) -> RowT | None:
        raise NotImplementedError

    def count(self) -> int:
        raise NotImplementedError

    def exists(self) -> bool:
        raise NotImplementedError

    def iterator(self, chunk_size: int | None = None) -> Iterator[RowT]:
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

    def values(
        self, *fields: str, **expressions: object
    ) -> ValueRows[Mapping[str, object]]:
        raise NotImplementedError

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object]]: ...

    @overload
    def values_list(
        self, field_1: str, field_2: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, object]]: ...

    @overload
    def values_list(
        self,
        field_1: str,
        field_2: str,
        field_3: str,
        /,
        *,
        flat: Literal[False] = False,
    ) -> ValueRows[tuple[_ColumnValue, object, object]]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, ...]]: ...

    def values_list(self, *fields: str, flat: bool = False) -> ValueRows[object]:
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


class _ManagerView[ModelT: models.Model, QueryT]:
    """Manager-side ``objects``. Chain methods return ``QueryT``, not this class.

    Queryset-only helpers stay on ``QueryT``. Manager-only helpers stay here,
    so ``filter()`` cannot call them. A manager is not a sequence and has no
    ``delete``; use ``all()`` first.
    """

    model: type[ModelT]

    def all(self) -> QueryT:
        raise NotImplementedError

    def none(self) -> QueryT:
        raise NotImplementedError

    def filter(self, *args: object, **kwargs: object) -> QueryT:
        raise NotImplementedError

    def exclude(self, *args: object, **kwargs: object) -> QueryT:
        raise NotImplementedError

    def annotate(self, *args: object, **kwargs: object) -> QueryT:
        raise NotImplementedError

    def alias(self, *args: object, **kwargs: object) -> QueryT:
        raise NotImplementedError

    def order_by(self, *args: object) -> QueryT:
        raise NotImplementedError

    def reverse(self) -> QueryT:
        raise NotImplementedError

    def distinct(self, *args: object) -> QueryT:
        raise NotImplementedError

    def using(self, alias: object) -> QueryT:
        raise NotImplementedError

    def select_related(self, *fields: object) -> QueryT:
        raise NotImplementedError

    def prefetch_related(self, *lookups: object) -> QueryT:
        raise NotImplementedError

    def select_for_update(
        self,
        nowait: bool = False,
        skip_locked: bool = False,
        of: object = (),
        no_key: bool = False,
    ) -> QueryT:
        raise NotImplementedError

    def only(self, *fields: str) -> QueryT:
        raise NotImplementedError

    def defer(self, *fields: str) -> QueryT:
        raise NotImplementedError

    def union(self, *other: object, all: bool = False) -> QueryT:
        raise NotImplementedError

    def intersection(self, *other: object) -> QueryT:
        raise NotImplementedError

    def difference(self, *other: object) -> QueryT:
        raise NotImplementedError

    def values(
        self, *fields: str, **expressions: object
    ) -> ValueRows[Mapping[str, object]]:
        raise NotImplementedError

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, field: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object]]: ...

    @overload
    def values_list(
        self, field_1: str, field_2: str, /, *, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, object]]: ...

    @overload
    def values_list(
        self,
        field_1: str,
        field_2: str,
        field_3: str,
        /,
        *,
        flat: Literal[False] = False,
    ) -> ValueRows[tuple[_ColumnValue, object, object]]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[True]
    ) -> ValueRows[_ColumnValue]: ...

    @overload
    def values_list(
        self, *fields: str, flat: Literal[False] = False
    ) -> ValueRows[tuple[object, ...]]: ...

    def values_list(self, *fields: str, flat: bool = False) -> ValueRows[object]:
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

    def count(self) -> int:
        raise NotImplementedError

    def exists(self) -> bool:
        raise NotImplementedError

    def aggregate(self, *args: object, **kwargs: object) -> dict[str, object]:
        raise NotImplementedError

    def iterator(self, chunk_size: int | None = None) -> Iterator[ModelT]:
        raise NotImplementedError


class HistoryQuery[ModelT: models.Model](ModelObjects[ModelT]):
    """Queryset for a history-aware model. No ``create_with_user``."""

    def update_with_user(self, user: object = None, **kwargs: object) -> int:
        raise NotImplementedError

    def delete_with_user(self, user: object = None) -> tuple[int, dict[str, int]]:
        raise NotImplementedError


class HistoryAwareObjects[ModelT: models.Model](
    _ManagerView[ModelT, HistoryQuery[ModelT]]
):
    """``objects`` when the real manager is ``HistoryAwareManager``."""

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


class ContentQuery[ModelT: models.Model](ModelObjects[ModelT]):
    """Queryset for a content model. No ``all_content``."""

    def with_packs(self, packs: object, include_archived_items: bool = False) -> Self:
        raise NotImplementedError

    def exclude_pack_content(self) -> Self:
        raise NotImplementedError


class ContentObjects[ModelT: models.Model](_ManagerView[ModelT, ContentQuery[ModelT]]):
    """``objects`` when the real manager is ``ContentManager``."""

    def all_content(self) -> ContentQuery[ModelT]:
        raise NotImplementedError

    def with_packs(
        self, packs: object, include_archived_items: bool = False
    ) -> ContentQuery[ModelT]:
        raise NotImplementedError

    def exclude_pack_content(self) -> ContentQuery[ModelT]:
        raise NotImplementedError


class PolymorphicContentQuery[ModelT: models.Model](ModelObjects[ModelT]):
    """Polymorphic queryset. ``PolymorphicManager`` has no content filters."""

    def instance_of(self, *models: object) -> Self:
        raise NotImplementedError


class PolymorphicContentObjects[ModelT: models.Model](
    _ManagerView[ModelT, PolymorphicContentQuery[ModelT]]
):
    """``objects`` for ``ContentMod`` and expansion rules."""

    def instance_of(self, *models: object) -> PolymorphicContentQuery[ModelT]:
        raise NotImplementedError


class NotificationQuery[ModelT: models.Model](ModelObjects[ModelT]):
    """Inbox queryset. Filters return this queryset."""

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


class NotificationObjects[ModelT: models.Model](
    _ManagerView[ModelT, NotificationQuery[ModelT]]
):
    """``Notification.objects``."""

    def create_with_user(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError

    def bulk_create_with_history(
        self, objs: object, user: object = None, **kwargs: object
    ) -> list[ModelT]:
        raise NotImplementedError

    def update_with_user(self, user: object = None, **kwargs: object) -> int:
        raise NotImplementedError

    def for_recipient(self, user: object) -> NotificationQuery[ModelT]:
        raise NotImplementedError

    def active(self) -> NotificationQuery[ModelT]:
        raise NotImplementedError

    def archived_bucket(self) -> NotificationQuery[ModelT]:
        raise NotImplementedError

    def unread(self) -> NotificationQuery[ModelT]:
        raise NotImplementedError

    def unread_count_for(self, user: object) -> int:
        raise NotImplementedError

    def banners_for(self, user: object, obj: object) -> NotificationQuery[ModelT]:
        raise NotImplementedError


class ListActionQuery[ModelT: models.Model](ModelObjects[ModelT]):
    def latest_for_list(self, list_id: object) -> ModelT | None:
        raise NotImplementedError


class ListActionObjects[ModelT: models.Model](
    _ManagerView[ModelT, ListActionQuery[ModelT]]
):
    """``ListAction.objects``. ``latest_for_list`` is the newest row, or none."""

    def create_with_user(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError

    def bulk_create_with_history(
        self, objs: object, user: object = None, **kwargs: object
    ) -> list[ModelT]:
        raise NotImplementedError

    def update_with_user(self, user: object = None, **kwargs: object) -> int:
        raise NotImplementedError

    def latest_for_list(self, list_id: object) -> ModelT | None:
        raise NotImplementedError


class ContentFighterQuery[ModelT: models.Model](ContentQuery[ModelT]):
    def available_for_house(
        self,
        house: object,
        include: object = (),
        exclude: object = (),
    ) -> Self:
        raise NotImplementedError


class ContentFighterObjects[ModelT: models.Model](
    _ManagerView[ModelT, ContentFighterQuery[ModelT]]
):
    """``ContentFighter.objects``. ``without_stash`` is manager-only."""

    def all_content(self) -> ContentFighterQuery[ModelT]:
        raise NotImplementedError

    def with_packs(
        self, packs: object, include_archived_items: bool = False
    ) -> ContentFighterQuery[ModelT]:
        raise NotImplementedError

    def exclude_pack_content(self) -> ContentFighterQuery[ModelT]:
        raise NotImplementedError

    def without_stash(self) -> ContentFighterQuery[ModelT]:
        raise NotImplementedError

    def available_for_house(
        self,
        house: object,
        include: object = (),
        exclude: object = (),
    ) -> ContentFighterQuery[ModelT]:
        raise NotImplementedError


class _FighterCostQuery[ModelT: models.Model](ContentQuery[ModelT]):
    def with_cost_for_fighter(self, content_fighter: object) -> Self:
        raise NotImplementedError


class _FighterCostObjects[ModelT: models.Model](
    _ManagerView[ModelT, _FighterCostQuery[ModelT]]
):
    def all_content(self) -> _FighterCostQuery[ModelT]:
        raise NotImplementedError

    def with_packs(
        self, packs: object, include_archived_items: bool = False
    ) -> _FighterCostQuery[ModelT]:
        raise NotImplementedError

    def exclude_pack_content(self) -> _FighterCostQuery[ModelT]:
        raise NotImplementedError

    def with_cost_for_fighter(
        self, content_fighter: object
    ) -> _FighterCostQuery[ModelT]:
        raise NotImplementedError


class ContentEquipmentUpgradeObjects[ModelT: models.Model](_FighterCostObjects[ModelT]):
    """``ContentEquipmentUpgrade.objects``."""


class ContentWeaponProfileObjects[ModelT: models.Model](_FighterCostObjects[ModelT]):
    """``ContentWeaponProfile.objects``."""


class ContentWeaponAccessoryObjects[ModelT: models.Model](_FighterCostObjects[ModelT]):
    """``ContentWeaponAccessory.objects``."""


class AssignmentQuery[ModelT: models.Model](ModelObjects[ModelT]):
    def with_related_data(self) -> Self:
        raise NotImplementedError

    def create_with_facts(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError


class AssignmentObjects[ModelT: models.Model](
    _ManagerView[ModelT, AssignmentQuery[ModelT]]
):
    """``ListFighterEquipmentAssignment.objects``."""

    def with_related_data(self) -> AssignmentQuery[ModelT]:
        raise NotImplementedError

    def create_with_facts(self, user: object = None, **kwargs: object) -> ModelT:
        raise NotImplementedError


class QueuedTaskQuery[ModelT: models.Model](ModelObjects[ModelT]):
    """Local-queue queryset. ``deliverable`` keeps the due, unlocked rows."""

    def deliverable(self, now: datetime | None = None) -> Self:
        raise NotImplementedError


class QueuedTaskObjects[ModelT: models.Model](
    _ManagerView[ModelT, QueuedTaskQuery[ModelT]]
):
    """``QueuedTask.objects``. ``claim_one`` leases the next row, or none."""

    def deliverable(self, now: datetime | None = None) -> QueuedTaskQuery[ModelT]:
        raise NotImplementedError

    def claim_one(
        self,
        *,
        worker_id: str,
        lease: timedelta,
        now: datetime | None = None,
        ignore_schedule: bool = False,
    ) -> ModelT | None:
        raise NotImplementedError


class ManyRelatedObjects[ModelT: models.Model](
    _ManagerView[ModelT, ModelObjects[ModelT]]
):
    """Instance access to a many-to-many field.

    Never assign this class as a manager. Annotate the field, then assign
    the real ``ManyToManyField``::

        assignments: ManyRelatedObjects[Assignment]
        assignments = models.ManyToManyField(...)

    Django ignores the annotation. ``set`` replaces the related rows.
    ``filter`` returns ``ModelObjects``, which has no relation-only methods.
    """

    def add(self, *objs: ModelT, through_defaults: object = None) -> None:
        raise NotImplementedError

    def remove(self, *objs: ModelT) -> None:
        raise NotImplementedError

    def clear(self) -> None:
        raise NotImplementedError

    def set(
        self,
        objs: object,
        *,
        clear: bool = False,
        through_defaults: object = None,
    ) -> None:
        raise NotImplementedError


def read_annotation(instance: object, name: str) -> tuple[bool, object]:
    """Whether ``QuerySet.annotate`` stored ``name`` on ``instance``, and the value.

    An annotation is not a model field. Django assigns it with ``setattr``,
    which writes the instance ``__dict__``. The boolean is false only when
    the name was never set, so a stored ``None`` stays distinct from absence.
    Callers narrow the value with ``isinstance`` before using it.
    """
    values = getattr(instance, "__dict__", None)
    if not isinstance(values, dict) or name not in values:
        return False, None
    return True, values[name]
