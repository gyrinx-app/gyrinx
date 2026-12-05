"""Static contract for ``Model.objects``.

Django attaches ``objects`` in the model metaclass, and ``Manager`` is not
generic, so a type checker cannot see ``.get()`` or ``.first()`` as the
model. ``ModelObjects`` names that contract: ``get`` returns the model,
``first`` and ``last`` may return ``None``, and ``values`` / ``values_list``
return rows rather than model instances.

Never assign this class as a model's manager. An explicit manager is stored
on the model and can be written into migrations. The module lives in the
platform package so a model file can name the contract without importing an
edition's model package. Annotate ``objects`` on
each model that does not already assign it, as a bare annotation:
``objects: ModelObjects[Self]``. Django ignores annotations, so the real
manager stays in place. Putting that annotation on ``Base`` would hide a
custom manager such as ``ContentManager`` from the type checker, and field
access on the result would be typed as ``CharField`` rather than ``str``.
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
