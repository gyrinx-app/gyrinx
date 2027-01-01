"""Library terms for paid gang picks and their campaign offers."""

from collections import Counter
from typing import Self

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F

from gyrinx.typed_manager import ModelObjects
from n26.library.models.assignable import Family
from n26.library.models.base import Content
from n26.library.models.modifier import Modifier
from n26.library.models.slots import HirePolicy, PicklistMember, Slot


def _available(content, *references, live=False):
    for item in references:
        if item is None:
            continue
        if item.pack_id != content.pack_id:
            raise ValidationError(f"Choose {item} from the same pack.")
        if item.archived or (live and item.staged):
            raise ValidationError(f"{item} is unavailable. Choose another entry.")


def _check_slot(content, slot, *, live=False):
    _available(content, slot, slot.picklist, slot.slot_type, live=live)
    if (
        slot.mode != Slot.Mode.STANDARD
        or slot.follows_status
        or slot.picklist.dice
        or slot.slot_type_id != slot.picklist.slot_type_id
    ):
        raise ValidationError("Choose a standard slot with a matching picklist.")


def _grants(pick, *, live=False):
    """Collect the pick's grants once when validating several rules and choices."""
    modifiers = pick.modifiers.filter(archived=False, adds_assignable__isnull=False)
    if live:
        modifiers = modifiers.filter(staged=False)
    actions = set()
    slots = set()
    for action, slot, gang, reach in modifiers.values_list(
        "adds_assignable__action_id",
        "adds_assignable__slot_id",
        "targets_gang_id",
        "targets_miniature__reach",
    ):
        if action and (gang or reach == "every_model"):
            actions.add(action)
        if slot and (gang or reach == "every_model"):
            slots.add((slot, "gang" if gang else "fighter"))
    return actions, slots


class AllianceOffer(Content):
    """Offer one alliance through a gang slot. Use a hidden role for its delegates."""

    family = Family.GANG
    slot = models.OneToOneField(
        "library.Slot",
        on_delete=models.PROTECT,
        related_name="alliance_offer",
        help_text="Grant this optional gang slot to each gang that can form an alliance.",
    )
    role_slot = models.ForeignKey(
        "library.Slot",
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Hidden slot with one required pick. Turn off dismissal.",
    )
    delegate_role = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Use a pick from the role slot with a hire policy for delegates.",
    )

    class Meta:
        ordering = ["slot__name", "pk"]

    def __str__(self):
        return str(self.slot)

    def clean(self):
        super().clean()
        _check_slot(self, self.slot)
        _check_slot(self, self.role_slot)
        _available(self, self.delegate_role)
        if (
            self.slot.hidden
            or self.slot.min_picks
            or self.slot.max_picks != 1
            or self.slot.assigned_to != Slot.WillBeAssignedTo.GANG
        ):
            raise ValidationError(
                {
                    "slot": "Choose a visible gang slot with a minimum of zero and a maximum of one."
                }
            )
        role = self.role_slot
        if (
            not role.hidden
            or role.allow_dismissal
            or role.min_picks != 1
            or role.max_picks != 1
            or role.assigned_to != Slot.WillBeAssignedTo.BEARER
        ):
            raise ValidationError(
                {
                    "role_slot": "Choose a hidden role slot with one required pick and no dismissal."
                }
            )
        if (
            self.delegate_role.record_only
            or self.delegate_role.slot_type_id != role.slot_type_id
            or not role.picklist.available_members(include_staged=True)
            .filter(pickable=self.delegate_role)
            .exists()
        ):
            raise ValidationError(
                {"delegate_role": "Choose a role from the slot’s picklist."}
            )

    def check_role(self):
        self.clean()
        if self.archived:
            raise ValidationError("This offer is archived.")
        _check_slot(self, self.slot, live=True)
        _check_slot(self, self.role_slot, live=True)
        if (
            self.pack.archived
            or not self.role_slot.picklist.available_members()
            .filter(pickable=self.delegate_role)
            .exists()
        ):
            raise ValidationError("Put the pack and delegate role live first.")
        if not HirePolicy.objects.filter(
            role=self.delegate_role,
            archived=False,
            staged=False,
            prevent_departure=True,
            prevent_xp=True,
            prevent_post_cycle_actions=True,
            prevent_equipment_changes=True,
        ).exists():
            raise ValidationError(
                "Set all four restrictions on the delegate role’s hire policy."
            )

    def check_complete(self):
        self.check_role()
        available = self.slot.picklist.available_members().filter(
            pickable__alliance_terms__staged=False,
            pickable__alliance_terms__archived=False,
            pickable__slot_type=self.slot.slot_type,
            pickable__pack_id=self.pack_id,
        )
        terms = AllianceTerms.objects.filter(
            pick_id__in=available.values("pickable_id")
        ).select_related("pick", "group", "pack")
        if not terms:
            raise ValidationError("Add a live alliance with terms to this picklist.")
        for agreement in terms:
            agreement.check_complete()


