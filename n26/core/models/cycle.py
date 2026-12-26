"""Saved campaign cycles, immutable plans and committed transition deliveries.

Plan steps are immutable structured data. Saved cycles have independent identities
and order, so replacing a plan or editing dates cannot recreate linked history.
"""

from typing import Literal

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse
from ulid import ULID

from n26.core.models.abstract import Archived, Base, Owned


class CampaignScheduleTemplate(Base, Owned):
    """A reusable phase and schedule definition copied into a campaign."""

    name = models.CharField(max_length=200)
    system_key = models.SlugField(max_length=100, blank=True, default="")
    definition = models.JSONField(default=dict)

    class Meta:
        ordering = ["name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["system_key"],
                condition=~models.Q(system_key=""),
                name="cycle_template_system_key_once",
            ),
            models.CheckConstraint(
                condition=models.Q(system_key="") | models.Q(owner__isnull=True),
                name="cycle_system_template_has_no_owner",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        from n26.core.cycle_data import template_from_data
        from n26.core.schedule import ScheduleError

        try:
            template_from_data(self.name, self.definition)
        except ScheduleError as exc:
            raise ValidationError({"definition": str(exc)}) from exc


class CampaignPhase(Base, Archived):
    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_phases"
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    effects = models.TextField(blank=True, default="")
    rewards = models.JSONField(default=dict)

    class Meta:
        ordering = ["created", "id"]

    def __str__(self):
        return self.name


class CampaignPhaseOccurrence(Base, Archived):
    """One ordered phase block in a campaign's concrete timeline."""

    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_phase_occurrences"
    )
    phase = models.ForeignKey(
        CampaignPhase, on_delete=models.RESTRICT, related_name="occurrences"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    phase_id: ULID
    position = models.PositiveIntegerField()
    continues_pattern = models.BooleanField(default=False)

    class Meta:
        ordering = ["position", "created", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "position"],
                condition=models.Q(archived=False),
                name="phase_occurrence_position_once",
            ),
            models.CheckConstraint(
                condition=models.Q(position__gt=0),
                name="phase_occurrence_positive",
            ),
        ]

    def clean(self):
        super().clean()
        if self.phase_id and self.phase.campaign_id != self.campaign_id:
            raise ValidationError({"phase": "Select a phase from this campaign."})


