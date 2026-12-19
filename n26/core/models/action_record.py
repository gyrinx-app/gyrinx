"""Durable records of fighter actions and the selections they produced.

An action assignment grants access to an action. These records are player
history, so they sit outside that assignment's cause chain and are kept when
access changes.
Library references use labels to preserve the library-to-core dependency
direction described in ``n26/AGENTS.md``.
"""

from typing import Self

from django.core.exceptions import ValidationError
from django.db import models
from ulid import ULID

from n26.core.models.abstract import Base

#: Record states that use up an allowance: it cannot back another record.
RESERVING_STATES = ["started", "completed", "applied_by_hand"]
#: Record states that leave an allowance finished, so a later rank's flow
#: no longer waits for it.
SETTLED_STATES = ["completed", "applied_by_hand"]


class ActionAllowanceQuerySet[ModelT: models.Model](models.QuerySet[ModelT]):
    def with_progression_value(self):
        """Read the original rank counter in the same query as its earned use."""
        from n26.core.models import CounterValue

        values = (
            CounterValue.objects.filter(
                assignment__miniature_root_id=models.OuterRef("fighter_id"),
                assignment__counter_id=models.OuterRef("rank_table__counter_id"),
                assignment__archived=False,
                assignment__removes=False,
            )
            .order_by()
            .values("assignment__miniature_root_id", "assignment__counter_id")
            .annotate(matches=models.Count("pk"), held=models.Min("value"))
            .filter(matches=1)
            .values("held")
        )
        return self.annotate(progression_value=models.Subquery(values))

    def eligible(self):
        """Return active earned uses whose original rank threshold, if any, is still met."""
        return (
            self.with_progression_value()
            .filter(is_active=True)
            .filter(
                ~models.Q(source_kind="rank")
                | models.Q(progression_value__gte=models.F("threshold"))
            )
        )

    def unused(self):
        """Allowances with no record holding them, free to start a flow."""
        return self.exclude(records__state__in=RESERVING_STATES)

    def unsettled(self):
        """Allowances not yet finished, including any with a started flow."""
        return self.exclude(records__state__in=SETTLED_STATES)


class ActionAllowanceManager[ModelT: models.Model](
    models.Manager[ModelT, ActionAllowanceQuerySet[ModelT]]
):
    _queryset_class = ActionAllowanceQuerySet

    def with_progression_value(self) -> ActionAllowanceQuerySet[ModelT]:
        return self.get_queryset().with_progression_value()

    def eligible(self) -> ActionAllowanceQuerySet[ModelT]:
        return self.get_queryset().eligible()

    def unused(self) -> ActionAllowanceQuerySet[ModelT]:
        return self.get_queryset().unused()

    def unsettled(self) -> ActionAllowanceQuerySet[ModelT]:
        return self.get_queryset().unsettled()


