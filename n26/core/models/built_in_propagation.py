"""Record each built-in edit and the outcome of its asynchronous propagation.

Create the task in the edit transaction. Tasks progress from PENDING to
RUNNING, then DONE or FAILED. Retrying creates a new row rather than
reusing a completed or failed task. See n26.core.propagation.
"""

from django.db import models
from ulid import ULID

from gyrinx.state_machine import StateMachine, StateMachineAccessor
from n26.core.models.abstract import Base


class BuiltInPropagationTask(Base):
    # Cascade tasks with their built-in set. Suppressing the reverse accessor
    # does not hide this relation from library reference scans. The author-facing
    # delete page lists PROTECT references rather than these task rows.
    default_set = models.ForeignKey(
        "library.DefaultAssignmentSet",
        on_delete=models.CASCADE,
        related_name="+",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    default_set_id: ULID

    # Instance access returns the accessor. The assignment is the descriptor
    # Django installs; the annotation is the type-checker contract.
    # ``contribute_to_class`` adds the status column. Nothing is assigned here.
    status: str
    states: StateMachineAccessor
    states = StateMachine(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the accessor
        states=[
            ("PENDING", "Pending"),
            ("RUNNING", "Running"),
            ("DONE", "Done"),
            ("FAILED", "Failed"),
        ],
        initial="PENDING",
        transitions={
            "PENDING": ["RUNNING"],
            "RUNNING": ["DONE", "FAILED"],
        },
    )

    class Meta:
        verbose_name = "built-in propagation task"
        verbose_name_plural = "built-in propagation tasks"
        ordering = ["created"]

    def __str__(self):
        return f"{self.default_set}: {self.status}"
