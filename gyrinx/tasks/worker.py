import enum
import logging
import threading
from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Protocol

from django.db import close_old_connections
from django.utils import timezone

from gyrinx.tasks.executor import TaskFunction, run_task
from gyrinx.tasks.faults import FaultConfig
from gyrinx.tasks.registry import get_task
from gyrinx.tasks.route import TaskRoute

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from gyrinx.tasks.models import QueuedTask

DEFAULT_MIN_RETRY_DELAY = 10
DEFAULT_MAX_RETRY_DELAY = 600


class InjectedFailure(Exception):
    pass


class ClaimedQueuedTask(Protocol):
    task_id: str
    task_name: str
    args: list[object]
    kwargs: dict[str, object]
    enqueued_at: datetime
    attempts: int
    available_at: datetime
    locked_until: datetime | None
    locked_by: str
    last_error: str

    @property
    def attempts_exhausted(self) -> bool:
        pass

    def delete(self) -> None:
        pass

    def save(self, *, update_fields: Sequence[str]) -> None:
        pass


class Outcome(enum.StrEnum):
    SUCCESS = "success"
    DROPPED = "dropped"
    RETRY_SCHEDULED = "retry_scheduled"
    GAVE_UP = "gave_up"
    UNKNOWN_TASK = "unknown_task"
    DEFERRED = "deferred"


def _resolve(task_name: str) -> tuple[TaskFunction | None, TaskRoute | None]:
    route = get_task(task_name)
    if route is None:
        return None, None
    return route._underlying_func, route


def compute_backoff(route: TaskRoute | None, attempts: int) -> timedelta:
    min_delay = route.min_retry_delay if route else DEFAULT_MIN_RETRY_DELAY
    max_delay = route.max_retry_delay if route else DEFAULT_MAX_RETRY_DELAY
    delay = min_delay * (2 ** max(0, attempts - 1))
    return timedelta(seconds=min(delay, max_delay))


def _reset_execution_for_attempt(task_id: str) -> None:
    from gyrinx.tasks.models import TaskExecution

    TaskExecution.objects.filter(task_id=task_id).exclude(
        status__in=["READY", "SUCCESSFUL"]
    ).update(
        status="READY",
        started_at=None,
        finished_at=None,
        error_message="",
        error_traceback="",
        exception_class_path="",
        modified=timezone.now(),
    )


def _mark_execution_failed(task_id: str, error: str | BaseException | None) -> None:
    from gyrinx.tasks.models import TaskExecution

    execution = TaskExecution.objects.filter(task_id=task_id).first()
    if execution and execution.status not in ("SUCCESSFUL", "FAILED"):
        execution.mark_failed(error_message=str(error)[:500])


def deliver(
    qt: QueuedTask,
    *,
    force_fail: bool = False,
    drop: bool = False,
    fault: FaultConfig | None = None,
    sender: type[object] | None = None,
) -> Outcome:
    func, route = _resolve(qt.task_name)
    if func is None:
        logger.error(
            "QueuedTask %s references unregistered task %r; discarding",
            qt.task_id,
            qt.task_name,
        )
        _mark_execution_failed(qt.task_id, f"Unregistered task {qt.task_name!r}")
        qt.delete()
        return Outcome.UNKNOWN_TASK

    from gyrinx.site.write_pause import task_delivery_gate

    with task_delivery_gate(route, qt.kwargs) as admission:
        if not admission.allowed:
            qt.attempts = max(0, qt.attempts - 1)
            qt.available_at = timezone.now() + timedelta(seconds=30)
            qt.locked_until = None
            qt.locked_by = ""
            qt.save(
                update_fields=[
                    "attempts",
                    "available_at",
                    "locked_until",
                    "locked_by",
                    "modified",
                ]
            )
            return Outcome.DEFERRED
        return _deliver_admitted(
            qt,
            route=route,
            func=func,
            force_fail=force_fail,
            drop=drop,
            fault=fault,
            sender=sender,
        )