class CampaignPlan(Base):
    class Mode(models.TextChoices):
        FIXED = "fixed", "Fixed"
        REPEATING = "repeating", "Repeating"

    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_plans"
    )
    # The schedule plan accepts only these two stored values.
    mode: Literal["fixed", "repeating"]
    mode = models.CharField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored mode
        max_length=12, choices=Mode.choices
    )
    starts_after_order = models.PositiveIntegerField(default=0)
    start_position = models.PositiveIntegerField(default=0)
    steps = models.JSONField(default=list)

    class Meta:
        ordering = ["created", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(mode__in=["fixed", "repeating"]),
                name="cycle_plan_mode_known",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("A saved plan revision cannot be edited.")
        return super().save(*args, **kwargs)


class CampaignCycle(Base, Archived):
    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycles"
    )
    phase = models.ForeignKey(
        CampaignPhase, on_delete=models.RESTRICT, related_name="cycles"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    phase_id: ULID
    phase_occurrence = models.ForeignKey(
        CampaignPhaseOccurrence,
        on_delete=models.RESTRICT,
        related_name="cycles",
        null=True,
        blank=True,
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    phase_occurrence_id: ULID | None
    order = models.PositiveIntegerField()
    custom_name = models.CharField(max_length=200, blank=True, default="")
    starts_on = models.DateField(null=True, blank=True)
    ends_on = models.DateField(null=True, blank=True)
    description = models.TextField(blank=True, default="")
    effects = models.TextField(blank=True, default="")
    customized_fields = models.JSONField(default=list, blank=True)
    source_plan = models.ForeignKey(
        CampaignPlan,
        on_delete=models.RESTRICT,
        related_name="saved_cycles",
        null=True,
        blank=True,
    )
    source_position = models.PositiveIntegerField(null=True, blank=True)
    source_step = models.CharField(max_length=26, blank=True, default="")
    repetition = models.PositiveIntegerField(default=0)
    step_position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "order"],
                condition=models.Q(archived=False),
                name="cycle_campaign_order_once",
            ),
            models.UniqueConstraint(
                fields=["source_plan", "source_position"], name="cycle_source_once"
            ),
            models.CheckConstraint(
                condition=models.Q(order__gt=0), name="cycle_order_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    source_plan__isnull=True, source_position__isnull=True
                )
                | models.Q(source_plan__isnull=False, source_position__isnull=False),
                name="cycle_source_complete",
            ),
            models.CheckConstraint(
                condition=models.Q(starts_on__isnull=True)
                | models.Q(ends_on__isnull=True)
                | models.Q(ends_on__gte=models.F("starts_on")),
                name="cycle_date_range_valid",
            ),
        ]

    @property
    def name(self):
        return self.custom_name or f"Cycle {self.order}"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("n26-campaign-cycle", args=[self.campaign_id, self.pk])

    def clean(self):
        super().clean()
        errors = {}
        if self.phase_id and self.phase.campaign_id != self.campaign_id:
            errors["phase"] = "Select a phase from this campaign."
        if self.source_plan_id and self.source_plan.campaign_id != self.campaign_id:  # ty: ignore[missing-union-attribute]  # source_plan_id is set, so the plan row is present
            errors["source_plan"] = "Select a plan from this campaign."
        if (self.source_plan_id is None) != (self.source_position is None):
            errors["source_plan"] = "Select both a source plan and source position."
        if self.phase_occurrence_id:
            occurrence = self.phase_occurrence
            if occurrence.campaign_id != self.campaign_id:  # ty: ignore[missing-union-attribute]  # phase_occurrence_id is set, so the block row is present
                errors["phase_occurrence"] = "Select a phase block from this campaign."
            elif occurrence.phase_id != self.phase_id:  # ty: ignore[missing-union-attribute]  # phase_occurrence_id is set, so the block row is present
                errors["phase_occurrence"] = "Select a block for this cycle's phase."
        if errors:
            raise ValidationError(errors)


