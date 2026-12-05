from typing import TYPE_CHECKING, ClassVar, Self

from django.db import models

from gyrinx.models import Base

if TYPE_CHECKING:
    from n26.core.models.typed_manager import ModelObjects


class WebhookRequest(Base):
    if TYPE_CHECKING:
        objects: ClassVar[ModelObjects[Self]]

    source = models.CharField(max_length=150, blank=False, null=False)
    event = models.CharField(max_length=150, blank=True, null=False)
    payload = models.JSONField()
    signature = models.CharField(max_length=150, blank=True)

    class Meta:
        verbose_name = "webhook request"
        verbose_name_plural = "webhook requests"
        ordering = ["-created"]

    def __str__(self):
        return f"{self.source} - {self.event}"
