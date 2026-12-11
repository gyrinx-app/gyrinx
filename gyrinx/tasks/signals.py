"""
Signal handlers for Django task lifecycle events.

These handlers manage TaskExecution records based on task lifecycle
signals from Django's task framework. This makes TaskExecution tracking
work with any backend (ImmediateBackend, PubSubBackend, etc.).
"""

import logging

from django.db import transaction
from django.dispatch import receiver
from django.tasks.base import TaskResult, TaskResultStatus
from django.tasks.signals import (
    log_task_finished,
    task_enqueued,
    task_finished,
    task_started,
)
from django.utils import timezone

from gyrinx.tasks.models import TaskExecution
from gyrinx.tracing import traced

logger = logging.getLogger(__name__)
django_task_logger = logging.getLogger("django.tasks")

# Django's receiver attaches the active exception traceback to failed-task logs.
# The durable TaskExecution retains that detail; production logs keep only its type.
task_finished.disconnect(log_task_finished)


def _task_name(task: object | None) -> str:
    if task is None:
        return "unknown"
    func = getattr(task, "func", None)
    function_name = getattr(func, "__name__", None)
    if isinstance(function_name, str):
        return function_name
    name = getattr(task, "__name__", str(task))
    if isinstance(name, str):
        return name
    return str(name)


@receiver(task_finished)
def log_task_finished_bounded(
    sender: type[object] | None, task_result: TaskResult, **kwargs: object
) -> None:
    error_type = None
    if task_result.errors:
        error_type = getattr(task_result.errors[0], "exception_class_path", None)
    django_task_logger.log(
        logging.ERROR
        if task_result.status == TaskResultStatus.FAILED
        else logging.INFO,
        "Task finished",
        extra={
            "task_id": task_result.id,
            "task_name": task_result.task.module_path,
            "status": task_result.status,
            "error_type": error_type,
        },
    )


@receiver(task_enqueued)
@traced("signal_task_enqueued")
def handle_task_enqueued(
    sender: type[object] | None, task_result: TaskResult, **kwargs: object
) -> None:
    """
    Create TaskExecution record when a task is enqueued.

    Args:
        sender: The backend class that enqueued the task
        task_result: TaskResult instance with task metadata
    """
    task_name = _task_name(task_result.task)

    TaskExecution.objects.create(
        task_id=task_result.id,
        task_name=task_name,
        args=list(task_result.args) if task_result.args else [],
        kwargs=dict(task_result.kwargs) if task_result.kwargs else {},
        enqueued_at=task_result.enqueued_at or timezone.now(),
    )

    logger.debug(
        "Created TaskExecution for task %s (task_id=%s)",
        task_name,
        task_result.id,
    )


@receiver(task_started)
@traced("signal_task_started")
@transaction.atomic
def handle_task_started(
    sender: type[object] | None, task_result: TaskResult, **kwargs: object
) -> None:
    """Lock TaskExecution and start an eligible attempt.

    The lock covers both status checks and transitions. Without it, two
    retries could each reset FAILED to READY and start the same execution.
    Keep RUNNING and SUCCESSFUL records unchanged on duplicate signals.
    """
    try:
        execution = TaskExecution.objects.select_for_update().get(
            task_id=task_result.id
        )

        # Duplicate deliveries must preserve SUCCESSFUL and overlapping RUNNING
        # records. Reset FAILED to READY so a retry can record a new result.
        if execution.status in ("RUNNING", "SUCCESSFUL"):
            logger.debug(
                "Task %s already %s, skipping task_started (task_id=%s)",
                execution.task_name,
                execution.status,
                task_result.id,
            )
            return

        if execution.status == "FAILED":
            # Reset the failed record before the state machine permits READY to RUNNING.
            TaskExecution.objects.filter(pk=execution.pk).update(
                status="READY",
                started_at=None,
                finished_at=None,
                error_message="",
                error_traceback="",
                exception_class_path="",
                modified=timezone.now(),
            )
            execution.refresh_from_db()

        execution.mark_running()
        logger.debug(
            "Marked task %s as RUNNING (task_id=%s)",
            execution.task_name,
            task_result.id,
        )

    except TaskExecution.DoesNotExist:
        logger.warning(
            "TaskExecution not found for task_id=%s in task_started signal",
            task_result.id,
        )


@receiver(task_finished)
@traced("signal_task_finished")
@transaction.atomic
def handle_task_finished(
    sender: type[object] | None, task_result: TaskResult, **kwargs: object
) -> None:
    """
    Update TaskExecution to SUCCESSFUL or FAILED when task finishes.

    Locked for the same reason as task_started: the terminal-state guard below
    is check-then-act. Two concurrent finishes that both passed it would have
    the second raise InvalidStateTransition, now that transition_to() validates
    against the committed row — and via the Pub/Sub push handler that raise is a
    500, which is the redelivery storm the guard exists to prevent.

    Args:
        sender: The backend class that executed the task
        task_result: TaskResult instance with task metadata and results
    """
    try:
        execution = TaskExecution.objects.select_for_update().get(
            task_id=task_result.id
        )

        # Skip if already completed (idempotency)
        if execution.status in ("SUCCESSFUL", "FAILED"):
            logger.debug(
                "Task %s already %s, skipping (task_id=%s)",
                execution.task_name,
                execution.status,
                task_result.id,
            )
            return

        if task_result.status == TaskResultStatus.SUCCESSFUL:
            # Extract return value from TaskResult
            return_value = getattr(task_result, "_return_value", None)
            execution.mark_successful(return_value=return_value)
            logger.debug(
                "Marked task %s as SUCCESSFUL (task_id=%s)",
                execution.task_name,
                task_result.id,
            )

        elif task_result.status == TaskResultStatus.FAILED:
            # Extract error information from TaskResult
            error_message = ""
            error_traceback = ""
            exception_class_path = ""

            if task_result.errors:
                error = task_result.errors[0]
                # TaskError has exception_class_path and traceback attributes
                error_traceback = getattr(error, "traceback", "")
                stored_path = getattr(error, "exception_class_path", "")
                if isinstance(stored_path, str):
                    exception_class_path = stored_path

                # Extract actual error message from traceback's last line
                # Format: "ExceptionType: error message"
                if error_traceback:
                    last_line = error_traceback.strip().split("\n")[-1]
                    if ": " in last_line:
                        error_message = last_line.split(": ", 1)[1]
                    else:
                        error_message = last_line
                else:
                    # Fall back to exception class path
                    error_message = getattr(error, "exception_class_path", str(error))

            execution.mark_failed(
                error_message=error_message,
                error_traceback=error_traceback,
                exception_class_path=exception_class_path,
            )
            logger.debug(
                "Marked task %s as FAILED (task_id=%s)",
                execution.task_name,
                task_result.id,
            )

    except TaskExecution.DoesNotExist:
        logger.warning(
            "TaskExecution not found for task_id=%s in task_finished signal",
            task_result.id,
        )