class AllianceTerms(Content):
    """Set one ally’s tithe, strong alliances, delegation and choices."""

    family = Family.GANG
    rules: ModelObjects[AllianceRule]
    inputs: ModelObjects[AllianceInput]
    # Foundations attaches grants to the pick itself. Even a stale membership
    # edit or archived terms must not make those grants a free choice.
    reserves_pick = models.BooleanField(default=False, db_default=False, editable=False)
    pick = models.OneToOneField(
        "library.Pickable",
        on_delete=models.PROTECT,
        related_name="alliance_terms",
        help_text="The pickable offered by an alliance slot.",
    )
    tithe = models.PositiveIntegerField(
        verbose_name="Tithe (¢)",
        help_text="Price to form or break the alliance. Also added to the gang’s rating.",
    )
    group = models.ForeignKey(
        "library.FighterGroup",
        on_delete=models.PROTECT,
        related_name="+",
        blank=True,
        null=True,
        verbose_name="Delegation",
        help_text="Players can recruit this group on formation or later.",
    )
    strong_with = models.ManyToManyField(
        "library.GangType",
        related_name="+",
        blank=True,
        verbose_name="Strong with gang types",
        help_text="Gangs of any selected type can replace their first lost delegate.",
    )
    strong_markers = models.ManyToManyField(
        "library.Pickable",
        related_name="+",
        blank=True,
        verbose_name="Strong with gang picks",
        help_text="A gang with any selected pick also qualifies for the replacement.",
    )

    class Meta:
        verbose_name = "alliance terms"
        verbose_name_plural = "alliance terms"
        ordering = ["pick__name", "pk"]

    def __str__(self):
        return str(self.pick)

    def clean(self):
        super().clean()
        _available(self, self.pick, self.group)
        if self.pick.record_only:
            raise ValidationError(
                {"pick": "Choose a pick that stays on the gang sheet."}
            )

    def check_complete(self):
        """Validate dependencies again when releasing or purchasing the offer."""
        self.clean()
        if self.archived or self.pack.archived:
            raise ValidationError("These terms are archived.")
        _available(
            self,
            self.pick,
            self.group,
            *self.strong_with.all(),
            *self.strong_markers.all(),
            live=True,
        )
        if self.group_id:
            self.group.check_complete()
        self.check_parts()

    def check_parts(self, *, changed=None):
        """One withdrawn grant can invalidate several entries. Allow separate repairs."""
        rules = self.rules.filter(archived=False).select_related("action")
        choices = self.active_inputs()
        if isinstance(changed, AllianceRule):
            rules, choices = rules.filter(pk=changed.pk), choices.none()
        elif isinstance(changed, AllianceInput):
            rules, choices = rules.none(), choices.filter(pk=changed.pk)
        actions, slots = _grants(self.pick, live=True)
        for rule in rules:
            _available(self, rule, rule.action, live=True)
            rule.check_grant(actions)
        inputs = list(choices)
        lists = [entry.slot.picklist_id for entry in inputs if entry.slot_id]
        available = Counter(
            PicklistMember.available_for_choices(lists)
            .filter(
                pack_id=self.pack_id,
                pickable__pack_id=self.pack_id,
                pickable__record_only=False,
                pickable__slot_type_id=F("picklist__slot_type_id"),
            )
            .values_list("picklist_id", flat=True)
        )
        for entry in inputs:
            _available(
                self,
                entry,
                entry.subtype,
                entry.profile_type,
                entry.asset_type,
                live=True,
            )
            entry.check_grant(slots)
            if entry.asset_type_id and not entry.asset_type.is_holding:
                raise ValidationError("Choose a transferable asset type.")
            if entry.purpose == AllianceInput.Purpose.AWAKENING:
                entry.awakening_powers()
            if entry.slot_id:
                _check_slot(self, entry.slot, live=True)
                minimum = (
                    min(1, entry.slot.min_picks)
                    if entry.slot.slot_type.allows_repeats
                    else entry.slot.min_picks
                )
                if available[entry.slot.picklist_id] < minimum:
                    raise ValidationError(f"Add live options for {entry.prompt}.")

    def active_inputs(self):
        return self.inputs.filter(archived=False).select_related(
            "slot__slot_type",
            "slot__picklist",
            "target",
            "subtype",
            "profile_type",
            "asset_type",
            "power_picklist__slot_type",
        )

    def formation_inputs(self):
        """Resolve by immutable identities so reordering never retargets a grant."""
        from n26.core.formation_inputs import (
            FighterTargets,
            FormationInput,
            HoldingTargets,
        )

        inputs = []
        for entry in self.active_inputs():
            if entry.kind == AllianceInput.Kind.SLOT:
                source = entry.slot
            elif entry.kind == AllianceInput.Kind.FIGHTER:
                source = FighterTargets(
                    entry.subtype, entry.exclude, entry.profile_type
                )
            else:
                source = HoldingTargets(entry.asset_type)
            inputs.append(
                FormationInput(
                    str(entry.pk),
                    entry.prompt,
                    source,
                    required=entry.required,
                    target_key=str(entry.target_id) if entry.target_id else "",
                )
            )
        return tuple(inputs)


