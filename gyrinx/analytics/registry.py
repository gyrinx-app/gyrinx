from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime

from django.db.models import Count, QuerySet
from django.db.models.functions import TruncDate

__all__ = [
    "GrowthSeries",
    "daily_counts_by_date",
    "growth_series",
    "register_growth_series",
]


@dataclass(frozen=True)
class GrowthSeries:
    key: str
    label: str
    border_color: str
    background_color: str
    daily_counts: Callable[[datetime], Mapping[date, int]]
    edition: str


_series: dict[str, GrowthSeries] = {}


def register_growth_series(series: GrowthSeries) -> None:
    _series[series.key] = series


def growth_series(edition: str | None = None) -> tuple[GrowthSeries, ...]:
    series = tuple(_series.values())
    if edition is None:
        return series
    return tuple(s for s in series if s.edition == edition)


def daily_counts_by_date(
    queryset: QuerySet, start_date: datetime, field: str = "created"
) -> dict[date, int]:
    rows = (
        queryset.filter(**{f"{field}__gte": start_date})
        .annotate(_day=TruncDate(field))
        .values("_day")
        .annotate(_count=Count("id"))
        .order_by("_day")
    )
    return {row["_day"]: row["_count"] for row in rows}
