"""Actions for fighters and gangs, and rank tables for fighters."""

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from ulid import ULID

from gyrinx.typed_manager import ModelObjects
from n26.core.constraints import exactly_one_of
from n26.core.status import Status
from n26.library.models.assignable import (
    Assignable,
    Family,
    UsableBy,
    exclusive_has_no_trade_points,
)
from n26.library.models.base import Content

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class RankTable(Content, Assignable):
    """A counter progression schedule assigned to a fighter."""

    family = Family.MODEL
    initial_title = models.CharField(
        max_length=100,
        blank=True,
        help_text="Title shown before the first rank threshold, if any.",
    )
    counter = models.ForeignKey(
        "library.Counter", on_delete=models.PROTECT, related_name="rank_tables"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    counter_id: ULID
    # Django creates this from RankThreshold.rank_table. Nothing is assigned here.
    thresholds: ModelObjects[RankThreshold]

    class Meta:
        verbose_name = "rank table"
        verbose_name_plural = "rank tables"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack",
                Lower("name"),
                Lower("qualifier"),
                name="rank_table_unique_per_pack",
            ),
            exclusive_has_no_trade_points("rank_table"),
        ]

    def __str__(self):
        return self.name


class RankThreshold(Content):
    """One positive counter threshold in a rank table."""

    rank_table = models.ForeignKey(
        RankTable, on_delete=models.CASCADE, related_name="thresholds"
    )
    threshold = models.PositiveIntegerField(
        help_text="Counter value at which this action use is earned."
    )
    title = models.CharField(
        max_length=100,
        blank=True,
        help_text="Title shown from this threshold until the next one, if any.",
    )

    class Meta:
        ordering = ["rank_table", "threshold"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(threshold__gt=0), name="rank_threshold_positive"
            ),
            models.UniqueConstraint(
                "rank_table", "threshold", name="rank_threshold_unique_per_table"
            ),
        ]

    def __str__(self):
        return f"{self.rank_table}: {self.threshold}"


class RecruitmentAllowanceRule(Content):
    """Earn one use of an action when recruitment completes."""

    family = Family.FOUNDATION

    quantity = models.PositiveSmallIntegerField(default=1, editable=False)

    class Meta:
        verbose_name = "recruitment allowance rule"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity=1),
                name="recruitment_allowance_quantity_one",
            )
        ]


class RankAllowanceRule(Content):
    """Earn uses when an increase crosses thresholds in the effective rank table."""

    family = Family.FOUNDATION

    counter = models.ForeignKey(
        "library.Counter", on_delete=models.PROTECT, related_name="rank_allowance_rules"
    )

    class Meta:
        verbose_name = "rank allowance rule"


class BattleAllowanceRule(Content):
    """Earn one use when a model receives enough XP in one post-battle report."""

    family = Family.FOUNDATION
    minimum_xp = models.PositiveIntegerField(
        default=5,
        help_text="The total XP award needed in one battle to earn one use.",
    )

    class Meta:
        verbose_name = "battle allowance rule"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(minimum_xp__gt=0),
                name="battle_allowance_positive_xp",
            ),
        ]


class GangActionOptions(Content):
    """When a gang resolves an action and which models it affects."""

    family = Family.FOUNDATION

    class Condition(models.TextChoices):
        ALWAYS = "always", "Always"
        WON = "won", "The gang won"
        LOST = "lost", "The gang lost"
        ENEMY_LEADER_OUT = "enemy_leader_out", "An enemy leader went Out of Action"

    class Target(models.TextChoices):
        GANG = "gang", "The gang"
        RECOVERING = "recovering", "Each fighter in Recovery"
        PARTICIPANT = "participant", "One random participating fighter outside Recovery"

    condition = models.CharField(max_length=20, choices=Condition.choices)
    participant_role_id: ULID | None
    participant_role = models.ForeignKey(
        "library.Pickable",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="At least one participant must have this recruitment role.",
    )
    target = models.CharField(max_length=20, choices=Target.choices)
    target_role_id: ULID | None
    target_role = models.ForeignKey(
        "library.Pickable",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Only affect fighters with this recruitment role.",
    )
    optional = models.BooleanField(
        default=False, help_text="Allow the player to skip each result."
    )