class AllianceRule(Content):
    """A benefit or drawback. A reminder can appear independently of an Action."""

    class Side(models.TextChoices):
        BENEFIT = "benefit", "Benefit"
        DRAWBACK = "drawback", "Drawback"

    class Timing(models.TextChoices):
        FORMATION = "formation", "Formation"
        PRE_BATTLE = "pre_battle", "Pre-battle"
        BATTLE = "battle", "Battle"
        WRAP_UP = "wrap_up", "Wrap-up"
        REWARDS = "rewards", "Rewards"
        BEFORE_ACTIONS = "before_post_cycle_actions", "Before post-cycle actions"
        POST_CYCLE = "post_cycle", "Post-cycle"
        EXIT = "exit", "End of alliance"

    terms = models.ForeignKey(
        AllianceTerms, on_delete=models.CASCADE, related_name="rules"
    )
    side = models.CharField(max_length=12, choices=Side.choices)
    name = models.CharField(max_length=200)
    summary = models.TextField(help_text="Explain what the player needs to do.")
    position = models.PositiveIntegerField(
        default=0, help_text="Lower numbers appear first in this list."
    )
    timing = models.CharField(
        max_length=32,
        choices=Timing.choices,
        blank=True,
        default="",
        verbose_name="When to show it",
        help_text="Leave blank to omit the reminder and timing label.",
    )
    action = models.ForeignKey(
        "library.Action",
        on_delete=models.PROTECT,
        related_name="+",
        blank=True,
        null=True,
        verbose_name="Linked action",
        help_text="Choose an Action granted by the alliance pick. Leave blank for a manual rule.",
    )

    class Meta:
        ordering = ["side", "position", "pk"]

    def __str__(self):
        return self.name

    def check_grant(self, actions):
        if self.action_id and self.action_id not in actions:
            raise ValidationError(
                {"action": "Grant this Action from the alliance pick first."}
            )

    def clean(self):
        super().clean()
        if self.archived:
            return
        _available(self, self.terms, self.action)
        if self.action_id:
            actions, _ = _grants(self.terms.pick)
            self.check_grant(actions)