class ActionAllowance(Base):
    """One earned use of an action, tied to the model's membership."""

    class Source(models.TextChoices):
        RECRUITMENT = "recruitment", "Recruitment"
        RANK = "rank", "Rank"
        BATTLE = "battle", "Battle XP"

    action = models.ForeignKey(
        "library.Action", on_delete=models.PROTECT, related_name="allowances"
    )
    fighter = models.ForeignKey(
        "n26.Miniature", on_delete=models.CASCADE, related_name="action_allowances"
    )
    source = models.ForeignKey(
        "n26.Assignment", on_delete=models.CASCADE, related_name="action_allowances"
    )
    source_kind = models.CharField(max_length=20, choices=Source.choices)
    threshold = models.PositiveIntegerField(null=True, blank=True)
    rank_table = models.ForeignKey(
        "library.RankTable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="allowances",
    )
    granted_event = models.ForeignKey(
        "n26.LedgerEvent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="granted_allowances",
    )

    report = models.ForeignKey(
        "n26.PostBattleReport",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action_allowances",
    )
    is_active = models.BooleanField(default=True)

    objects: ActionAllowanceManager[Self]
    objects = ActionAllowanceManager()

    class Meta:
        verbose_name = "action allowance"
        verbose_name_plural = "action allowances"
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        source_kind="recruitment",
                        report__isnull=True,
                        threshold__isnull=True,
                        rank_table__isnull=True,
                    )
                    | models.Q(
                        source_kind="rank",
                        report__isnull=True,
                        threshold__isnull=False,
                        threshold__gt=0,
                        rank_table__isnull=False,
                    )
                    | models.Q(
                        source_kind="battle",
                        report__isnull=False,
                        threshold__isnull=False,
                        threshold__gt=0,
                        rank_table__isnull=True,
                    )
                ),
                name="action_allowance_source_is_whole",
            ),
            models.UniqueConstraint(
                fields=["action", "source"],
                condition=models.Q(source_kind="recruitment"),
                name="action_allowance_recruitment_once",
            ),
            models.UniqueConstraint(
                fields=["action", "source", "threshold"],
                condition=models.Q(source_kind="rank"),
                name="action_allowance_rank_once",
            ),
            models.UniqueConstraint(
                fields=["action", "fighter", "report"],
                condition=models.Q(source_kind="battle"),
                name="action_allowance_battle_once",
            ),
        ]

    def clean(self):
        super().clean()
        if self.report_id and self.fighter_id:
            membership = self.fighter.membership
            if membership is None or self.report.gang_id != membership.gang_id:
                raise ValidationError(
                    {"report": "The report must belong to this model's gang."}
                )
        if self.fighter_id and self.source_id:
            if self.fighter.membership_id != self.source_id:
                raise ValidationError(
                    {"source": "The source must be this model's recruitment."}
                )


class ActionRecord(Base):
    """One started, completed, cancelled or applied-by-hand use of an action."""

    class State(models.TextChoices):
        STARTED = "started", "Started"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        UNDONE = "undone", "Undone"
        #: The player gave the fighter the result outside Gyrinx. The earned
        #: use stays spent; nothing on the fighter changed here.
        APPLIED_BY_HAND = "applied_by_hand", "Applied by hand"

    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="action_records"
    )
    cycle = models.ForeignKey(
        "n26.CampaignCycle",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_records",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    cycle_id: ULID | None
    fighter = models.ForeignKey(
        "n26.Miniature", on_delete=models.CASCADE, related_name="action_records"
    )
    action = models.ForeignKey(
        "library.Action", on_delete=models.PROTECT, related_name="records"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    action_id: ULID
    allowance = models.ForeignKey(
        ActionAllowance,
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="records",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    allowance_id: ULID | None
    outcome = models.ForeignKey(
        "library.Outcome",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="records",
    )
    request_key = models.UUIDField()
    state = models.CharField(
        max_length=20, choices=State.choices, default=State.STARTED, db_index=True
    )
    revision = models.PositiveIntegerField(default=0)
    source_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="started_action_records",
    )
    source = models.JSONField(default=dict, blank=True)
    review = models.JSONField(default=dict, blank=True)
    terms = models.JSONField(default=dict, blank=True)
    # Applied acquisition settings survive correction and Undo of any outcome.
    recorded_ratings = models.JSONField(default=dict, blank=True)
    payment_id = models.UUIDField(null=True, blank=True, unique=True)
    started_event = models.ForeignKey(
        "n26.LedgerEvent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="started_action_records",
    )
    completed_event = models.ForeignKey(
        "n26.LedgerEvent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="completed_action_records",
    )

    class Meta:
        verbose_name = "action record"
        verbose_name_plural = "action records"
        ordering = ["created"]
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="action_record_request_once"
            ),
            models.UniqueConstraint(
                fields=["allowance"],
                condition=models.Q(state__in=RESERVING_STATES),
                name="action_record_reserves_allowance_once",
            ),
        ]

    @property
    def recorded_outcome(self):
        if self.completed_event_id and isinstance(self.review.get("target"), list):
            return self.completed_event.note or str(self.outcome or "")
        return str(self.outcome or "")

    @property
    def recorded_name(self):
        if self.completed_event_id:
            return (
                self.review.get("action_name")
                or self.source.get("name")
                or str(self.action)
            )
        return str(self.action)

    def clean(self):
        super().clean()
        if self.fighter_id and self.gang_id:
            membership = self.fighter.membership
            if membership is None or membership.gang_id != self.gang_id:
                raise ValidationError(
                    {"fighter": "This model belongs to another gang."}
                )
        if self.allowance_id:
            errors = {}
            if self.allowance.fighter_id != self.fighter_id:  # ty: ignore[missing-union-attribute]  # allowance_id is set, so the allowance row is present
                errors["allowance"] = "This allowance belongs to another model."
            elif self.allowance.action_id != self.action_id:  # ty: ignore[missing-union-attribute]  # allowance_id is set, so the allowance row is present
                errors["allowance"] = "This allowance belongs to another action."
            if errors:
                raise ValidationError(errors)


