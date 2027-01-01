"""Accepted Alliance terms and the decisions attached to a paid pick."""

from django.db import models

from n26.core.models.abstract import Base


class AllianceAgreement(Base):
    class End(models.TextChoices):
        VOLUNTARY = "voluntary", "Broken by the gang"
        LOSS = "loss", "Last delegate left"
        ASSET = "asset", "Appointed territory lost"
        EXPIRED = "expired", "Campaign ended"
        LEFT = "left", "Left the campaign"

    membership = models.ForeignKey(
        "n26.CampaignMembership", on_delete=models.CASCADE, related_name="agreements"
    )
    source = models.OneToOneField(
        "n26.Assignment", on_delete=models.CASCADE, related_name="agreement"
    )
    offer = models.ForeignKey("library.AllianceOffer", on_delete=models.PROTECT)
    terms = models.ForeignKey("library.AllianceTerms", on_delete=models.PROTECT)
    snapshot = models.JSONField()
    ended = models.CharField(max_length=16, choices=End.choices, blank=True)
    end_batch = models.UUIDField(null=True)
    appointment = models.ForeignKey(
        "n26.CampaignAsset",
        on_delete=models.SET_NULL,
        null=True,
        related_name="appointments",
    )
    ownership_revision = models.PositiveIntegerField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["membership"],
                condition=models.Q(ended=""),
                name="one_open_agreement",
            ),
        ]


class AllianceFinalCycle(Base):
    """Entitlements earned at Finish outlive the active agreement."""

    agreement = models.OneToOneField(
        AllianceAgreement, on_delete=models.CASCADE, related_name="final_cycle"
    )
    cycle = models.ForeignKey("n26.CampaignCycle", on_delete=models.RESTRICT)
    tithe_fighters = models.JSONField(default=list)


class AlliancePermission(Base):
    """One permission survives leaving and rejoining the same campaign."""

    previous = models.OneToOneField(
        AllianceAgreement, on_delete=models.CASCADE, related_name="permission"
    )
    granted_by = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    used_by = models.OneToOneField(
        AllianceAgreement, on_delete=models.RESTRICT, null=True, related_name="+"
    )


class AllianceCommand(Base):
    gang = models.ForeignKey("n26.Gang", on_delete=models.CASCADE)
    actor = models.ForeignKey("auth.User", on_delete=models.SET_NULL, null=True)
    agreement = models.ForeignKey(AllianceAgreement, on_delete=models.CASCADE)
    request_key = models.UUIDField()
    batch = models.UUIDField()
    payload = models.JSONField()
    result = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="alliance_request_once"
            )
        ]


class AllianceInjury(Base):
    """One occurrence, including the original fighter and any successor."""

    agreement = models.ForeignKey(
        AllianceAgreement, on_delete=models.CASCADE, related_name="injuries"
    )
    fighter = models.ForeignKey(
        "n26.Miniature", on_delete=models.CASCADE, related_name="alliance_injuries"
    )
    successor = models.OneToOneField(
        "n26.Miniature",
        on_delete=models.SET_NULL,
        null=True,
        related_name="replacement_for",
    )
    injury = models.ForeignKey(
        "n26.Assignment", on_delete=models.CASCADE, related_name="+"
    )
    command = models.OneToOneField(
        AllianceCommand, on_delete=models.CASCADE, null=True, related_name="injury"
    )
    occurrence = models.UUIDField(null=True)
    batch = models.UUIDField()
    decision = models.CharField(max_length=8, blank=True)
    previous_status = models.CharField(max_length=12)
    status_revision = models.PositiveIntegerField()
    reversed_by = models.UUIDField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["agreement"],
                condition=models.Q(
                    reversed_by=None, decision__in=["accept", "decline"]
                ),
                name="first_delegation_election",
            ),
            models.UniqueConstraint(
                fields=["agreement", "occurrence"],
                condition=models.Q(reversed_by=None),
                name="active_delegation_injury",
            ),
        ]