class AllianceInput(Content):
    """Use an existing slot or let the player choose a current fighter or holding."""

    class Kind(models.TextChoices):
        SLOT = "slot", "Slot and picklist"
        FIGHTER = "fighter", "Fighter on this roster"
        HOLDING = "holding", "Current holding"

    dependent_slots: ModelObjects[Self]

    class Purpose(models.TextChoices):
        APPOINTMENT = "appointment", "Appoint a holding"
        AWAKENING = "awakening", "Awaken a fighter"

    terms = models.ForeignKey(
        AllianceTerms, on_delete=models.CASCADE, related_name="inputs"
    )
    prompt = models.CharField(
        max_length=200, help_text="The question shown before payment."
    )
    kind = models.CharField(max_length=12, choices=Kind.choices, verbose_name="Source")
    position = models.PositiveIntegerField(
        default=0, help_text="Lower numbers appear first."
    )
    required = models.BooleanField(
        default=True, help_text="A slot uses its own minimum and maximum."
    )
    slot = models.ForeignKey(
        "library.Slot",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        help_text="Grant a visible slot to the gang or to eligible fighters from the alliance pick.",
    )
    subtype = models.ForeignKey(
        "library.Subtype",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    exclude = models.BooleanField(default=False, verbose_name="Exclude this subtype")
    profile_type = models.ForeignKey(
        "library.ProfileType",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    asset_type = models.ForeignKey(
        "library.AssetType",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    target = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        related_name="dependent_slots",
        null=True,
        blank=True,
        verbose_name="A fighter chosen earlier",
        help_text="Leave blank for a choice that belongs to the gang.",
    )
    purpose = models.CharField(
        max_length=20,
        choices=Purpose.choices,
        blank=True,
        default="",
        help_text="Leave blank to record the selection without taking further action.",
    )
    power_picklist = models.ForeignKey(
        "library.Picklist",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name="Awakening powers",
        help_text="Put six choices in D6 order. Each must grant a different power to its bearer.",
    )

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.CheckConstraint(
                name="alliance_input_source",
                condition=(
                    models.Q(
                        kind="slot",
                        slot__isnull=False,
                        subtype__isnull=True,
                        profile_type__isnull=True,
                        asset_type__isnull=True,
                        exclude=False,
                        purpose="",
                    )
                    | models.Q(
                        kind="fighter",
                        slot__isnull=True,
                        asset_type__isnull=True,
                        target__isnull=True,
                        purpose__in=("", "awakening"),
                    )
                    | models.Q(
                        kind="holding",
                        slot__isnull=True,
                        subtype__isnull=True,
                        profile_type__isnull=True,
                        target__isnull=True,
                        exclude=False,
                        purpose__in=("", "appointment"),
                    )
                ),
            ),
            models.UniqueConstraint(
                fields=["terms", "slot"],
                condition=models.Q(archived=False),
                name="alliance_input_unique_slot",
            ),
            models.UniqueConstraint(
                fields=["terms", "purpose"],
                condition=models.Q(archived=False) & ~models.Q(purpose=""),
                name="alliance_input_unique_purpose",
            ),
        ]

    def __str__(self):
        return self.prompt

    def awakening_powers(self):
        """Resolve the authored die order without relying on any power names."""
        if (
            self.purpose != self.Purpose.AWAKENING
            or not self.subtype_id
            or not self.exclude
        ):
            raise ValidationError(
                {
                    "subtype": "Select the subtype to grant and exclude fighters who already have it."
                }
            )
        choices = self.power_picklist
        if not choices or choices.dice:
            raise ValidationError(
                {"power_picklist": "Choose a standard picklist of six powers."}
            )
        _available(self, choices, choices.slot_type, self.subtype, live=True)
        members = list(
            choices.available_members()
            .filter(pickable__slot_type_id=choices.slot_type_id)
            .prefetch_related(
                models.Prefetch(
                    "pickable__modifiers",
                    queryset=Modifier.objects.unarchived()
                    .live()
                    .select_related("targets_miniature", "adds_assignable__power"),
                    to_attr="grants",
                )
            )
        )
        if len(members) != 6 or len({member.position for member in members}) != 6:
            raise ValidationError(
                {
                    "power_picklist": "Give the six powers different positions in the list."
                }
            )
        powers = []
        for member in members:
            _available(self, member, member.pickable, live=True)
            grants = member.pickable.grants
            if (
                len(grants) != 1
                or not grants[0].targets_miniature_id
                or grants[0].targets_miniature.reach != "bearer"
                or not grants[0].adds_assignable_id
                or not grants[0].adds_assignable.power_id
                or grants[0].adds_assignable.power in powers
            ):
                raise ValidationError(
                    {
                        "power_picklist": "Each choice must grant one different power to its bearer."
                    }
                )
            power = grants[0].adds_assignable.power
            _available(self, grants[0], power, live=True)
            powers.append(power)
        return tuple(powers)

    def check_grant(self, slots):
        if self.target_id and (
            self.target.terms_id != self.terms_id
            or self.target.archived
            or self.target.kind != self.Kind.FIGHTER
            or not self.target.required
            or self.target.position >= self.position
        ):
            raise ValidationError(
                {"target": "Choose a required fighter from an earlier question."}
            )
        if not self.slot_id:
            return
        if self.slot.hidden:
            raise ValidationError({"slot": "Choose a slot visible to players."})
        if self.target_id and self.slot.assigned_to != Slot.WillBeAssignedTo.BEARER:
            raise ValidationError({"slot": "Choose a slot assigned to its bearer."})
        if (self.slot_id, "fighter" if self.target_id else "gang") not in slots:
            raise ValidationError(
                {
                    "slot": "Grant this slot to the selected fighters or gang from the alliance pick first."
                }
            )

    def clean(self):
        super().clean()
        if not self._state.adding:
            dependents = self.dependent_slots.filter(archived=False)
            if self.kind == self.Kind.FIGHTER and self.required and not self.archived:
                dependents = dependents.filter(position__lte=self.position)
            if dependents.exists():
                raise ValidationError("Move or remove dependent choices first.")
        if self.archived:
            return
        _available(self, self.terms, self.subtype, self.asset_type, self.profile_type)
        if (self.kind == self.Kind.SLOT) != bool(self.slot_id):
            raise ValidationError(
                {"slot": "Select a slot only for a slot and picklist choice."}
            )
        if self.slot_id:
            _check_slot(self, self.slot)
        if self.exclude and not self.subtype_id:
            raise ValidationError({"subtype": "Choose a subtype to exclude."})
        if self.purpose == self.Purpose.AWAKENING:
            self.awakening_powers()
        elif self.power_picklist_id:
            raise ValidationError(
                {"power_picklist": "Only an awakening can use these powers."}
            )
        if self.asset_type_id and not self.asset_type.is_holding:
            raise ValidationError({"asset_type": "Choose a transferable asset type."})
        if self.slot_id:
            _, slots = _grants(self.terms.pick)
            self.check_grant(slots)