class Action(Content, Assignable, UsableBy):
    """A fighter takes an action or a gang resolves it during a report or cycle.

    Grant a fighter action through a fighter entry or a modifier. Grant a
    gang action through a modifier that targets the gang.
    """

    use_price: RelatedManager[ActionPriceComponent]
    # Reverse relation from ActionOutcome.action.
    outcomes: RelatedManager[ActionOutcome]

    family = Family.MODEL

    class Subject(models.TextChoices):
        FIGHTER = "fighter", "fighter"
        GANG = "gang", "gang"

    class Timing(models.TextChoices):
        RECRUITMENT = "recruitment", "recruitment"
        POST_CYCLE = "post_cycle", "after a cycle"
        WRAP_UP = "wrap_up", "battle wrap-up"
        REWARDS = "rewards", "battle rewards"
        BEFORE_POST_CYCLE_ACTIONS = (
            "before_post_cycle_actions",
            "before post-cycle actions",
        )

    subject = models.CharField(
        max_length=20,
        choices=Subject,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        default=Subject.FIGHTER,
    )
    timing = models.CharField(
        max_length=25,
        choices=Timing,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
    )
    gang_options_id: object | None
    gang_options = models.OneToOneField(
        GangActionOptions,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="action",
    )
    requires_ended_cycle = models.BooleanField(
        default=False,
        help_text="Start this action from an ended cycle’s post-cycle sequence.",
    )
    allow_repeat_in_cycle = models.BooleanField(
        default=False,
        db_default=False,
        verbose_name="May repeat this action",
        help_text="Players still see a warning if the fighter takes a different action in the same cycle.",
    )
    foundation_key = models.SlugField(
        max_length=80,
        null=True,
        blank=True,
        editable=False,
        db_index=False,
        help_text="Identifies a seeded action across changes to its display name.",
    )
    # Old application versions omit this column. NULL preserves their outcome settings.
    warn_selected_fighter_action = models.BooleanField(
        default=False,
        null=True,
        blank=True,
        help_text="Warn if a fighter selected by this action also acts in the same cycle.",
    )
    cycle_fighter_limit = models.PositiveIntegerField(
        null=True,
        blank=True,
        verbose_name="Fighters per gang per cycle",
        help_text="Warn when another fighter would exceed this limit. Leave blank for no limit.",
    )
    # Django stores the related row's id beside the field. Nothing is assigned here.
    recruitment_allowance_rule_id: object | None
    rank_allowance_rule_id: object | None
    battle_allowance_rule_id: object | None
    # The annotation names the loaded row. The assignment is the field.
    recruitment_allowance_rule: RecruitmentAllowanceRule | None = models.OneToOneField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the related row
        RecruitmentAllowanceRule,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action",
    )
    rank_allowance_rule: RankAllowanceRule | None = models.OneToOneField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the related row
        RankAllowanceRule,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action",
    )
    battle_allowance_rule: BattleAllowanceRule | None = models.OneToOneField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the related row
        BattleAllowanceRule,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack",
                Lower("name"),
                Lower("qualifier"),
                name="action_unique_per_pack",
            ),
            models.UniqueConstraint(
                fields=["pack", "foundation_key"],
                name="action_foundation_unique_per_pack",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    subject="fighter",
                    timing__in=["recruitment", "post_cycle"],
                    gang_options__isnull=True,
                )
                | models.Q(
                    subject="gang",
                    timing__in=["wrap_up", "rewards", "before_post_cycle_actions"],
                    gang_options__isnull=False,
                    recruitment_allowance_rule__isnull=True,
                    rank_allowance_rule__isnull=True,
                    battle_allowance_rule__isnull=True,
                    requires_ended_cycle=False,
                    allow_repeat_in_cycle=False,
                    warn_selected_fighter_action=False,
                    cycle_fighter_limit__isnull=True,
                    price=0,
                ),
                name="action_matches_subject",
            ),
            models.CheckConstraint(
                condition=models.Q(requires_ended_cycle=False)
                | models.Q(
                    timing="post_cycle",
                    recruitment_allowance_rule__isnull=True,
                    battle_allowance_rule__isnull=True,
                    rank_allowance_rule__isnull=True,
                ),
                name="ended_cycle_action_free_of_allowances",
            ),
            models.CheckConstraint(
                condition=models.Q(allow_repeat_in_cycle=False)
                | models.Q(
                    timing="post_cycle",
                    recruitment_allowance_rule__isnull=True,
                    battle_allowance_rule__isnull=True,
                    rank_allowance_rule__isnull=True,
                ),
                name="repeat_action_free_of_allowances",
            ),
            models.CheckConstraint(
                condition=models.Q(cycle_fighter_limit__isnull=True)
                | models.Q(requires_ended_cycle=True),
                name="cycle_limit_requires_ended_cycle",
            ),
            exclusive_has_no_trade_points("action"),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        recruitment_allowance_rule__isnull=True,
                        rank_allowance_rule__isnull=True,
                    )
                    | models.Q(
                        recruitment_allowance_rule__isnull=True,
                        battle_allowance_rule__isnull=True,
                    )
                    | models.Q(
                        rank_allowance_rule__isnull=True,
                        battle_allowance_rule__isnull=True,
                    )
                ),
                name="action_at_most_one_allowance_rule",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def allowance_rule(self):
        return (
            self.recruitment_allowance_rule
            or self.rank_allowance_rule
            or self.battle_allowance_rule
        )

    @classmethod
    def validate_cycle_rules(
        cls,
        requires_ended_cycle,
        timing,
        allowance_rule,
        cycle_fighter_limit,
        warn_selected_fighter_action,
        allow_repeat_in_cycle,
    ):
        if requires_ended_cycle and (timing != cls.Timing.POST_CYCLE or allowance_rule):
            raise ValidationError(
                "An ended-cycle action needs after-cycle timing and cannot use earned allowances."
            )
        if allow_repeat_in_cycle and (
            timing != cls.Timing.POST_CYCLE or allowance_rule
        ):
            raise ValidationError(
                "Only after-cycle actions without earned allowances can allow repeat use."
            )
        if warn_selected_fighter_action and not requires_ended_cycle:
            raise ValidationError(
                "The selected fighter warning needs an ended-cycle action."
            )
        if cycle_fighter_limit is not None and not requires_ended_cycle:
            raise ValidationError("A fighter limit needs an ended-cycle action.")

    def clean(self):
        super().clean()
        self.validate_subject()
        if (
            sum(
                bool(value)
                for value in (
                    self.recruitment_allowance_rule_id,
                    self.rank_allowance_rule_id,
                    self.battle_allowance_rule_id,
                )
            )
            > 1
        ):
            raise ValidationError("An action can have only one allowance rule.")
        self.validate_cycle_rules(
            self.requires_ended_cycle,
            self.timing,
            self.allowance_rule,
            self.cycle_fighter_limit,
            self.warn_selected_fighter_action,
            self.allow_repeat_in_cycle,
        )
        if self.allowance_rule and self.pk and self.use_price.exists():
            raise ValidationError(
                "An action with an allowance rule cannot also have a use price."
            )

    def validate_subject(self):
        fighter_timing = self.timing in (
            self.Timing.RECRUITMENT,
            self.Timing.POST_CYCLE,
        )
        if self.subject == self.Subject.FIGHTER:
            if not fighter_timing or self.gang_options_id:
                raise ValidationError(
                    "Choose recruitment or post-cycle timing for a fighter action."
                )
            return
        if (
            self.subject != self.Subject.GANG
            or not self.gang_options_id
            or fighter_timing
            or self.timing not in self.Timing.values
        ):
            raise ValidationError("Choose a report or cycle event for a gang action.")
        if (
            self.allowance_rule
            or self.price
            or self.requires_ended_cycle
            or self.allow_repeat_in_cycle
            or self.warn_selected_fighter_action
            or self.cycle_fighter_limit is not None
        ):
            raise ValidationError(
                "Gang actions cannot use fighter limits, allowances or prices."
            )
        options = self.gang_options
        if options is None:
            raise ValidationError("Set the timing and target for this gang action.")
        before_actions = self.timing == self.Timing.BEFORE_POST_CYCLE_ACTIONS
        if before_actions and (
            options.condition != options.Condition.ALWAYS or options.participant_role_id
        ):
            raise ValidationError(
                "Only a report can check battle results and participants."
            )
        if before_actions != (options.target == options.Target.RECOVERING):
            raise ValidationError(
                "Choose recovering fighters for actions before post-cycle actions."
            )
        if options.target == options.Target.GANG and options.target_role_id:
            raise ValidationError(
                "Choose a fighter target before restricting the target role."
            )


