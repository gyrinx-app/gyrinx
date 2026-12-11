"""
Shared task-execution core.

Both the production Pub/Sub push handler (``gyrinx.tasks.views``) and the local
``DatabaseBackend`` (``gyrinx.tasks.local_backend``) run a task's underlying
function through :func:`run_task`. That way dev/test and prod fire *identical*
``task_started`` / ``task_finished`` signals and drive the same ``TaskExecution``
bookkeeping — the two delivery paths can't quietly diverge.

``run_task`` never re-raises a task's own exception: it captures it into a FAILED
``TaskResult`` and returns ``ok=False``. Callers decide what a failure means for
their transport (Pub/Sub returns 500 to nack; the local worker reschedules with
backoff; ImmediateBackend-style eager execution just records it).
"""

import builtins
import json
import logging
import traceback
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TypedDict

from django.tasks import TaskResult
from django.tasks.base import (
    DEFAULT_TASK_PRIORITY,
    DEFAULT_TASK_QUEUE_NAME,
    Task,
    TaskError,
    TaskResultStatus,
)
from django.tasks.signals import task_finished, task_started
from django.utils import timezone

from gyrinx.tracker import track

logger = logging.getLogger(__name__)

type TaskFunction = Callable[..., object]


class TaskTrackLabels(TypedDict, total=False):
    attempt: int
    duplicate: bool
    message_id: str


class TaskExecutionSender:
    """Sentinel ``sender`` for task lifecycle signals when a backend doesn't pass
    its own. The lifecycle receivers key off the ``TaskResult``, not the sender,
    so any stable class works — this just avoids importing a concrete backend
    (and its heavy deps) into the executor."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _SignalTask(Task):
    signal_path: str

    @classmethod
    def skipping_backend_validation(
        cls,
        *,
        priority: int,
        func: Callable[..., object],
        backend: str,
        queue_name: str,
        run_after: datetime | None,
        signal_path: str,
    ) -> _SignalTask:
        task = object.__new__(cls)
        object.__setattr__(task, "priority", priority)
        object.__setattr__(task, "func", func)
        object.__setattr__(task, "backend", backend)
        object.__setattr__(task, "queue_name", queue_name)
        object.__setattr__(task, "run_after", run_after)
        object.__setattr__(task, "takes_context", False)
        object.__setattr__(task, "signal_path", signal_path)
        return task

    @property
    def module_path(self) -> str:
        return self.signal_path


def _signal_task_not_called() -> None:
    raise RuntimeError("signal stand-in tasks are not called")


def build_task_result(
    task_id: str,
    task_name: str,
    args: Sequence[object],
    kwargs: Mapping[str, object],
    status: TaskResultStatus,
    enqueued_at: datetime | None = None,
    return_value: object | None = None,
    error: Exception | None = None,
) -> TaskResult:
    """Construct a ``TaskResult`` for firing task lifecycle signals.

    Mirrors the object Django's own backends build. ``_return_value`` is only
    attached for a successful, JSON-serialisable result (matching what the
    signal handler persists onto ``TaskExecution``).
    """
    now = timezone.now()

    errors = []
    if error is not None:
        exception_type = type(error)
        errors.append(
            TaskError(
                exception_class_path=f"{exception_type.__module__}.{exception_type.__qualname__}",
                traceback="".join(
                    traceback.format_exception(type(error), error, error.__traceback__)
                ),
            )
        )

    result = TaskResult(
        task=_SignalTask.skipping_backend_validation(
            priority=DEFAULT_TASK_PRIORITY,
            func=_signal_task_not_called,
            backend="default",
            queue_name=DEFAULT_TASK_QUEUE_NAME,
            run_after=None,
            signal_path=task_name,
        ),
        id=task_id,
        status=status,
        enqueued_at=enqueued_at,
        started_at=now if status == TaskResultStatus.RUNNING else None,
        finished_at=now
        if status in (TaskResultStatus.SUCCESSFUL, TaskResultStatus.FAILED)
        else None,
        last_attempted_at=now,
        args=list(args),
        kwargs=dict(kwargs),
        backend="default",
        errors=errors,
        worker_ids=[],
    )

    if return_value is not None and status == TaskResultStatus.SUCCESSFUL:
        try:
            json.dumps(return_value)
            object.__setattr__(result, "_return_value", return_value)
        except TypeError, ValueError:
            logger.debug(
                "Task return value is not JSON-serializable, not storing",
                extra={"task_id": task_id},
            )

    return result


def task_error_from_failure(
    error_message: str,
    error_traceback: str,
    exception_class_path: str = "",
) -> TaskError:
    """Rebuild the ``TaskError`` stored for a failed execution.

    New rows keep Django's ``exception_class_path``. Older rows only have the
    formatted traceback. Its last line is usually ``Qualname: message``, and a
    builtin qualname is restored to ``builtins.<Qualname>``. A multiline
    message or an exception note can occupy that last line, so this fallback
    is only for rows recorded before the path was stored.
    """
    class_path = exception_class_path or error_message
    if not exception_class_path and error_traceback:
        qualname = error_traceback.rstrip().splitlines()[-1].split(": ", 1)[0].strip()
        builtin = getattr(builtins, qualname, None)
        if isinstance(builtin, type) and issubclass(builtin, BaseException):
            class_path = f"builtins.{qualname}"
        elif qualname:
            class_path = qualname
    return TaskError(
        exception_class_path=class_path,
        traceback=error_traceback,
    )


def run_task(
    func: TaskFunction,
    *,
    task_name: str,
    task_id: str,
    args: Sequence[object],
    kwargs: Mapping[str, object],
    enqueued_at: datetime | None = None,
    sender: type[object] | None = None,
    track_extra: TaskTrackLabels | None = None,
    emit_signals: bool = True,
) -> tuple[bool, object | None, BaseException | None]:
    """Run func with task lifecycle signals and return (ok, return_value, error).

    Task exceptions return ok=False and the exception instead of propagating,
    allowing each transport to apply its retry policy.

    With emit_signals=False, run the function without changing TaskExecution.
    Local duplicate deliveries use this to preserve an existing successful
    result while exercising the task's idempotency.
    """
    sender = sender or TaskExecutionSender
    labels: TaskTrackLabels = track_extra or {}

    if emit_signals:
        started = build_task_result(
            task_id, task_name, args, kwargs, TaskResultStatus.RUNNING, enqueued_at
        )
        task_started.send(sender=sender, task_result=started)
    track("task_started", task_id=task_id, task_name=task_name, **labels)

    try:
        return_value = func(*args, **kwargs)
    except Exception as e:
        if emit_signals:
            failed = build_task_result(
                task_id,
                task_name,
                args,
                kwargs,
                TaskResultStatus.FAILED,
                enqueued_at,
                error=e,
            )
            task_finished.send(sender=sender, task_result=failed)
        track(
            "task_failed",
            task_id=task_id,
            task_name=task_name,
            error_type=type(e).__name__,
            **labels,
        )
        logger.error(
            "Task failed",
            extra={
                "task_id": task_id,
                "task_name": task_name,
                "error_type": type(e).__name__,
                "context": dict(labels),
            },
        )
        return False, None, e

    if emit_signals:
        finished = build_task_result(
            task_id,
            task_name,
            args,
            kwargs,
            TaskResultStatus.SUCCESSFUL,
            enqueued_at,
            return_value=return_value,
        )
        task_finished.send(sender=sender, task_result=finished)
    track("task_completed", task_id=task_id, task_name=task_name, **labels)
    return True, return_value, None
