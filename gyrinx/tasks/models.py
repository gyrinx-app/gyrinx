import logging
import uuid
from collections.abc import Iterator
from datetime import datetime, timedelta
from typing import ClassVar, Self

from django.core.exceptions import ObjectDoesNotExist
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from gyrinx.models import Base
from gyrinx.state_machine import StateMachine
from gyrinx.typed_manager import ModelObjects, QueuedTaskObjects, ValueRows

logger = logging.getLogger(__name__)

__all__ = ["TaskExecution", "QueuedTask"]


class TaskExecutionStateTransition:
    id: uuid.UUID
    instance_id: uuid.UUID
    from_status: str
    to_status: str
    transitioned_at: datetime
    metadata: dict[str, object]


class _TaskExecutionRows(ValueRows):
    def __iter__(self) -> Iterator[dict[str, object]]:
        raise NotImplementedError


class _TaskExecutionObjects(ModelObjects["TaskExecution"]):
    def values(self, *fields: str, **expressions: object) -> _TaskExecutionRows:
        raise NotImplementedError


class TaskExecution(Base):
    states = StateMachine(
        states=[
            ("READY", "Ready"),
            ("RUNNING", "Running"),
            ("SUCCESSFUL", "Successful"),
            ("FAILED", "Failed"),
        ],
        initial="READY",
        transitions={
            "READY": ["RUNNING", "FAILED"],
            "RUNNING": ["SUCCESSFUL", "FAILED"],
        },
    )

    task_id: str
    task_id = models.CharField(
        max_length=255,
        unique=True,
        db_index=True,
        help_text="External task ID from Django's task framework (TaskResult.id)",
    )
    task_name: str
    task_name = models.CharField(max_length=255, db_index=True)

    group_key: str
    group_key = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
        help_text="Logical operation this task run belongs to (e.g. 'campaign-start:<uuid>').",
    )
    label: str
    label = models.CharField(
        max_length=255,
        blank=True,
        default="",
        help_text="Human-readable name for this unit of work within its group.",
    )

    args: list[object]
    args = models.JSONField(default=list)
    kwargs: dict[str, object]
    kwargs = models.JSONField(default=dict)

    return_value: object | None
    return_value = models.JSONField(null=True, blank=True)
    error_message: str
    error_message = models.TextField(blank=True)
    error_traceback: str
    error_traceback = models.TextField(blank=True)
    exception_class_path: str
    exception_class_path = models.TextField(blank=True, default="")

    enqueued_at: datetime
    enqueued_at = models.DateTimeField(db_index=True)
    started_at: datetime | None
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at: datetime | None
    finished_at = models.DateTimeField(null=True, blank=True)

    objects: _TaskExecutionObjects
    status: str
    DoesNotExist: ClassVar[type[ObjectDoesNotExist]]

    class Meta:
        ordering = ["-enqueued_at"]
        indexes = [
            models.Index(fields=["task_name", "status"]),
            models.Index(fields=["status", "enqueued_at"]),
        ]
        verbose_name = "Task Execution"
        verbose_name_plural = "Task Executions"

    def __str__(self) -> str:
        return f"{self.task_name} ({self.status}) - {self.task_id}"

    def mark_running(self, metadata: dict[str, object] | None = None) -> None:
        with transaction.atomic():
            self.started_at = timezone.now()
            self.states.transition_to("RUNNING", metadata=metadata, save=False)
            self.save(update_fields=["started_at", "status", "modified"])

    def mark_successful(
        self,
        return_value: object = None,
        metadata: dict[str, object] | None = None,
    ) -> None:
        with transaction.atomic():
            self.finished_at = timezone.now()
            self.return_value = return_value
            self.states.transition_to("SUCCESSFUL", metadata=metadata, save=False)
            self.save(
                update_fields=["finished_at", "return_value", "status", "modified"]
            )

    def mark_failed(
        self,
        error_message: str,
        error_traceback: str = "",
        metadata: dict[str, object] | None = None,
        *,
        exception_class_path: str = "",
    ) -> None:
        with transaction.atomic():
            self.finished_at = timezone.now()
            self.error_message = error_message
            self.error_traceback = error_traceback
            self.exception_class_path = exception_class_path
            self.states.transition_to("FAILED", metadata=metadata, save=False)
            self.save(
                update_fields=[
                    "finished_at",
                    "error_message",
                    "error_traceback",
                    "exception_class_path",
                    "status",
                    "modified",
                ]
            )

    @property
    def is_complete(self) -> bool:
        return self.status in ("SUCCESSFUL", "FAILED")

    @property
    def is_success(self) -> bool:
        return self.status == "SUCCESSFUL"

    @property
    def is_failed(self) -> bool:
        return self.status == "FAILED"

    @property
    def duration(self) -> timedelta | None:
        if self.started_at and self.finished_at:
            return self.finished_at - self.started_at
        return None


