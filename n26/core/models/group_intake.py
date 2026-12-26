"""Durable receipts for an operation that recruited multiple members."""

from django.db import models

from n26.core.models.abstract import Base


class GroupIntake(Base):
    """A single offer may bring in its group once, including after departures."""

    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="group_intakes"
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    source = models.OneToOneField(
        "n26.Assignment", on_delete=models.CASCADE, related_name="group_intake"
    )
    group = models.ForeignKey(
        "library.FighterGroup", on_delete=models.PROTECT, related_name="intakes"
    )
    request_key = models.UUIDField()
    payload = models.JSONField()
    hire_batch = models.UUIDField()
    terms = models.JSONField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="group_intake_request_once"
            ),
        ]


class GroupMember(Base):
    """Keep each original membership and its starting kit through retirement."""

    intake = models.ForeignKey(
        GroupIntake, on_delete=models.CASCADE, related_name="members"
    )
    line = models.ForeignKey(
        "library.FighterGroupLine", on_delete=models.PROTECT, related_name="members"
    )
    ordinal = models.PositiveSmallIntegerField()
    membership = models.OneToOneField(
        "n26.Assignment", on_delete=models.CASCADE, related_name="group_member"
    )
    starting_kit = models.JSONField()

    class Meta:
        ordering = ["created", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["intake", "line", "ordinal"], name="group_member_once"
            ),
            models.CheckConstraint(
                condition=models.Q(ordinal__gte=1), name="group_member_positive_ordinal"
            ),
        ]
