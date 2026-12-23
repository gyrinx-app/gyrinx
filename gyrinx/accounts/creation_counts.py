"""Lifetime activity by creator, independent of present roster ownership."""

from collections.abc import Callable, Iterable
from itertools import batched
from uuid import UUID

from django.conf import settings
from django.db.models import Count

from gyrinx.accounts.models import CreationFact

_sources: list[Callable[[], Iterable[tuple[int, str, UUID]]]] = []


def register_creation_source(source):
    _sources.append(source)


def record_creation(user, metric: str, object_id: UUID):
    """Record inside the originating command, so refused attempts leave no credit."""
    if not settings.AUDIENCE_WRITES_ENABLED:
        return
    CreationFact.objects.create(user=user, metric=metric, object_id=object_id)


def import_historical_creations():
    """Seed once from edition journals. Retrying a partial import is safe.

    Only explicit creations still identifiable in the journals qualify. Older
    records deleted along with their histories cannot be reconstructed.
    """
    if not settings.AUDIENCE_WRITES_ENABLED:
        return
    for source in _sources:
        for batch in batched(source(), 1000, strict=False):
            CreationFact.objects.bulk_create(
                [
                    CreationFact(user_id=user, metric=metric, object_id=pk)
                    for user, metric, pk in batch
                ],
                ignore_conflicts=True,
            )


def creation_counts() -> dict[int, dict[str, int]]:
    """Aggregate creation facts in one query, regardless of audience count."""
    result: dict[int, dict[str, int]] = {}
    metrics = dict.fromkeys(
        ("gangs_n23", "fighters_n23", "gangs_n26", "fighters_n26"), 0
    )
    for user, metric, total in (
        CreationFact.objects.order_by()
        .values_list("user_id", "metric")
        .annotate(total=Count("*"))
    ):
        result.setdefault(user, metrics.copy())[metric] = total
    return result