class QueuedTaskQuerySet(models.QuerySet):
    def deliverable(self, now: datetime | None = None) -> QueuedTaskQuerySet:
        now = now or timezone.now()
        return self.filter(available_at__lte=now).filter(
            Q(locked_until__isnull=True) | Q(locked_until__lte=now)
        )


class QueuedTaskManager(models.Manager.from_queryset(QueuedTaskQuerySet)):
    def claim_one(
        self,
        *,
        worker_id: str,
        lease: timedelta,
        now: datetime | None = None,
        ignore_schedule: bool = False,
    ) -> QueuedTask | None:
        now = now or timezone.now()
        with transaction.atomic():
            base = self if ignore_schedule else self.deliverable(now)
            if ignore_schedule:
                base = base.filter(
                    Q(locked_until__isnull=True) | Q(locked_until__lte=now)
                )
            row = (
                base.select_for_update(skip_locked=True)
                .order_by("available_at", "created")
                .first()
            )
            if row is None:
                return None
            row.attempts += 1
            row.locked_until = now + lease
            row.locked_by = worker_id
            row.save(
                update_fields=["attempts", "locked_until", "locked_by", "modified"]
            )
            return row


class QueuedTask(Base):
    task_id: str
    task_id = models.CharField(
        max_length=255,
        db_index=True,
        help_text="Matches TaskExecution.task_id (the Django TaskResult.id).",
    )
    task_name: str
    task_name = models.CharField(max_length=255, db_index=True)

    args: list[object]
    args = models.JSONField(default=list)
    kwargs: dict[str, object]
    kwargs = models.JSONField(default=dict)

    enqueued_at: datetime
    enqueued_at = models.DateTimeField()
    available_at: datetime
    available_at = models.DateTimeField(
        db_index=True,
        help_text="Earliest delivery time. Set forward for deferred tasks and "
        "for retry backoff.",
    )

    attempts: int
    attempts = models.PositiveIntegerField(default=0)
    max_attempts: int
    max_attempts = models.PositiveIntegerField(default=5)

    locked_until: datetime | None
    locked_until = models.DateTimeField(
        null=True,
        blank=True,
        db_index=True,
        help_text="Visibility lease: while set and in the future, the row is "
        "hidden from other workers.",
    )
    locked_by: str
    locked_by = models.CharField(max_length=64, blank=True, default="")
    last_error: str
    last_error = models.TextField(blank=True, default="")

    objects: QueuedTaskObjects[Self]
    objects = QueuedTaskManager()

    class Meta:
        ordering = ["available_at", "created"]
        indexes = [
            models.Index(fields=["available_at", "locked_until"]),
            models.Index(fields=["task_name"]),
        ]
        verbose_name = "Queued Task"
        verbose_name_plural = "Queued Tasks"

    def __str__(self) -> str:
        return f"{self.task_name} (attempt {self.attempts}/{self.max_attempts}) - {self.task_id}"

    @property
    def attempts_exhausted(self) -> bool:
        return self.attempts >= self.max_attempts