class CampaignSchedule(Base):
    campaign = models.OneToOneField(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_schedule"
    )
    current_cycle = models.ForeignKey(
        CampaignCycle,
        on_delete=models.RESTRICT,
        related_name="current_in",
        null=True,
        blank=True,
    )
    active_plan = models.ForeignKey(
        CampaignPlan, on_delete=models.RESTRICT, related_name="active_in"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    active_plan_id: ULID
    continuation_occurrence = models.ForeignKey(
        CampaignPhaseOccurrence,
        on_delete=models.RESTRICT,
        related_name="+",
        null=True,
        blank=True,
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    continuation_occurrence_id: ULID | None
    next_position = models.PositiveIntegerField(default=0)
    revision = models.PositiveIntegerField(default=0)
    date_settings = models.JSONField(default=dict)
    number_cycles_by_phase = models.BooleanField(default=False)

    def clean(self):
        super().clean()
        errors = {}
        if (
            self.continuation_occurrence_id
            and self.continuation_occurrence.campaign_id != self.campaign_id  # ty: ignore[missing-union-attribute]  # continuation_occurrence_id is set, so the block row is present
        ):
            errors["continuation_occurrence"] = (
                "Select a phase block from this campaign."
            )
        if self.current_cycle_id and self.current_cycle.campaign_id != self.campaign_id:  # ty: ignore[missing-union-attribute]  # current_cycle_id is set, so the cycle row is present
            errors["current_cycle"] = "Select a cycle from this campaign."
        if self.active_plan_id and self.active_plan.campaign_id != self.campaign_id:
            errors["active_plan"] = "Select a plan from this campaign."
        if errors:
            raise ValidationError(errors)


class CampaignCycleCommand(Base):
    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_commands"
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    request_key = models.UUIDField()
    kind = models.CharField(max_length=32)
    inputs = models.JSONField(default=dict)
    result = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["campaign", "request_key"], name="cycle_command_once"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("A saved cycle command cannot be edited.")
        return super().save(*args, **kwargs)


class CampaignCycleTransition(Base):
    class Kind(models.TextChoices):
        STARTED = "started", "Cycle started"
        ADVANCED = "advanced", "Cycle advanced"
        PHASE_CHANGED = "phase_changed", "Phase changed"
        FINISHED = "finished", "Campaign finished"

    campaign = models.ForeignKey(
        "n26.Campaign", on_delete=models.CASCADE, related_name="cycle_transitions"
    )
    command = models.OneToOneField(
        CampaignCycleCommand,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="transition",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    previous_cycle = models.ForeignKey(
        CampaignCycle,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="ending_transitions",
    )
    current_cycle = models.ForeignKey(
        CampaignCycle, on_delete=models.RESTRICT, related_name="starting_transitions"
    )
    previous_phase = models.ForeignKey(
        CampaignPhase,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="leaving_transitions",
    )
    current_phase = models.ForeignKey(
        CampaignPhase, on_delete=models.RESTRICT, related_name="entering_transitions"
    )
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    phase_occurrence = models.ForeignKey(
        CampaignPhaseOccurrence, on_delete=models.RESTRICT, null=True, related_name="+"
    )
    occurred_at = models.DateTimeField()
    receipt = models.JSONField(default=dict)

    class Meta:
        ordering = ["occurred_at", "id"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=["started", "advanced", "phase_changed", "finished"]
                ),
                name="cycle_transition_kind_known",
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("A committed cycle transition cannot be edited.")
        return super().save(*args, **kwargs)


class CampaignCycleDelivery(Base):
    transition = models.ForeignKey(
        CampaignCycleTransition, on_delete=models.CASCADE, related_name="deliveries"
    )
    recipient = models.ForeignKey(
        "auth.User", on_delete=models.CASCADE, related_name="+"
    )
    subject = models.CharField(max_length=255)
    content = models.TextField(blank=True, default="")
    notification_id = models.UUIDField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["transition", "recipient"], name="cycle_delivery_once"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    notification_id__isnull=True, delivered_at__isnull=True
                )
                | models.Q(notification_id__isnull=False, delivered_at__isnull=False),
                name="cycle_delivery_result_complete",
            ),
        ]
        indexes = [
            models.Index(
                fields=["created"],
                condition=models.Q(delivered_at__isnull=True),
                name="cycle_delivery_pending_idx",
            ),
        ]


class PhaseCreditReceipt(Base):
    """One gang's settlement of the award recorded at phase entry."""

    entry = models.ForeignKey(CampaignCycleTransition, on_delete=models.CASCADE)
    gang = models.ForeignKey("n26.Gang", on_delete=models.CASCADE)
    actor = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    payment = models.OneToOneField("n26.LedgerEvent", on_delete=models.RESTRICT)
    method = models.CharField(max_length=12)
    note = models.CharField(max_length=255, blank=True)
    rolls = models.JSONField(default=list)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["entry", "gang"], name="phase_credit_once")
        ]


class CycleIncomeReceipt(Base):
    cycle = models.ForeignKey(CampaignCycle, on_delete=models.RESTRICT)
    gang = models.ForeignKey("n26.Gang", on_delete=models.CASCADE)
    actor = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    amount = models.IntegerField()
    sources = models.JSONField(default=list)
    payment = models.OneToOneField(
        "n26.LedgerEvent", null=True, on_delete=models.RESTRICT
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["cycle", "gang"], name="cycle_income_once")
        ]


class CycleDecision(Base):
    """One before-action opportunity per grant, fighter and ended cycle."""

    gang = models.ForeignKey("n26.Gang", on_delete=models.CASCADE)
    cycle = models.ForeignKey(CampaignCycle, on_delete=models.RESTRICT)
    actor = models.ForeignKey("auth.User", null=True, on_delete=models.SET_NULL)
    source = models.ForeignKey("n26.Assignment", on_delete=models.CASCADE)
    action = models.ForeignKey("library.Action", on_delete=models.PROTECT)
    fighter = models.ForeignKey("n26.Miniature", on_delete=models.CASCADE)
    request_key = models.UUIDField()
    revision = models.TextField()
    definition = models.JSONField()
    result = models.JSONField()
    batch = models.UUIDField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["cycle", "gang", "source", "action", "fighter"],
                name="cycle_decision_once",
            ),
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="cycle_decision_replay"
            ),
        ]
