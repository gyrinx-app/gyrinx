from collections.abc import Callable, Mapping
from dataclasses import dataclass

from django import forms
from django.contrib.auth import get_user_model
from django.db.models import QuerySet

__all__ = [
    "BroadcastAudience",
    "broadcast_audiences",
    "get_broadcast_audience",
    "register_broadcast_audience",
]

User = get_user_model()


@dataclass(frozen=True)
class BroadcastAudience:
    key: str
    label: str
    recipients: Callable[[Mapping], QuerySet]
    field_name: str | None = None
    field: Callable[[], forms.Field] | None = None
    field_required_error: str = "This is required for the selected audience."


_audiences: dict[str, BroadcastAudience] = {}


def register_broadcast_audience(audience: BroadcastAudience) -> None:
    _audiences[audience.key] = audience


def broadcast_audiences() -> tuple[BroadcastAudience, ...]:
    return tuple(_audiences.values())


def get_broadcast_audience(key: str) -> BroadcastAudience | None:
    return _audiences.get(key)


def _all_active_users(cleaned_data):
    return User.objects.filter(is_active=True)


register_broadcast_audience(
    BroadcastAudience(
        key="all_active",
        label="All active users",
        recipients=_all_active_users,
    )
)
