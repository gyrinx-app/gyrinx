"""A confirmed model option or skill selection and its original input."""

from typing import TYPE_CHECKING, ClassVar, Self

from django.db import models

from n26.core.models.abstract import Base

if TYPE_CHECKING:
    from n26.core.models.typed_manager import ModelObjects


class ModelChoiceReceipt(Base):
    if TYPE_CHECKING:
        objects: ClassVar[ModelObjects[Self]]

    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="model_choice_receipts"
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    request_key = models.UUIDField(editable=False)
    payload = models.JSONField()
    result = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="model_choice_request_once"
            )
        ]
