import re
import zoneinfo
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, TypeIs, Unpack

from django.conf import settings
from django.tasks import Task
from typing_extensions import TypedDict

CRON_FIELD_PATTERN = r"(\*|[0-9]+(-[0-9]+)?(,[0-9]+(-[0-9]+)?)*)(\/[0-9]+)?"
CRON_PATTERN = re.compile(rf"^{CRON_FIELD_PATTERN}(\s+{CRON_FIELD_PATTERN}){{4}}$")


def validate_cron_expression(schedule: str) -> None:
    if not CRON_PATTERN.match(schedule):
        raise ValueError(
            f"Invalid cron expression: '{schedule}'. "
            f"Expected 5 space-separated fields (minute hour day-of-month month day-of-week). "
            f"Example: '0 3 * * *' (daily at 3am) or '*/10 * * * *' (every 10 minutes)"
        )


def validate_timezone(timezone: str) -> None:
    try:
        zoneinfo.ZoneInfo(timezone)
    except zoneinfo.ZoneInfoNotFoundError:
        raise ValueError(
            f"Invalid timezone: '{timezone}'. "
            f"Must be a valid IANA timezone (e.g., 'UTC', 'Europe/London', 'America/New_York')"
        ) from None


@dataclass
class PausedTaskConsumer:
    run_id_kwarg: str = "backfill_id"
    generation_kwarg: str = "pause_generation"


class _TaskRouteOptionFields(TypedDict, total=False):
    ack_deadline: int
    min_retry_delay: int
    max_retry_delay: int
    schedule: str | None
    schedule_timezone: str
    exclusive_write: bool
    confirm_publish: bool


class ScopedTaskRouteOptions(_TaskRouteOptionFields, total=False, closed=True):
    paused_consumer: PausedTaskConsumer | None


class PausedTaskRouteOptions(_TaskRouteOptionFields, total=False, closed=True):
    pass


type TaskRouteFunction = Task | Callable[..., object]


class _TaskFunction(Protocol):
    __name__: str
    __module__: str

    def __call__(self, *args: object, **kwargs: object) -> object:
        raise NotImplementedError


def _has_module_name(func: object) -> TypeIs[_TaskFunction]:
    name = getattr(func, "__name__", None)
    module = getattr(func, "__module__", None)
    return isinstance(name, str) and isinstance(module, str)


def _named_function(func: object) -> _TaskFunction:
    if _has_module_name(func):
        return func
    for attr in ("__name__", "__module__"):
        value = getattr(func, attr)
        if not isinstance(value, str):
            raise TypeError(
                f"task function {attr} must be a string, got {type(value).__name__}"
            )
    raise TypeError("task function name and module must be strings")


@dataclass
class TaskRoute:
    func: TaskRouteFunction
    ack_deadline: int = 300
    min_retry_delay: int = 10
    max_retry_delay: int = 600
    schedule: str | None = None
    schedule_timezone: str = "UTC"
    write_scope: str | None = None
    paused_consumer: PausedTaskConsumer | None = None
    exclusive_write: bool = False
    confirm_publish: bool = False

    def __post_init__(self):
        if self.schedule is not None:
            validate_cron_expression(self.schedule)
            validate_timezone(self.schedule_timezone)
        if self.paused_consumer is not None and not self.write_scope:
            raise ValueError("paused_consumer requires write_scope")
        if self.exclusive_write and not self.write_scope:
            raise ValueError("exclusive_write requires write_scope")

    @property
    def _underlying_func(self) -> _TaskFunction:
        func = self.func
        if isinstance(func, Task):
            func = func.func
        return _named_function(func)

    @property
    def name(self) -> str:
        return self._underlying_func.__name__

    @property
    def path(self) -> str:
        func = self._underlying_func
        return f"{func.__module__}.{func.__name__}"

    @property
    def topic_name(self) -> str:
        env = getattr(settings, "TASKS_ENVIRONMENT", "dev")
        return f"{env}--gyrinx.tasks--{self.path}"

    @property
    def scheduler_job_name(self) -> str:
        if not self.schedule:
            raise ValueError(f"Task {self.name} has no schedule configured")
        env = getattr(settings, "TASKS_ENVIRONMENT", "dev")
        safe_path = self.path.replace(".", "-")
        return f"{env}--gyrinx-scheduler--{safe_path}"

    @property
    def is_scheduled(self) -> bool:
        return self.schedule is not None

    def __repr__(self) -> str:
        parts = [f"TaskRoute({self.name}", f"ack_deadline={self.ack_deadline}"]
        if self.schedule:
            parts.append(f"schedule={self.schedule!r}")
        return ", ".join(parts) + ")"


def route_with_scope(
    func: TaskRouteFunction,
    write_scope: str,
    **options: Unpack[ScopedTaskRouteOptions],
) -> TaskRoute:
    return TaskRoute(func, write_scope=write_scope, **options)
