"""A held or discarded Gang Tactic, its library table, roll and contributing fighter."""

from typing import Self, cast

from django.db import models
from django.db.models import Q
from ulid import ULID

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Archived, Base


class GangTactic(Base, Archived):
    objects: ModelObjects[Self]

    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="tactics"
    )
    picklist = models.ForeignKey(
        "library.Picklist",
        on_delete=models.PROTECT,
        related_name="gang_tactics",
        help_text="The Gang Tactics table this was rolled on.",
    )
    pickable = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        related_name="gang_tactics",
        help_text="The tactic the roll landed on.",
    )
    roll = models.PositiveSmallIntegerField(
        help_text="The roll that landed on this tactic."
    )
    source = models.ForeignKey(
        "n26.Miniature",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="gang_tactics",
        help_text="The model whose rank this tactic was rolled for.",
    )
    action_record = models.ForeignKey(
        "n26.ActionRecord",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="gang_tactics",
        help_text="The Develop Tactics action this tactic was rolled for, if any.",
    )
    bonus = models.BooleanField(
        default=False,
        help_text=(
            "Drawn as a bonus, from any table, outside what the gang's ranks "
            "allow. It does not count against them."
        ),
    )

    class Meta:
        verbose_name = "gang tactic"
        verbose_name_plural = "gang tactics"
        ordering = ["created"]
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "pickable"],
                condition=Q(archived=False),
                name="gang_tactic_held_once",
            )
        ]

    def __str__(self):
        return str(self.pickable)


class GangTacticNotes(Base):
    """Notes belong to the gang and library tactic, so regaining a card restores them."""

    objects: ModelObjects[Self]
    revision = cast(int, models.PositiveIntegerField(default=0))
    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="tactic_notes"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    gang_id: ULID
    pickable = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        related_name="gang_tactic_notes",
        help_text="The tactic these notes are about.",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    pickable_id: ULID
    notes = models.TextField(blank=True, default="")

    class Meta:
        verbose_name = "gang tactic notes"
        verbose_name_plural = "gang tactic notes"
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "pickable"], name="gang_tactic_notes_once"
            )
        ]

    def __str__(self):
        return f"Notes on {self.pickable}"
