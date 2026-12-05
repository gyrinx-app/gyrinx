"""Installation state for the structured counter journal.

A single site-wide switch. Deployment creates the schema; a recorded
maintenance run sets every counter's opening balance before writers are
enabled.
"""

from typing import Self

from django.db import models

from gyrinx.typed_manager import ModelObjects


class CounterTracking(models.Model):
    # Bare ``models.Model``: Django creates ``objects`` in the metaclass.
    objects: ModelObjects[Self]

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    activated_at = models.DateTimeField(null=True, blank=True, editable=False)
    activation_run = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(id=1), name="counter_tracking_singleton"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(activated_at__isnull=True, activation_run__isnull=True)
                    | models.Q(activated_at__isnull=False, activation_run__isnull=False)
                ),
                name="counter_tracking_activation_complete",
            ),
        ]

    def __str__(self):
        state = "active" if self.activated_at else "inactive"
        return f"Counter history: {state}"