class ModifyWeaponProfile(Content):
    """Apply a set of library modifiers to one equipped profile."""

    family = Family.FOUNDATION

    class Duration(models.TextChoices):
        NEXT_CYCLE = "next_cycle", "End of next cycle"
        PERMANENT = "permanent", "Permanent"

    bearer_type = models.ForeignKey("library.ProfileType", on_delete=models.PROTECT)
    section = models.ForeignKey("library.Section", on_delete=models.PROTECT)
    excluded_trait = models.ForeignKey(
        "library.Trait", on_delete=models.PROTECT, null=True, blank=True
    )
    modifiers = models.ManyToManyField("library.Modifier")
    duration = models.CharField(
        max_length=16,
        choices=Duration,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        default=Duration.NEXT_CYCLE,
    )

    def __str__(self):
        return f"Modify a profile from {self.section}"


class ChangeFittings(Content):
    """Move or buy detachable equipment for an item carried by the acting fighter."""

    family = Family.FOUNDATION
    name = models.CharField(max_length=200)
    host_category = models.ForeignKey(
        "library.Category",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Choose an equipment category, or leave blank for equipped weapons.",
    )
    fitting_category = models.ForeignKey(
        "library.Category",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Restrict eligible fittings to this category. Equipped weapons can use all compatible accessories.",
    )
    collection = models.ForeignKey(
        "library.Collection",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text="Choose a priced collection for purchases, or leave blank to use the gang stash only.",
    )
    maximum = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Warn above this number of matching fittings after changes. Leave blank for no warning.",
    )

    def clean(self):
        super().clean()
        if self.host_category_id and not self.fitting_category_id:
            raise ValidationError("Choose a fitting category for this equipment.")
        if self.collection_id and not self.collection.prices_its_entries:
            raise ValidationError("Choose a collection that offers purchases.")
        if self.maximum == 0:
            raise ValidationError("Enter a positive fitting limit or leave it blank.")

    def __str__(self):
        return self.name


class ImproveWeapon(Content):
    """Set which weapons qualify and which permanent improvements a player can choose."""

    family = Family.FOUNDATION
    name = models.CharField(max_length=200)
    rating_gain = models.PositiveIntegerField(default=0)
    include_stash = models.BooleanField(default=True)
    selectors = models.ManyToManyField("library.TargetsWeapons", blank=True)

    def __str__(self):
        return self.name


