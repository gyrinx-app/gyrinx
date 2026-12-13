"""Calls ty must reject when traced keeps the wrapped signature."""

from django.db import transaction

from gyrinx.tracing import traced


@traced
def bare(x: int) -> int:
    return x


@traced()
def empty(x: int) -> int:
    return x


@traced("named")
def named(x: int, *, y: str) -> str:
    return y


@traced(cache_type="list_cost")
def attributed(x: int) -> int:
    return x


class Box:
    @traced("method")
    def method(self, n: int) -> int:
        return n

    @traced
    def bare_method(self, n: int) -> int:
        return n


@traced("async_named")
async def async_named(n: int) -> int:
    return n


@traced
async def async_bare(n: int) -> int:
    return n


@traced("atomic")
@transaction.atomic
def atomic_one(*, n: int) -> int:
    return n


def _hold(value: object) -> None:
    del value


def rejected() -> None:
    bare("no")
    empty("no")
    named(1, "a")
    attributed("no")
    Box().method("no")
    Box().bare_method("no")
    _hold(async_named("no"))
    _hold(async_bare("no"))
    atomic_one(1)
    atomic_one(n="x")
