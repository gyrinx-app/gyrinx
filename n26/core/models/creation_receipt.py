"""Keep one terminal result per attempt to found or copy a gang or model."""

from django.db import models

from n26.core.models.abstract import Base


class CreationReceipt(Base):
    # The result gang does not exist yet when competing requests claim the key.
    request_key = models.UUIDField(unique=True, editable=False)
    fingerprint = models.CharField(max_length=64, editable=False)
    # Deleting the copy must not make a retry create another one.
    gang_key = models.CharField(max_length=26, blank=True)
    miniature_key = models.CharField(max_length=26, blank=True)
    written = models.JSONField(default=list)
    errors = models.JSONField(default=dict)
