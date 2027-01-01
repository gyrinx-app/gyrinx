"""Private working reports and immutable receipts for one gang's battle results."""

from typing import TYPE_CHECKING, Literal, NotRequired, TypedDict
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from ulid import ULID

from n26.core.models.abstract import Base

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

    from n26.core.models.ledger import LedgerEvent


class PostBattleEffectDraft(TypedDict):
    """One result slot on a model in the editor draft."""

    id: str
    slot: str
    pick: str
    choices: dict[str, list[str]]


class PostBattleModelDraft(TypedDict):
    """One model's fields as the editor posts them, before gameplay checks."""

    id: str
    participated: bool
    xp: str
    status: str
    equipment: str
    effects: list[PostBattleEffectDraft]
    counters: dict[str, str]
    note: str


class PostBattleCreditLine(TypedDict):
    """One credits line as entered. Amount stays text until gameplay checks."""

    id: str
    amount: str
    reason: str


class PostBattleDraft(TypedDict):
    """Schema 2 document the post-battle editor posts, stores and reads back.

    ``bulk_undo`` is an editor control, not part of the stored report.
    ``change_draft`` drops it before saving.
    """

    schema: Literal[2]
    credit_lines: list[PostBattleCreditLine]
    gang_counters: dict[str, str]
    participation_confirmed: bool
    models: list[PostBattleModelDraft]
    gang_actions: NotRequired[dict]
    delegation: NotRequired[dict[str, str]]
    bulk_undo: NotRequired[object]


class PostBattleCommandInputs(TypedDict):
    """The posted command a retry must repeat exactly."""

    generation: str
    revision: int
    submission_key: str
    review: str
    intent: str
    payload: PostBattleDraft


class PostBattleCommandResult(TypedDict):
    """The acknowledgement stored for a command and returned to the editor."""

    generation: str
    revision: int
    payload: PostBattleDraft
    sequence: int | None


class PostBattleReport(Base):
    class State(models.TextChoices):
        DRAFT = "draft", "Draft"
        APPLIED = "applied", "Applied"

    gang = models.ForeignKey(
        "n26.Gang", on_delete=models.CASCADE, related_name="post_battle_reports"
    )
    battle = models.ForeignKey(
        "n26.Battle",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="reports",
    )
    creator = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    last_editor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    date = models.DateField(default=timezone.localdate)
    reference = models.CharField(max_length=200, blank=True)
    request_key = models.UUIDField()
    state = models.CharField(max_length=12, choices=State.choices, default=State.DRAFT)
    # Not PostBattleDraft: a correction copies gameplay inputs, which can
    # hold integers. The posted editor document is PostBattleDraft.
    draft = models.JSONField(default=dict, blank=True)
    # The draft is editable. Its grants, roles and occurrence IDs are set
    # by the server when the report opens and survive every correction.
    gang_action_terms = models.JSONField(null=True, blank=True)
    generation = models.UUIDField(default=uuid4)
    draft_revision: int
    draft_revision = models.PositiveIntegerField(default=0)  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored int
    latest_sequence: int
    latest_sequence = models.PositiveIntegerField(default=0)  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored int

    class Meta:
        ordering = ["-modified", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["gang", "battle"],
                condition=models.Q(battle__isnull=False),
                name="post_battle_once_per_gang",
            ),
            models.UniqueConstraint(
                fields=["gang", "request_key"], name="post_battle_start_once"
            ),
            models.CheckConstraint(
                condition=models.Q(state__in=["draft", "applied"]),
                name="post_battle_state_known",
            ),
        ]

    def __str__(self):
        return self.reference or f"Post-battle report on {self.date}"


class PostBattleRevision(Base):
    """An application and its frozen names, effects and actual ledger movements."""

    report = models.ForeignKey(
        PostBattleReport, on_delete=models.CASCADE, related_name="revisions"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    report_id: ULID
    sequence: int
    sequence = models.PositiveIntegerField()  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored int
    submission_key = models.UUIDField(unique=True)
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    actor_id: int | None
    ledger_events: RelatedManager[LedgerEvent]
    batch = models.UUIDField(default=uuid4, unique=True)
    inputs = models.JSONField(default=dict)
    receipt = models.JSONField(default=dict)

    class Meta:
        ordering = ["-sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["report", "sequence"], name="post_battle_sequence_once"
            ),
            models.CheckConstraint(
                condition=models.Q(sequence__gt=0), name="post_battle_sequence_positive"
            ),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("An applied post-battle receipt cannot be edited.")
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Post-battle revision {self.sequence}"


class PostBattleCommandReceipt(Base):
    """A command's input and acknowledged draft, retained across later edits."""

    report = models.ForeignKey(
        PostBattleReport, on_delete=models.CASCADE, related_name="command_receipts"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    report_id: ULID
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    actor_id: int | None
    request_key = models.UUIDField(unique=True)
    inputs: PostBattleCommandInputs
    inputs = models.JSONField()  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored command
    result: PostBattleCommandResult
    result = models.JSONField()  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored acknowledgement


class DeferredGangAction(Base):
    """One before-action obligation from a particular report occurrence."""

    class State(models.TextChoices):
        PENDING = "pending", "Pending"
        CANCELLED = "cancelled", "Cancelled by correction"
        RESOLVED = "resolved", "Resolved"

    report = models.ForeignKey(
        PostBattleReport, on_delete=models.CASCADE, related_name="obligations"
    )
    occurrence = models.UUIDField()
    origin = models.ForeignKey(
        PostBattleRevision, on_delete=models.CASCADE, related_name="+"
    )
    cycle = models.ForeignKey(
        "n26.CampaignCycle", on_delete=models.RESTRICT, related_name="+", null=True
    )
    source = models.ForeignKey(
        "n26.Assignment", on_delete=models.CASCADE, related_name="+"
    )
    action = models.ForeignKey(
        "library.Action", on_delete=models.PROTECT, related_name="+"
    )
    definition = models.JSONField()
    state = models.CharField(
        max_length=10, choices=State.choices, default=State.PENDING
    )
    request_key = models.UUIDField(null=True, unique=True)
    actor = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    batch = models.UUIDField(null=True)
    result = models.JSONField(default=dict)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["report", "occurrence"], name="report_obligation_once"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        state="resolved", request_key__isnull=False, batch__isnull=False
                    )
                    | models.Q(
                        state__in=["pending", "cancelled"],
                        request_key__isnull=True,
                        batch__isnull=True,
                    )
                ),
                name="report_obligation_has_resolution",
            ),
        ]
        indexes = [
            models.Index(fields=["cycle", "state"], name="due_report_obligations")
        ]