class WeaponImprovement(Content):
    rule = models.ForeignKey(
        ImproveWeapon, on_delete=models.CASCADE, related_name="improvements"
    )
    name = models.CharField(max_length=200)
    position = models.PositiveSmallIntegerField(default=0)
    modifiers = models.ManyToManyField("library.Modifier", blank=True)
    required_traits = models.ManyToManyField(
        "library.Trait", related_name="+", blank=True
    )
    excluded_traits = models.ManyToManyField(
        "library.Trait", related_name="+", blank=True
    )
    first_rank_requires = models.ForeignKey(
        "library.Trait",
        related_name="+",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
    )
    minimum_stat = models.ForeignKey(
        "library.Stat", null=True, blank=True, on_delete=models.PROTECT
    )
    minimum_value = models.IntegerField(default=0)

    class Meta:
        ordering = ["position", "pk"]

    def __str__(self):
        return self.name


class WeaponImprovementRank(Content):
    improvement = models.ForeignKey(
        WeaponImprovement, on_delete=models.CASCADE, related_name="ranks"
    )
    trait = models.ForeignKey("library.Trait", on_delete=models.PROTECT)
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["improvement", "position"], name="weapon_rank_unique_position"
            ),
            models.UniqueConstraint(
                fields=["improvement", "trait"], name="weapon_rank_unique_trait"
            ),
        ]

    def __str__(self):
        return str(self.trait)


class RollForResult(Content):
    """Roll on an action table after the player confirms any adjustments."""

    family = Family.FOUNDATION
    dice = models.CharField(max_length=4)
    adjustments = models.JSONField(default=list, blank=True)
    gang_picklist = models.ForeignKey(
        "library.Picklist",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
    )
    participant_action = models.ForeignKey(
        "library.Action",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
    )
    match_when = models.ForeignKey(
        "library.Pickable",
        null=True,
        blank=True,
        db_index=False,
        on_delete=models.PROTECT,
        related_name="+",
    )
    fixed_match = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Use a unique matching gang pick and let the player confirm its current status for this roll.",
    )
    match_slot_type = models.ForeignKey(
        "library.SlotType",
        null=True,
        blank=True,
        db_index=False,
        on_delete=models.PROTECT,
        related_name="+",
    )
    results: ModelObjects[RollResult]

    def __str__(self):
        return (
            f"Roll {self.dice.upper()} for a result"
            if self.dice
            else "Apply a fixed result"
        )


class RollResult(Content):
    """One named result, reachable through one or more roll ranges."""

    family = Family.FOUNDATION
    table = models.ForeignKey(
        RollForResult, on_delete=models.CASCADE, related_name="results"
    )
    name = models.CharField(max_length=200)

    class Verdict(models.TextChoices):
        NEUTRAL = "", "Name only"
        SUCCESS = "success", "Success"
        FAILURE = "failure", "Failure"

    verdict = models.CharField(
        max_length=7,
        choices=Verdict.choices,
        blank=True,
        default="",
        db_default="",
        help_text="Show whether the action succeeded or failed alongside the result name.",
    )
    bands = models.JSONField()
    replacement_profile = models.ForeignKey(
        "library.Profile",
        null=True,
        blank=True,
        db_index=False,
        on_delete=models.PROTECT,
        related_name="+",
    )
    replacement_rolls = models.JSONField(blank=True, null=True)

    class BoonSource(models.TextChoices):
        OWN = "own", "Choose one held by your gang"
        OPPONENT = "opponent", "Draw one at random from an opponent this cycle"

    boon_type = models.ForeignKey(
        "library.AssetType",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
    )
    boon_source = models.CharField(
        max_length=16, choices=BoonSource.choices, blank=True, null=True
    )
    boon_guidance = models.CharField(max_length=300, blank=True, null=True)

    class GangEffect(models.TextChoices):
        KEEP = "", "Keep current selection"
        SET = "set", "Set to chosen option"
        CLEAR = "clear", "Clear current selection"

    gang_effect = models.CharField(
        max_length=5, choices=GangEffect.choices, blank=True, default="", db_default=""
    )
    effects = models.OneToOneField(
        "library.ApplyChanges", on_delete=models.PROTECT, related_name="roll_result"
    )

    def __str__(self):
        return self.name


