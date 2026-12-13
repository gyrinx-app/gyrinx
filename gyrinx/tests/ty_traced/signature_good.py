"""Calls ty must accept when traced keeps the wrapped signature."""

from types import CoroutineType
from typing import Any, assert_type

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


def accepted() -> None:
    assert_type(bare(1), int)
    assert_type(empty(1), int)
    assert_type(named(1, y="a"), str)
    assert_type(attributed(1), int)
    assert_type(Box().method(1), int)
    assert_type(Box().bare_method(1), int)
    assert_type(async_named(1), CoroutineType[Any, Any, int])
    assert_type(async_bare(1), CoroutineType[Any, Any, int])
    assert_type(atomic_one(n=1), int)