class SlotSelection(Base):
    """The slot and exact picks recorded for an action, with an optional item."""

    action_record = models.OneToOneField(
        ActionRecord, on_delete=models.CASCADE, related_name="slot_selection"
    )
    item_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_item_selections",
    )
    slot_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_slot_selections",
    )
    previous_pick = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_previous_picks",
    )
    intended_pick = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="intended_slot_selections",
    )
    new_pick = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_new_picks",
    )


class AdvancementSelection(Base):
    """The recorded roll and exact assignments for one advancement."""

    action_record = models.OneToOneField(
        ActionRecord, on_delete=models.CASCADE, related_name="advancement_selection"
    )
    promotion = models.ForeignKey(
        "library.AdvancementPromotion",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="selections",
    )
    promotion_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_promotions",
    )
    slot_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_advancement_slots",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    slot_assignment_id: ULID | None
    roll_event = models.ForeignKey(
        "n26.LedgerEvent",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="advancement_selections",
    )
    intended_pick = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="intended_action_advancements",
    )
    pick_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_advancement_picks",
    )


class SkillSelection(Base):
    """The mode, access, set and selected skill or power for an advancement."""

    class Mode(models.TextChoices):
        SELECT = "select", "Select"
        RANDOM = "random", "Random"

    class Access(models.TextChoices):
        PRIMARY = "primary", "Primary"
        SECONDARY = "secondary", "Secondary"
        ANY = "any", "Any"

    action_record = models.OneToOneField(
        ActionRecord, on_delete=models.CASCADE, related_name="skill_selection"
    )
    mode = models.CharField(max_length=20, choices=Mode.choices)
    access = models.CharField(max_length=20, choices=Access.choices)
    skill_set = models.ForeignKey(
        "library.Category",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action_skill_selections",
    )
    selected_skill = models.ForeignKey(
        "library.Skill",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action_skill_results",
    )
    selected_power = models.ForeignKey(
        "library.Power",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action_power_results",
    )
    skill_assignment = models.ForeignKey(
        "n26.Assignment",
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="action_skill_assignments",
    )
    random_attempts = models.JSONField(default=list, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(selected_skill__isnull=True)
                | models.Q(selected_power__isnull=True),
                name="advancement_selects_one_skill_or_power",
            ),
        ]

    @property
    def selected(self):
        return self.selected_skill or self.selected_power

    @selected.setter
    def selected(self, value):
        self.selected_skill = (
            value if value is not None and value._meta.model_name == "skill" else None
        )
        self.selected_power = (
            value if value is not None and value._meta.model_name == "power" else None
        )


class WeaponProfileChange(Base):
    """An owned profile contribution. Clones retain permanent values without source action history."""

    cloned_acquired_at = models.DateTimeField(null=True, blank=True)
    record = models.ForeignKey(
        ActionRecord,
        on_delete=models.CASCADE,
        related_name="profile_changes",
        null=True,
    )
    assignment = models.ForeignKey(
        "n26.Assignment", on_delete=models.CASCADE, related_name="profile_changes"
    )
    expires_with = models.ForeignKey(
        "n26.CampaignCycle", on_delete=models.CASCADE, null=True
    )
    stat = models.ForeignKey("library.Stat", on_delete=models.PROTECT, null=True)
    mode = models.CharField(max_length=20, blank=True)
    amount = models.IntegerField(default=0)
    trait = models.ForeignKey("library.Trait", on_delete=models.PROTECT, null=True)
    source = models.CharField(max_length=200)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(stat__isnull=False, trait__isnull=True)
                    | models.Q(stat__isnull=True, trait__isnull=False)
                ),
                name="weapon_change_one_effect",
            )
        ]
