"""A saved campaign-table command and the result a retry must repeat."""

from typing import Self

from django.db import models

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Base


class TableCommandReceipt(Base):
    """One accepted table command for one campaign.

    The receipt is written in the same transaction as the change. A retry
    with the same key returns this result instead of applying the change again.
    """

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