def _deliver_admitted(
    qt: QueuedTask,
    *,
    route: TaskRoute | None,
    func: TaskFunction,
    force_fail: bool,
    drop: bool,
    fault: FaultConfig | None,
    sender: type[object] | None,
) -> Outcome:
    if fault is not None:
        fault.sleep()

    if drop or (fault is not None and fault.should_drop()):
        logger.warning(
            "Dropping delivery of %s (task_id=%s) — simulated message loss",
            qt.task_name,
            qt.task_id,
        )
        qt.delete()
        return Outcome.DROPPED

    inject_fail = force_fail or (fault is not None and fault.should_fail())

    if inject_fail:
        ok, error = False, InjectedFailure("fault-injected delivery failure")
    else:
        if qt.attempts > 1:
            _reset_execution_for_attempt(qt.task_id)
        ok, _rv, error = run_task(
            func,
            task_name=qt.task_name,
            task_id=qt.task_id,
            args=qt.args,
            kwargs=qt.kwargs,
            enqueued_at=qt.enqueued_at,
            sender=sender,
            track_extra={"attempt": qt.attempts},
        )

    if ok:
        if fault is not None and fault.should_duplicate():
            logger.info(
                "Duplicate delivery of %s (task_id=%s) — exercising idempotency",
                qt.task_name,
                qt.task_id,
            )
            run_task(
                func,
                task_name=qt.task_name,
                task_id=qt.task_id,
                args=qt.args,
                kwargs=qt.kwargs,
                enqueued_at=qt.enqueued_at,
                sender=sender,
                track_extra={"attempt": qt.attempts, "duplicate": True},
                emit_signals=False,
            )
        qt.delete()
        return Outcome.SUCCESS

    if qt.attempts_exhausted:
        logger.error(
            "QueuedTask %s (%s) gave up after %s attempt(s): %s",
            qt.task_id,
            qt.task_name,
            qt.attempts,
            error,
        )
        _mark_execution_failed(qt.task_id, error)
        qt.delete()
        return Outcome.GAVE_UP

    backoff = compute_backoff(route, qt.attempts)
    qt.available_at = timezone.now() + backoff
    qt.locked_until = None
    qt.locked_by = ""
    qt.last_error = str(error)[:2000]
    qt.save(
        update_fields=[
            "available_at",
            "locked_until",
            "locked_by",
            "last_error",
            "modified",
        ]
    )
    logger.info(
        "QueuedTask %s (%s) failed attempt %s; retrying in %ss",
        qt.task_id,
        qt.task_name,
        qt.attempts,
        int(backoff.total_seconds()),
    )
    return Outcome.RETRY_SCHEDULED


class TaskWorkerPool:
    def __init__(
        self,
        *,
        num_workers: int = 2,
        lease_seconds: int = 300,
        poll_interval: float = 1.0,
        fault: FaultConfig | None = None,
    ):
        self.num_workers = max(1, num_workers)
        self.lease = timedelta(seconds=lease_seconds)
        self.poll_interval = poll_interval
        self.fault = fault or FaultConfig.disabled()
        self._threads: list[threading.Thread] = []
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._started = False
        self._lock = threading.Lock()

    def ensure_started(self) -> None:
        if self._started:
            return
        with self._lock:
            if self._started:
                return
            for i in range(self.num_workers):
                name = f"gyrinx-task-worker-{i}"
                t = threading.Thread(target=self._loop, name=name, daemon=True)
                t.start()
                self._threads.append(t)
            self._started = True
            logger.info(
                "Started local task worker pool (%s worker(s)%s)",
                self.num_workers,
                ", faults ON" if self.fault.enabled else "",
            )

    def notify(self) -> None:
        self._wake.set()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        for t in self._threads:
            t.join(timeout=timeout)
        still_alive = [t for t in self._threads if t.is_alive()]
        self._threads.clear()
        self._started = False
        if not still_alive:
            self._stop.clear()
            self._wake.clear()

    def _loop(self) -> None:
        from gyrinx.tasks.models import QueuedTask

        worker_id = threading.current_thread().name
        while not self._stop.is_set():
            # Each poll cycle gets a fresh connection state; a worker thread must
            # not hang onto (or share) a request's DB connection.
            close_old_connections()
            try:
                qt = QueuedTask.objects.claim_one(worker_id=worker_id, lease=self.lease)
            except Exception:
                logger.exception("Task worker failed to claim; backing off")
                qt = None

            if qt is None:
                self._wake.wait(self.poll_interval)
                self._wake.clear()
                continue

            try:
                deliver(qt, fault=self.fault)
            except Exception:
                logger.exception(
                    "Unexpected error delivering task %s; leaving row for lease "
                    "expiry / redelivery",
                    getattr(qt, "task_id", "?"),
                )
            finally:
                close_old_connections()