class Outcome(Content):
    """A named result an action may produce, with one typed operation."""

    # Reverse relation from FighterChoiceDetail.outcome.
    fighter_details: RelatedManager[FighterChoiceDetail]
    actions: RelatedManager[ActionOutcome]

    family = Family.FOUNDATION

    name = models.CharField(max_length=200)
    treat_model = models.OneToOneField(
        "library.TreatModel",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    change_fittings = models.OneToOneField(
        ChangeFittings,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    improve_weapon = models.OneToOneField(
        ImproveWeapon,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    modify_weapon_profile = models.OneToOneField(
        ModifyWeaponProfile,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    model_check = models.OneToOneField(
        "library.ModelCheck",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    roll_for_result = models.OneToOneField(
        RollForResult,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    record_action = models.OneToOneField(
        "library.RecordAction",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    generate_gang_tactic = models.OneToOneField(
        "library.GenerateGangTactic",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    remove_selected_effects = models.OneToOneField(
        "library.RemoveSelectedEffects",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    augment_carried_item = models.OneToOneField(
        "library.AugmentCarriedItem",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    resolve_advancement = models.OneToOneField(
        "library.ResolveAdvancement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )
    apply_changes = models.OneToOneField(
        "library.ApplyChanges",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="outcome",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="outcome_unique_per_pack"
            ),
            models.CheckConstraint(
                condition=exactly_one_of(
                    (
                        "augment_carried_item",
                        "resolve_advancement",
                        "apply_changes",
                        "treat_model",
                        "model_check",
                        "modify_weapon_profile",
                        "change_fittings",
                        "improve_weapon",
                        "generate_gang_tactic",
                        "record_action",
                        "roll_for_result",
                        "remove_selected_effects",
                    )
                ),
                name="outcome_exactly_one_operation",
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def operation(self):
        return (
            self.augment_carried_item
            or self.resolve_advancement
            or self.apply_changes
            or self.treat_model
            or self.model_check
            or self.change_fittings
            or self.improve_weapon
            or self.modify_weapon_profile
            or self.roll_for_result
            or self.record_action
            or self.generate_gang_tactic
            or self.remove_selected_effects
        )

    @property
    def chooses_fighter(self):
        return bool(
            self.treat_model_id
            or self.model_check_id
            or (
                self.remove_selected_effects_id
                and self.remove_selected_effects.other_model_type_id
            )
        )


class FighterChoiceDetail(models.Model):
    """One line beneath a fighter's profile when choosing an action recipient."""

    outcome = models.ForeignKey(
        Outcome, on_delete=models.CASCADE, related_name="fighter_details"
    )
    position = models.PositiveIntegerField()
    counter = models.ForeignKey(
        "library.Counter",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        help_text="Leave blank to show condition and lasting injuries.",
    )

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["outcome", "position"], name="fighter_detail_position_once"
            ),
            models.UniqueConstraint(
                fields=["outcome", "counter"], name="fighter_detail_counter_once"
            ),
            models.UniqueConstraint(
                fields=["outcome"],
                condition=models.Q(counter__isnull=True),
                name="fighter_detail_condition_once",
            ),
        ]

    def __str__(self):
        return (
            str(self.counter) if self.counter_id else "Condition and lasting injuries"
        )


class ActionOutcome(Content):
    """One possible outcome of an action, in display order."""

    action = models.ForeignKey(
        Action, on_delete=models.CASCADE, related_name="outcomes"
    )
    outcome = models.ForeignKey(
        Outcome, on_delete=models.PROTECT, related_name="actions"
    )
    position = models.PositiveIntegerField(default=0)

    eligibility_counter = models.ForeignKey(
        "library.Counter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="eligible_outcomes",
        help_text="Offer this outcome when the model has at least one point on this counter.",
    )
    additional_use = models.BooleanField(
        default=False,
        help_text="Allow this outcome once per cycle in addition to the model's ordinary action.",
    )

    class Meta:
        ordering = ["action", "position", "created"]
        constraints = [
            models.UniqueConstraint(
                "action", "outcome", name="action_outcome_listed_once"
            )
        ]


class ActionPriceComponent(Content):
    """One required part of the price paid to use an action."""

    class Resource(models.TextChoices):
        CREDITS = "credits", "credits"
        COUNTER = "counter", "counter"

    class Payer(models.TextChoices):
        GANG = "gang", "gang"
        FIGHTER = "fighter", "fighter"

    action = models.ForeignKey(
        Action, on_delete=models.CASCADE, related_name="use_price"
    )
    resource = models.CharField(
        max_length=20,
        choices=Resource,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
    )
    payer = models.CharField(
        max_length=20,
        choices=Payer,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
    )
    counter = models.ForeignKey(
        "library.Counter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="action_price_components",
    )
    amount = models.PositiveIntegerField()
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["action", "position", "created"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="action_price_amount_positive"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(resource="credits", payer="gang", counter__isnull=True)
                    | models.Q(resource="counter", counter__isnull=False)
                ),
                name="action_price_resource_is_complete",
            ),
        ]


class MedicalCare(Content):
    """Terms for paid critical care, including a fixed-tens lasting injury roll."""

    family = Family.FOUNDATION
    base_price = models.PositiveIntegerField()
    supply_price = models.PositiveIntegerField()
    stabilised_from = models.PositiveSmallIntegerField()
    injury_tens = models.PositiveSmallIntegerField()
    injury_slot = models.ForeignKey("library.Slot", on_delete=models.PROTECT)
    discount_counter = models.ForeignKey(
        "library.Counter", on_delete=models.PROTECT, null=True, blank=True
    )
    supplier_profile = models.ForeignKey(
        "library.Profile", on_delete=models.SET_NULL, null=True, blank=True
    )
    supply_discount = models.PositiveIntegerField(default=0)
    conflicting_actions = models.ManyToManyField("library.Action", blank=True)

    def __str__(self):
        return f"{self.injury_slot} · {self.base_price}¢ treatment, {self.supply_price}¢ per +1"

    def clean(self):
        super().clean()
        if (
            not self.supply_price
            or not 1 <= self.injury_tens <= 6
            or not 1 <= self.stabilised_from <= 6
        ):
            raise ValidationError(
                "Set a positive price for supplies and choose D6 results from 1 to 6."
            )
        if self.injury_slot_id and self.injury_slot.picklist.dice != "d66":
            raise ValidationError({"injury_slot": "Choose a D66 injury table."})


class TreatModel(Content):
    """Choose a living gang member and resolve treatment against a D6 threshold."""

    family = Family.FOUNDATION
    model_type = models.ForeignKey("library.ProfileType", on_delete=models.PROTECT)
    medical_care = models.ForeignKey(
        MedicalCare, on_delete=models.PROTECT, null=True, blank=True
    )
    profiles = models.ManyToManyField("library.Profile", blank=True)
    restrict_profiles = models.BooleanField(
        default=False,
        help_text="Only offer listed profiles. An empty list offers no targets.",
    )
    slot_type = models.ForeignKey("library.SlotType", on_delete=models.PROTECT)
    threshold = models.PositiveSmallIntegerField()
    recover_critical = models.BooleanField(
        default=False,
        help_text="A critical target goes into Recovery without rolling or healing other effects.",
    )

    def clean(self):
        super().clean()
        if self.medical_care_id and (
            self.medical_care.stabilised_from >= self.threshold  # ty: ignore[missing-union-attribute]  # medical_care_id is set, so the row is present
            or self.medical_care.injury_slot.slot_type_id  # ty: ignore[missing-union-attribute]  # medical_care_id is set, so the row is present
            != self.slot_type_id
            or self.recover_critical
        ):
            raise ValidationError(
                "For critical care, use the same injury type, set full recovery above stabilisation and turn off automatic recovery."
            )
        if not 1 <= self.threshold <= 6:
            raise ValidationError({"threshold": "Choose a number from 1 to 6."})
        if self.slot_type_id and not self.slot_type.is_lasting_effect:
            raise ValidationError({"slot_type": "Choose a lasting effect type."})


class FighterCheckResult(Content):
    """Changes made to the selected fighter on one branch of a characteristic check."""

    family = Family.FOUNDATION
    profile = models.ForeignKey(
        "library.Profile", null=True, blank=True, on_delete=models.PROTECT
    )
    effects = models.ForeignKey(
        "library.Hidden", null=True, blank=True, on_delete=models.PROTECT
    )
    clear_effect_type = models.ForeignKey(
        "library.SlotType", null=True, blank=True, on_delete=models.PROTECT
    )
    status = models.CharField(max_length=12, choices=Status.choices, blank=True)
    stash_equipment = models.BooleanField(default=False)

    def __str__(self):
        return " · ".join(
            filter(
                None,
                [
                    self.profile.name if self.profile_id else "",
                    self.effects.name if self.effects_id else "",
                    f"Clear {self.clear_effect_type}"
                    if self.clear_effect_type_id
                    else "",
                    str(Status(self.status).label) if self.status else "",
                    "Equipment to stash" if self.stash_equipment else "",
                ],
            )
        )

    def clean(self):
        super().clean()
        if self.clear_effect_type_id and not self.clear_effect_type.is_lasting_effect:
            raise ValidationError(
                {"clear_effect_type": "Choose a lasting effect type."}
            )
        if not any(
            (
                self.profile_id,
                self.effects_id,
                self.clear_effect_type_id,
                self.status,
                self.stash_equipment,
            )
        ):
            raise ValidationError("Choose at least one change for this result.")


class ModelCheck(Content):
    """Test an acting model's characteristic and apply the selected branch to another model."""

    family = Family.FOUNDATION
    model_type = models.ForeignKey("library.ProfileType", on_delete=models.PROTECT)
    subtypes = models.ManyToManyField("library.Subtype", blank=True)
    exclude_recovery = models.BooleanField(default=False)
    require_target_selection = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Ask the player to select a fighter even when only one qualifies.",
    )
    stat = models.ForeignKey("library.Stat", on_delete=models.PROTECT)
    counter = models.ForeignKey(
        "library.Counter", on_delete=models.PROTECT, null=True, blank=True
    )
    pass_amount = models.SmallIntegerField(default=0)
    fail_amount = models.SmallIntegerField(default=0)
    pass_result = models.ForeignKey(
        FighterCheckResult,
        related_name="+",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
    )
    fail_result = models.ForeignKey(
        FighterCheckResult,
        related_name="+",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
    )
    excluded_profiles = models.ManyToManyField("library.Profile", blank=True)
    cycle_injuries = models.ManyToManyField(
        "library.Pickable",
        blank=True,
        help_text="Allow critically injured or dead fighters with one of these injury results in the action's cycle.",
    )
    warn_patient_action = models.BooleanField(
        default=False, db_default=False, editable=False
    )
    conflicting_actions = models.ManyToManyField("library.Action", blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    counter__isnull=False,
                    pass_result__isnull=True,
                    fail_result__isnull=True,
                )
                | models.Q(
                    counter__isnull=True,
                    pass_result__isnull=False,
                    fail_result__isnull=False,
                ),
                name="model_check_has_counter_or_results",
            )
        ]

    def __str__(self):
        return f"{self.stat.full_name} check · {self.model_type}"

    def clean(self):
        super().clean()
        if self.counter_id:
            if self.pass_result_id or self.fail_result_id:
                raise ValidationError(
                    "Choose either counter changes or fighter results."
                )
        elif not (self.pass_result_id and self.fail_result_id):
            raise ValidationError("Choose a result for both a pass and a failure.")
        for branch in (self.pass_result, self.fail_result):
            if (
                branch
                and branch.profile_id
                and branch.profile.profile_type_id != self.model_type_id
            ):
                raise ValidationError(
                    "Choose a destination profile of the selected model type."
                )


class RecordAction(Content):
    authoring_definition = (
        "Record who performed the action without applying a result to the roster."
    )

    family = Family.FOUNDATION
    guidance = models.CharField(
        max_length=300,
        blank=True,
        help_text="Explain what recording the action means for the player.",
    )

    def __str__(self):
        return self.guidance or "Record action only"


class GenerateGangTactic(Content):
    """Add one Gang Tactic from the table the player chooses."""

    family = Family.FOUNDATION


class RemoveSelectedEffects(Content):
    """Charge per selected lasting-effect assignment and remove those instances."""

    family = Family.FOUNDATION
    slot_type = models.ForeignKey("library.SlotType", on_delete=models.PROTECT)
    unit_price = models.PositiveIntegerField()
    other_model_type = models.ForeignKey(
        "library.ProfileType",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        help_text="Choose another gang member of this type. Leave blank to use the acting model.",
    )
    exclude_critical = models.BooleanField(
        default=False, help_text="Keep effects that cause Critical status."
    )
    warn_patient_action = models.BooleanField(default=False, editable=False)
    discount_counter = models.ForeignKey(
        "library.Counter",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        help_text="Deduct this acting model counter from the total selection price in credits.",
    )
    guidance = models.CharField(max_length=300, blank=True)
    clear_critical = models.BooleanField(default=False)

    def clean(self):
        super().clean()
        if self.slot_type_id and not self.slot_type.is_lasting_effect:
            raise ValidationError({"slot_type": "Choose a lasting effect type."})


class AugmentCarriedItem(Content):
    """Replace the current tier on one carried item with its next tier."""

    family = Family.FOUNDATION

    slot_type = models.ForeignKey(
        "library.SlotType",
        on_delete=models.PROTECT,
        related_name="augmentation_outcomes",
    )


class ResolveAdvancement(Content):
    """Roll on and resolve one advancement slot."""

    family = Family.FOUNDATION

    slot = models.ForeignKey(
        "library.Slot", on_delete=models.PROTECT, related_name="advancement_outcomes"
    )


class AdvancementPromotion(Content):
    """A promotion for models with a particular subtype, resolved as part of an
    earned advancement. It either replaces the advancement roll with a choice,
    or grants one result after the normal advancement.
    """

    family = Family.FOUNDATION

    advancement = models.ForeignKey(
        ResolveAdvancement, on_delete=models.CASCADE, related_name="promotions"
    )
    from_subtype = models.ForeignKey(
        "library.Subtype", on_delete=models.PROTECT, related_name="promotions"
    )
    threshold = models.PositiveIntegerField(
        help_text="Minimum rank threshold at which an earned advancement includes this promotion."
    )
    slot = models.ForeignKey(
        "library.Slot",
        on_delete=models.PROTECT,
        related_name="promotions",
        help_text="The promotion results. An additional promotion needs exactly one result.",
    )
    replaces_advancement = models.BooleanField(
        default=True,
        help_text="Choose the promotion instead of rolling an advancement.",
    )
    optional_profiles = models.ManyToManyField(
        "library.Profile",
        blank=True,
        related_name="optional_promotions",
        help_text="Profiles that may remain at their current rank and roll instead.",
    )
    requires_rule = models.ForeignKey(
        "library.Rule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="advancement_promotions",
        help_text="Apply this promotion only to models that have this rule.",
    )
    requires_hidden = models.ForeignKey(
        "library.Hidden",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="advancement_promotions",
        help_text="Apply this promotion only to models carrying this hidden assignable.",
    )
    stash_weapons_for = models.ManyToManyField(
        "library.Profile",
        blank=True,
        related_name="equipment_promotions",
        help_text="Profiles that must stash weapons without the retained trait when promoted.",
    )
    keep_weapon_trait = models.ForeignKey(
        "library.Trait",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="equipment_promotions",
        help_text="For the profiles listed in Stash weapons for, keep weapons only when every equipped weapon profile has this trait.",
    )

    class Meta:
        ordering = ["threshold", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(threshold__gt=0),
                name="advancement_promotion_threshold_positive",
            ),
            models.UniqueConstraint(
                fields=["advancement", "from_subtype", "threshold"],
                name="advancement_promotion_once",
            ),
            models.CheckConstraint(
                condition=models.Q(requires_rule__isnull=True)
                | models.Q(requires_hidden__isnull=True),
                name="advancement_promotion_one_gate",
            ),
        ]

    def __str__(self):
        return f"{self.from_subtype}: {self.threshold}"

    def clean(self):
        super().clean()
        if self.requires_rule_id and self.requires_hidden_id:
            raise ValidationError(
                "Choose either a special rule or a hidden assignable for this promotion."
            )
        if (
            self.slot_id
            and not self.replaces_advancement
            and self.slot.picklist.available_members().count() != 1
        ):
            raise ValidationError(
                {"slot": "An additional promotion needs exactly one result."}
            )
        if self.slot_id and self.slot.picklist.dice:
            raise ValidationError(
                {"slot": "A promotion uses a choice, not a roll table."}
            )


class ApplyChanges(Content):
    """Apply each configured change in order as one outcome."""

    family = Family.FOUNDATION


class ContributeTradePoints(Content):
    """Add Trade Points to the gang's visit for the ended cycle."""

    family = Family.FOUNDATION
    amount = models.PositiveIntegerField(
        null=True, blank=True, help_text="Fixed Trade Points to contribute."
    )
    counter = models.ForeignKey(
        "library.Counter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="visit_contributions",
        help_text="Use this model's effective counter value.",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=exactly_one_of(("counter", "amount"))
                & (models.Q(amount__isnull=True) | models.Q(amount__gt=0)),
                name="trade_contribution_has_one_amount",
            ),
        ]

    def __str__(self):
        if self.counter_id:
            return f"Add Trade Points from {self.counter}"
        return f"Add {self.amount} TP to the visit"


class GiveGangCredits(Content):
    """Add credits to the gang’s stash."""

    family = Family.FOUNDATION
    amount = models.PositiveIntegerField(help_text="Credits the gang receives.")

    def __str__(self):
        return f"Give the gang {self.amount}¢"


class CounterChange(Content):
    """Set, add to or subtract from one fighter counter."""

    family = Family.FOUNDATION

    class Mode(models.TextChoices):
        SET = "set", "set"
        ADD = "add", "add"
        SUBTRACT = "subtract", "subtract"

    counter = models.ForeignKey(
        "library.Counter", on_delete=models.PROTECT, related_name="action_changes"
    )
    mode = models.CharField(
        max_length=20,
        choices=Mode,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
    )
    amount = models.IntegerField(default=0)


class RemovePicks(Content):
    """Remove every live pick of one slot type held by the fighter."""

    family = Family.FOUNDATION

    slot_type = models.ForeignKey(
        "library.SlotType", on_delete=models.PROTECT, related_name="remove_pick_changes"
    )


class GangChange(Content):
    """A change to battle earnings, a fighter’s status or a later cycle."""

    family = Family.FOUNDATION

    class Kind(models.TextChoices):
        PAY = "pay", "Pay from battle earnings"
        CREDITS = "credits", "Add credits to the stash"
        RECOVER = "recover", "Clear Recovery"
        RECOVERY = "recovery", "Enter Recovery"
        REMINDER = "reminder", "Remind the player before post-cycle actions"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    amount = models.PositiveIntegerField(
        default=0,
        help_text="Credits per point rolled, or a fixed amount without a roll.",
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=["pay", "credits"], amount__gt=0)
                | models.Q(kind__in=["recover", "recovery", "reminder"], amount=0),
                name="gang_change_money_only",
            )
        ]

    def __str__(self):
        label = self.Kind(self.kind).label
        return f"{label} ({self.amount}¢)" if self.amount else label


class ApplyChange(Content):
    """One typed change in an apply-changes outcome, in execution order."""

    for_participant = models.BooleanField(default=False, db_default=False)
    reward_dice = models.CharField(max_length=4, blank=True, default="", db_default="")
    apply_changes = models.ForeignKey(
        ApplyChanges, on_delete=models.CASCADE, related_name="changes"
    )
    gang_change = models.OneToOneField(
        GangChange,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="applied_as",
    )
    contribute_trade_points = models.OneToOneField(
        ContributeTradePoints,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applied_as",
    )
    give_gang_credits = models.OneToOneField(
        GiveGangCredits,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applied_as",
    )
    counter_change = models.OneToOneField(
        CounterChange,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applied_as",
    )
    remove_picks = models.OneToOneField(
        RemovePicks,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="applied_as",
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["apply_changes", "position", "created"]
        constraints = [
            models.CheckConstraint(
                condition=exactly_one_of(
                    (
                        "counter_change",
                        "remove_picks",
                        "give_gang_credits",
                        "gang_change",
                        "contribute_trade_points",
                    )
                ),
                name="apply_change_exactly_one_change",
            )
        ]

    @property
    def change(self):
        return (
            self.counter_change
            or self.remove_picks
            or self.give_gang_credits
            or self.gang_change
            or self.contribute_trade_points
        )
