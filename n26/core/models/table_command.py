from typing import Self

from django.db import models

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Base


class TableCommandReceipt(Base):
    objects: ModelObjects[Self]

    campaign = models.ForeignKey(
        "n26.Campaign",
        on_delete=models.CASCADE,
        related_name="table_command_receipts",
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    request_key = models.UUIDField(editable=False)
    command = models.CharField(max_length=16)
    payload = models.JSONField()
    result = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "request_key"],
                name="table_command_request_once",
            )
        ]
