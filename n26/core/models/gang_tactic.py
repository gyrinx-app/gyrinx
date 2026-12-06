"""A held or discarded Gang Tactic, its library table, roll and contributing fighter."""

from typing import Self

from django.db import models
from django.db.models import Q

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
