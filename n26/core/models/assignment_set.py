"""Assignment sets select one model's equipment for a card.

Select model-hosted weapons and wargear; ammunition follows its weapon.
Other assignments appear on every card. Without a set, show all equipment.
Selections change no stored rating and use plain saves rather than operations.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from gyrinx.typed_manager import ManyRelatedObjects
from n26.core.models.abstract import Base
from n26.core.models.assignment import Assignment

SELECTABLE_FIELDS = ("weapon", "wargear")


class AssignmentSet(Base):
    miniature = models.ForeignKey(
        "n26.Miniature", on_delete=models.CASCADE, related_name="assignment_sets"
    )
    name = models.CharField(max_length=200)
    assignments: ManyRelatedObjects[Assignment]
    assignments = models.ManyToManyField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the relation
        "n26.Assignment",
        blank=True,
        related_name="assignment_sets",
        help_text=(
            "The model's equipment shown on this card. Equipment not listed "
            "is hidden on this card but stays owned."
        ),
    )

    class Meta:
        verbose_name = "assignment set"
        verbose_name_plural = "assignment sets"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "miniature", Lower("name"), name="assignment_set_unique_per_model"
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.miniature})"

    def validate_assignments(self):
        """Every selected assignment must be this model's own equipment.

        Not ``clean()``: M2M rows can only be checked once both sides exist.
        Call after editing the selection.
        """
        problems = []
        for assignment in self.assignments.all():
            if assignment.miniature_id != self.miniature_id:
                problems.append(f"{assignment} is not on {self.miniature}")
            elif all(
                getattr(assignment, f"{field}_id") is None
                for field in SELECTABLE_FIELDS
            ):
                problems.append(
                    f"{assignment} is not equipment — only weapons and wargear "
                    f"can vary between cards"
                )
        if problems:
            raise ValidationError(problems)

    def selected_ids(self):
        return set(self.assignments.values_list("pk", flat=True))
