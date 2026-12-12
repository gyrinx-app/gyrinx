"""Durable battle-save receipts shared by HTML and JSON adapters."""

from typing import Self

from django.core.exceptions import ValidationError
from django.db import models
from ulid import ULID

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Base


class BattleCommand(Base):
    objects: ModelObjects[Self]

    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="battle_commands"
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    actor_id: int | None
    battle = models.ForeignKey(
        "n26.Battle", on_delete=models.RESTRICT, related_name="commands"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    battle_id: ULID
    request_key = models.UUIDField()
    kind = models.CharField(max_length=10)
    inputs = models.JSONField(default=dict)
    revision = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "request_key"], name="battle_command_once"
            )
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("A saved battle command cannot be edited.")
        return super().save(*args, **kwargs)
