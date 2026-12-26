"""Slots and picks — user-pickable values from a list.

A slot is used to define new labels and values for gangs and models, and
attach behaviour to them, without a code change.

A **slot type** puts a name on one or more slots, and groups pickables.
**Pickables** are what may be picked/chosen from the available options in
the slot. Each is an ordinary assignable carrying ordinary modifiers.

A **picklist** is a flat, ordered list of pickables that the player
chooses from.

Finally, a **slot** is one specific, named use of the type — a picklist,
a label, and other configuration like how many picks and where the pick
lands — and it too is an assignable, so putting the choice on a card is
an ordinary assignment (e.g. from a modifier).

The eventual pick is an ordinary assignment too: the pickable, hosted per
the slot's ``assigned_to``, caused by the slot's assignment and pointing
back at it through ``Assignment.chosen_for``. Resolution reads that link,
so two slots of one type on one holder stay independent and nothing is
inferred from kinds.

A starting pick can be set, so a slot comes pre-filled.

A "hidden" slot is not made visible to the user, but its pick still does
everything it does. The use-case for this is the same as hidden
assignables.
"""

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from ulid import ULID

from n26.library.models.assignable import (
    Assignable,
    Family,
    exclusive_has_no_trade_points,
)
from n26.library.models.base import Content, ContentManager

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager


class SlotType(Content):
    """What is chosen: Gang Legacy is the first, and new ones are authored.

    Puts a name on one or more slots, and groups pickables. Ties a slot,
    its picklist and its pickables together — all three name one of
    these, and authoring refuses a mismatch. Whether the same pickable
    may be picked twice over is a fact about the slot type, so it is
    stated here once rather than on every slot.
    """

    # Reverse relation from Pickable.slot_type. The manager is Content's,
    # which adds unarchived(); the stub's RelatedManager does not.
    pickables: ContentManager[Pickable]

    family = Family.CHOICE

    name = models.CharField(
        max_length=200,
        help_text='What is chosen, e.g. "Gang Legacy".',
    )
    plural_name = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text=(
            'What several of them are called, e.g. "Gang Legacies". Blank adds an s.'
        ),
    )
    allows_repeats = models.BooleanField(
        default=True,
        help_text=(
            "Whether one holder may pick the same pickable for two slots of this type."
        ),
    )
    is_lasting_effect = models.BooleanField(
        default=False,
        help_text=(
            "Offer this type's carried slots when recording post-battle results, "
            "such as lasting injuries or vehicle damage."
        ),
    )

    class Meta:
        verbose_name = "slot type"
        verbose_name_plural = "slot types"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="slot_type_unique_per_pack"
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def plural(self):
        """Several of them, as a surface should say it."""
        return self.plural_name or f"{self.name}s"


class Pickable(Content, Assignable):
    """An option for a choice, such as an augmentation tier or skill tree.

    Add it to a picklist, then use that picklist in a slot. Its modifiers
    determine what the option does when chosen.
    """

    # Filed with the rest of the choice machinery, which is where an
    # author looks for it. The family is read by more than the authoring
    # menu — the Trading Post stocks itself by sweeping every GEAR kind —
    # so a pickable filed as gear would go on sale, and one filed under
    # the gang would claim to be a gang's own.
    family = Family.CHOICE

    # Chosen, given or a slot's starting value: nothing acquires one, so
    # nothing would ever hand over items built into it.
    takes_built_ins = False

    # Tailored author-only copy for options; the shared assignable wording
    # describes catalogue items and is too broad for this form.
    qualifier = models.CharField(
        max_length=100,
        blank=True,
        default="",
        help_text=(
            "Distinguishes same-named options in the library. Players do not see it."
        ),
    )
    library_author_help = models.TextField(
        blank=True,
        default="",
        help_text="Notes for authors using this option elsewhere. Players do not see them.",
    )

    record_only = models.BooleanField(
        default=False,
        help_text="Keep this result in history rather than among current choices.",
    )

    summary = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Shown under this option on the choice page. Leave blank if its "
            "name is enough."
        ),
    )

    slot_type = models.ForeignKey(
        SlotType,
        on_delete=models.PROTECT,
        related_name="pickables",
        help_text="Groups this option with the slots that can offer it.",
    )
    # The inherited home-category column, re-presented: a pickable never
    # stands in a collection, so on this kind the field is the link a
    # pick can be asked about, not a filing address.
    category = models.ForeignKey(
        "library.Category",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="%(class)ss",
        verbose_name="linked category",
        help_text=(
            "The category this option represents, if any. Used for choices "
            "such as skill trees."
        ),
    )
    # Rating, never price: a pick is not bought, so nothing is refunded
    # or sold. A pick bought for credits is a collection purchase, not this.
    rating_contribution = models.IntegerField(
        default=0,
        help_text=(
            "Adds to a model's rating when that model holds this option. "
            "Leave at 0 otherwise."
        ),
    )

    class Meta:
        verbose_name = "pickable"
        verbose_name_plural = "pickables"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack",
                Lower("name"),
                Lower("qualifier"),
                name="pickable_unique_per_pack",
            ),
            exclusive_has_no_trade_points("pickable"),
        ]


class HirePolicy(Content):
    """Restrict models hired with a particular role."""

    family = Family.FOUNDATION

    role = models.OneToOneField(
        Pickable,
        on_delete=models.PROTECT,
        related_name="hire_policy",
        help_text="The option assigned to the model at recruitment.",
    )
    prevent_departure = models.BooleanField(
        default=False,
        help_text="Only remove the model through the purchase that recruited it.",
    )
    prevent_xp = models.BooleanField(
        default=False,
        db_default=False,
        verbose_name="Prevent XP awards",
        help_text="Keep existing XP and prevent the model from earning more.",
    )
    prevent_equipment_changes = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Choose starting equipment at recruitment. Keep it unchanged afterwards.",
    )
    prevent_post_cycle_actions = models.BooleanField(
        default=False,
        db_default=False,
        help_text="Keep recruitment actions and past results. Pause unfinished post-cycle actions.",
    )

    class Meta:
        verbose_name_plural = "hire policies"

    def __str__(self):
        return str(self.role)


class Dice(models.TextChoices):
    """The dice a roll table is rolled on. A closed set, so that every
    roll a die can produce is known and a table's bands can be checked
    against them."""

    D3 = "d3", "D3"
    D6 = "d6", "D6"
    D66 = "d66", "D66"
    TWO_D6 = "2d6", "2D6"

    @classmethod
    def rolls(cls, dice):
        """Every roll this die can produce, in order — the rolls a table
        has to claim. D66 is two D6 read as tens and units, so 37 through
        40 are not rolls at all and a band spanning them claims only what
        can come up."""
        match dice:
            case cls.D3:
                return (1, 2, 3)
            case cls.D6:
                return tuple(range(1, 7))
            case cls.D66:
                return tuple(
                    10 * tens + units for tens in range(1, 7) for units in range(1, 7)
                )
            case cls.TWO_D6:
                return tuple(range(2, 13))
        return ()

    @classmethod
    def roll(cls, dice, rng=None):
        """One roll of this die, as the table reads it — the number a
        band is looked up by. A D66 is tens and units, a 2D6 is a sum, a
        D3 is a D6 halved and rounded up. ``rng`` is anything with
        ``randint``; the module's own by default, so a test can pass a
        seeded one and a page never needs to."""
        if rng is None:
            rng = random
        # Game dice, not a secret: a seeded generator is what a test
        # wants and nothing here guards anything.
        match dice:
            case cls.D3:
                return (rng.randint(1, 6) + 1) // 2  # nosec B311
            case cls.D6:
                return rng.randint(1, 6)  # nosec B311
            case cls.D66:
                return 10 * rng.randint(1, 6) + rng.randint(1, 6)  # nosec B311
            case cls.TWO_D6:
                return rng.randint(1, 6) + rng.randint(1, 6)  # nosec B311
        raise ValueError(f"{dice!r} is not a die.")  # pragma: no cover

    @classmethod
    def label_for(cls, value, fallback=None):
        """Return a die's display label, using fallback for an unknown stored value when supplied."""
        try:
            return cls(value).label
        except ValueError:
            return cls(fallback).label if fallback else str(value).upper()

    @classmethod
    def faces(cls, dice, roll):
        """The dice faces a roll shows, where the total says which: a
        D66's two dice, a D6's one. A 2D6 total does not say which two
        faces made it, and a D3 is read off a D6 already halved, so both
        show nothing — the figure alone is what the record holds."""
        match dice:
            case cls.D6:
                return (roll,)
            case cls.D66:
                return (roll // 10, roll % 10)
        return ()


class RollSelects(models.TextChoices):
    """How a roll finds its result on a table. A band table gives the
    one row whose band holds the roll; a threshold table gives every row
    whose band starts at or below it."""

    BAND = "band", "The one row the roll lands in"
    THRESHOLD = "threshold", "Every row at or below the roll"


#: One statement of the rule, so the verb that refuses in words and the
#: constraint that holds it say the same thing.
ROLL_TABLE_IS_WHOLE = (
    "A roll table names its dice and how a roll finds its row, or neither: "
    "one without the other is a table nothing could read."
)


@dataclass(frozen=True)
class Coverage:
    """Whether a roll table's bands claim its die.

    Gaps and overlaps make a table unrollable, and neither is a fact
    about any one row — only the whole table can say. ``covered`` counts
    rolls claimed by at least one row; a roll claimed twice is covered
    and doubled both.
    """

    #: Every roll the die can produce.
    total: int
    #: How many of them at least one band claims.
    covered: int
    #: The rolls no band claims, in roll order.
    unclaimed: list
    #: ``(roll, rows)`` for every roll more than one band claims.
    doubled: list
    #: Rows with no band at all: on the table, never rolled.
    bandless: list

    @property
    def whole(self):
        """True when every roll lands on exactly one row and every row
        can be rolled — the table a roll can be made on."""
        return self.covered == self.total and not self.doubled and not self.bandless


def band_coverage(dice, rows):
    """The bands of ``rows`` checked against ``dice``, as :class:`Coverage`.

    Pure over the rows it is handed — anything with ``roll_low`` and
    ``roll_high`` — so a picklist's members and an asset table's entries
    are checked by the one function, and a test can assert on the result
    without rendering anything. A band may span rolls the die cannot
    produce — "31-46" on a D66 — and such rolls count for nothing: the
    check walks the die's own rolls, never the band's arithmetic. A die
    of "" has no rolls, so every row of an unrolled table is bandless
    and nothing is covered.
    """
    rolls = Dice.rolls(dice)
    claimed = {}
    for row in rows:
        if row.roll_low is None:
            continue
        for roll in rolls:
            if row.roll_low <= roll <= row.roll_high:
                claimed.setdefault(roll, []).append(row)
    return Coverage(
        total=len(rolls),
        covered=len(claimed),
        unclaimed=[roll for roll in rolls if roll not in claimed],
        # In roll order, as everything about a table is read.
        doubled=sorted((roll, who) for roll, who in claimed.items() if len(who) > 1),
        bandless=[row for row in rows if row.roll_low is None],
    )


def band_problem(roll_low, roll_high):
    """What is wrong with a band, in words — or None where nothing is.

    Both ends or neither, and running upwards. Stated once so the verb,
    the model's own check and the constraint cannot come to disagree."""
    if (roll_low is None) != (roll_high is None):
        return (
            "A band has both ends or neither: the lowest and the highest "
            "rolls that land here, or nothing."
        )
    if roll_low is not None and roll_low > roll_high:
        return f"A band runs upwards, and {roll_low}-{roll_high} does not."
    return None


class Picklist(Content):
    """A flat, ordered list of Pickables.

    A set of pickables available in a slot. One slot type throughout,
    no headings and no prices — where a collection is a catalogue, this
    is a menu. Two slots may draw from one picklist, and one slot type
    may have several different picklists.

    This allows a limited selection of the pickables to be made
    available in certain situations, but under the same slot type. This
    is meant to be a simpler alternative to the "places" system of
    Collections.

    A list that names dice is a roll table: its members claim bands of
    rolls, and it says how a roll finds its row.
    """

    members: RelatedManager[PicklistMember]
    # Reverse relation from Slot.picklist.
    slots: RelatedManager[Slot]

    family = Family.CHOICE

    slot_type = models.ForeignKey(
        SlotType,
        on_delete=models.PROTECT,
        related_name="picklists",
        help_text="The slot type these pickables belong to.",
    )
    name = models.CharField(
        max_length=200,
        help_text='What this picklist is called, e.g. "Gang Legacies".',
    )
    dice = models.CharField(
        max_length=8,
        blank=True,
        default="",
        choices=Dice,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        help_text=(
            "The die this table is rolled on, where it is one. Blank is an "
            "ordinary list, chosen from rather than rolled."
        ),
    )
    roll_selects = models.CharField(
        max_length=16,
        blank=True,
        default="",
        choices=RollSelects,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        help_text="How a roll finds its result on this table.",
    )

    class Meta:
        verbose_name = "picklist"
        verbose_name_plural = "picklists"
        ordering = ["name"]
        constraints = [
            # One slot type's lists are told apart by name; two types may
            # each have a "Houses" without either having to rename.
            models.UniqueConstraint(
                "pack",
                "slot_type",
                Lower("name"),
                name="picklist_unique_per_pack",
            ),
            # A roll table names its die and how a roll finds its row,
            # or is not a roll table: one without the other is a table
            # nothing could read.
            models.CheckConstraint(
                condition=models.Q(dice="", roll_selects="")
                | (~models.Q(dice="") & ~models.Q(roll_selects="")),
                name="picklist_roll_table_is_whole",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        super().clean()
        if bool(self.dice) != bool(self.roll_selects):
            raise ValidationError({"dice": ROLL_TABLE_IS_WHOLE})

    def available_members(self, *, include_staged=False):
        """Members available for a new choice, rather than stored history."""
        return PicklistMember.available_for_choices(
            [self.pk], include_staged=include_staged
        )

    def landing(self, roll, members=None):
        """The rows a roll lands on: the one whose band holds it on a band
        table, every row whose band starts at or below it on a threshold
        table, in the list's own order. Empty for a roll nothing claims,
        and for a list that is not a roll table at all. ``members`` lets
        a caller that has the rows in hand pass them, so a page that
        already listed the table does not read it twice."""
        if not self.dice:
            return []
        if members is None:
            members = self.members.all()
        if self.roll_selects == RollSelects.THRESHOLD:
            return [m for m in members if m.roll_low is not None and m.roll_low <= roll]
        return [
            m
            for m in members
            if m.roll_low is not None and m.roll_low <= roll <= m.roll_high
        ]

    @property
    def may_offer(self):
        """The pickables this list may hold: its slot type's, and no others.

        The picker on the page that adds a member reads this, so what an
        author is offered and what the list will accept are one
        statement rather than two that can drift apart. Archived
        pickables are left out, as at every other surface where something
        is newly chosen — a list already naming one goes on naming it.
        """
        return self.slot_type.pickables.unarchived()


class PicklistMember(Content):
    """One pickable on one list, in its place.

    Links a Pickable to a Picklist: where in the order, and — where one
    picklist calls it something else — under what wording.
    """

    picklist = models.ForeignKey(
        Picklist,
        on_delete=models.CASCADE,
        related_name="members",
    )
    pickable = models.ForeignKey(
        Pickable,
        on_delete=models.PROTECT,
        related_name="listed_on",
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    pickable_id: ULID
    label_override = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text=(
            "What this list calls the pickable, where that differs from its "
            "own name. Blank uses the name."
        ),
    )
    position = models.PositiveIntegerField(
        default=0,
        help_text="Where it sits in the list. Ties fall back to name.",
    )
    level = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Numeric tier for a tier ladder. Starts at 1; no pick is empty.",
    )
    #: The band of rolls that lands on this row, both ends inclusive —
    #: "21-26" as readily as "11", which is the band with one roll in it.
    #: Plain integers even on a D66, where a band may span rolls that
    #: cannot come up: a lookup only ever asks about a roll that did.
    roll_low = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="The lowest roll that lands here, on a roll table.",
    )
    roll_high = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="The highest roll that lands here. The same as the lowest for one roll.",
    )

    class Meta:
        verbose_name = "picklist member"
        verbose_name_plural = "picklist members"
        ordering = ["picklist", "position", "pickable__name"]
        constraints = [
            models.UniqueConstraint(
                "picklist", "pickable", name="picklist_member_listed_once"
            ),
            models.UniqueConstraint(
                "picklist",
                "level",
                condition=models.Q(level__isnull=False),
                name="picklist_member_level_once",
            ),
            # A band is both ends or neither, and runs upwards.
            models.CheckConstraint(
                condition=models.Q(roll_low__isnull=True, roll_high__isnull=True)
                | models.Q(
                    roll_low__isnull=False,
                    roll_high__isnull=False,
                    roll_low__lte=models.F("roll_high"),
                ),
                name="picklist_member_band_is_whole",
            ),
        ]

    @classmethod
    def available_for_choices(cls, picklist_ids, *, include_staged=False):
        """Available options for several picklists in one query."""
        members = (
            cls.objects.select_related("pickable")
            .unarchived()
            .filter(
                picklist_id__in=picklist_ids,
                pickable__archived=False,
                pickable__pack__archived=False,
            )
        )
        if not include_staged:
            members = members.filter(staged=False, pickable__staged=False)
        return members

    def __str__(self):
        return self.label

    @property
    def label(self):
        """What this list calls the pickable."""
        return self.label_override or str(self.pickable)

    @property
    def band(self):
        """The band as a table prints it: "51", "21-26", or nothing."""
        if self.roll_low is None:
            return ""
        if self.roll_low == self.roll_high:
            return str(self.roll_low)
        return f"{self.roll_low}-{self.roll_high}"

    def clean(self):
        super().clean()
        if self.level is not None and self.level < 1:
            raise ValidationError({"level": "A tier level must be 1 or higher."})
        if (
            self.picklist_id
            and self.picklist.slots.filter(mode=Slot.Mode.TIER_LADDER).exists()
            and self.level is None
        ):
            raise ValidationError(
                {"level": "Every member of a tier ladder needs a numeric level."}
            )
        if problem := band_problem(self.roll_low, self.roll_high):
            raise ValidationError({"roll_low": problem})
        if self.roll_low is not None and self.picklist_id and not self.picklist.dice:
            raise ValidationError(
                {
                    "roll_low": (
                        f"{self.picklist} names no dice, so a band here would "
                        "never be rolled. Give the list its dice first."
                    )
                }
            )
        if self.picklist_id and self.pickable_id:
            if self.pickable.slot_type_id != self.picklist.slot_type_id:
                raise ValidationError(
                    {
                        "pickable": (
                            f"{self.pickable} belongs to "
                            f"{self.pickable.slot_type}, and {self.picklist} "
                            f"lists {self.picklist.slot_type} pickables."
                        )
                    }
                )


class Slot(Content, Assignable):
    """A fully configured slot containing pickables: a picklist, a
    label, and how many picks.

    One specific use of the pickables: a type, a picklist, a label, and
    config. Assigning one to a model or gang will cause the slot to show
    up. The gang or model card draws the label with what has been picked
    by the player, or what's set by default, or a control to pick.

    How many picks sit between the minimum and the maximum. Picking
    under the minimum adds a note on the card, never a refusal, and the
    picker stops offering at the maximum.

    **Hidden** makes the slot invisible: the pick still arrives and
    still does everything it does. This is basically "grouped hidden
    assignables".
    """

    family = Family.CHOICE

    # Chosen for, never acquired in its own right: what a slot brings is
    # the pick, and the pick arrives through choosing.
    takes_built_ins = False

    #: Built-in and granted slots can supply a starting pick.
    #: ATTACHMENT_ASKS replaces the inherited mapping, so retain entry price fields.
    ATTACHMENT_ASKS = {
        "built-in": ("default_pickable",),
        "grant": ("with_pick",),
        "entry": ("price_override", "trade_point_override"),
    }

    class WillBeAssignedTo(models.TextChoices):
        #: Store picks on the model or gang carrying the slot.
        BEARER = "bearer", "the bearer"
        #: The Leader → Gang arrow: the Outcast Leader is asked, and what
        #: he picks belongs to the gang, reaching every member.
        GANG = "gang", "the gang"

    class Mode(models.TextChoices):
        STANDARD = "standard", "standard"
        TIER_LADDER = "tier_ladder", "tier ladder"

    mode = models.CharField(
        max_length=20,
        choices=Mode,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        default=Mode.STANDARD,
    )

    slot_type = models.ForeignKey(
        SlotType,
        on_delete=models.PROTECT,
        related_name="slots",
        help_text="The type of slot being configured.",
    )
    picklist = models.ForeignKey(
        Picklist,
        on_delete=models.PROTECT,
        related_name="slots",
        help_text="The picklist this slot draws from.",
    )
    pick_rating_override = models.IntegerField(
        null=True,
        blank=True,
        default=None,
        verbose_name="rating per pick",
        help_text=(
            "Rating added for each option picked through this slot. "
            "Blank uses the option's rating contribution. Enter 0 for no added rating. "
            "No credits are spent. Existing picks keep their recorded rating."
        ),
    )
    label = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text=(
            "What the card calls this choice — the heading on its row, and "
            'what the Choose control asks for, e.g. "Lasting Injuries". '
            "Blank uses this slot's own name."
        ),
    )
    introduction = models.TextField(
        blank=True,
        default="",
        help_text=(
            "Shown above the options on the choice page. Leave blank if the "
            "title is enough."
        ),
    )
    min_picks = models.PositiveIntegerField(
        default=1,
        help_text="How many picks to ask for. 0 means none.",
    )
    max_picks = models.PositiveIntegerField(
        default=1,
        help_text="How many picks the choice holds. The picker stops offering here.",
    )
    assigned_to = models.CharField(
        max_length=20,
        choices=WillBeAssignedTo,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        default=WillBeAssignedTo.BEARER,
        help_text=(
            "Where the pick lands. Almost always the bearer; assigned to "
            "the gang, the pick is the gang's and is broadcast (but not "
            "displayed) to every member, whoever was asked."
        ),
    )
    follows_status = models.BooleanField(
        default=False,
        help_text="Each status change opens a new use of this choice. Previous results stay in history.",
    )
    hidden = models.BooleanField(
        default=False,
        help_text="Display no choice at all. What is picked still applies.",
    )
    allow_dismissal = models.BooleanField(
        default=True,
        verbose_name="allow dismissal",
        help_text=(
            "Players can hide this choice while it has no picks. Turn off to keep "
            "the choice available, including if it was previously dismissed."
        ),
    )
    position = models.PositiveIntegerField(
        default=0,
        help_text="Order among the slots on one card. Ties fall back to name.",
    )

    class Meta:
        verbose_name = "slot"
        verbose_name_plural = "slots"
        ordering = ["position", "name"]
        constraints = [
            models.UniqueConstraint(
                "pack",
                Lower("name"),
                Lower("qualifier"),
                name="slot_unique_per_pack",
            ),
            exclusive_has_no_trade_points("slot"),
            models.CheckConstraint(
                condition=models.Q(min_picks__lte=models.F("max_picks")),
                name="slot_min_picks_within_max",
            ),
        ]

    @property
    def choice_label(self):
        """What the card calls this choice."""
        return self.label or self.name

    def rating_for_pick(self, pickable):
        """Resolve a new pick's rating; existing acquisitions use their ledger."""
        if self.pick_rating_override is not None:
            return self.pick_rating_override
        return pickable.rating_contribution

    def interstitials(self, *, include_archived=False, include_staged=True):
        """Read linked interstitials in display order under the requested visibility rules.

        Default authoring reads exclude archived screens, attachments and packs.
        Player paths use ``include_archived=True`` to preserve assigned content.
        ``include_staged=False`` excludes both staged screens and staged attachments.

        Keep these rules consistent with the bulk reader
        ``n26.core.arrivals.interstitials_on``.
        """
        # One filter call, so every condition on the attachment reads
        # the same join; a second call would join the attachments again
        # and match a live attachment against an archived one's pack.
        carried: dict[str, object] = {"attachments__slot": self}
        if not include_archived:
            carried |= {
                "attachments__archived": False,
                "attachments__pack__archived": False,
            }
        if not include_staged:
            carried |= {"attachments__staged": False}
        found = Interstitial.objects.filter(**carried)
        if not include_archived:
            found = found.unarchived()
        if not include_staged:
            found = found.live()
        return found.order_by("position", "name")

    def clean(self):
        super().clean()
        if self.follows_status and (
            self.max_picks != 1 or self.assigned_to != self.WillBeAssignedTo.BEARER
        ):
            raise ValidationError(
                {"follows_status": "A status choice takes one pick on the model."}
            )
        if self.mode == self.Mode.TIER_LADDER:
            if self.max_picks != 1:
                raise ValidationError(
                    {"max_picks": "A tier ladder holds one tier at a time."}
                )
            if (
                self.picklist_id
                and self.picklist.members.filter(level__isnull=True).exists()
            ):
                raise ValidationError(
                    {"picklist": "Every member of a tier ladder needs a numeric level."}
                )
        if self.slot_type_id and self.picklist_id:
            if self.picklist.slot_type_id != self.slot_type_id:
                raise ValidationError(
                    {
                        "picklist": (
                            f"{self.picklist} lists "
                            f"{self.picklist.slot_type} pickables, and this "
                            f"is a {self.slot_type} choice."
                        )
                    }
                )


class Interstitial(Content):
    """A screen shown when a slot arrives: what the choice is, and why it
    matters.

    Attached to one or more slots. When a founding, a hire or a pick
    puts one of those slots on a gang or a model, the reader is shown
    this — heading, description and the picker for the slot — before
    landing where they were going. A slot with nothing attached
    arrives as it always has, so nothing changes until an author
    attaches one. Only founding, hiring and picking show it; a purchase
    and a clone never do.

    Not an assignable: nothing holds an interstitial. The word is an
    author's: no player sees it.
    """

    # Filed with the rest of the choice machinery, which is where an
    # author looks for it.
    family = Family.CHOICE

    name = models.CharField(
        max_length=200,
        help_text='What an author calls this, e.g. "Outcast archetype".',
    )
    title = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="The heading the screen shows. Blank uses the name.",
    )
    description = models.TextField(
        blank=True,
        default="",
        help_text=(
            "What the screen says under the heading: what the choice is "
            "and why it matters."
        ),
    )
    skippable = models.BooleanField(
        default=False,
        help_text=(
            "Whether the reader may skip this screen. Unticked, the screen "
            "does not offer Continue until every choice still on it is made."
        ),
    )
    position = models.PositiveIntegerField(
        default=0,
        help_text="Order among several shown on one screen. Ties fall back to name.",
    )

    class Meta:
        verbose_name = "interstitial"
        verbose_name_plural = "interstitials"
        ordering = ["position", "name"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="interstitial_unique_per_pack"
            ),
        ]

    def __str__(self):
        return self.name

    @property
    def heading(self):
        """What the screen calls it."""
        return self.title or self.name


class InterstitialSlot(Content):
    """One interstitial attached to one slot.

    The slot is what arrives; the interstitial is what the reader is
    shown when it does. One interstitial may be attached to several
    slots, and one slot may carry several interstitials, each in its
    place.
    """

    interstitial = models.ForeignKey(
        Interstitial,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    slot = models.ForeignKey(
        Slot,
        on_delete=models.PROTECT,
        related_name="interstitial_attachments",
        help_text=(
            "The slot this is shown for. The screen appears when that slot "
            "arrives on a gang or a model."
        ),
    )
    position = models.PositiveIntegerField(
        default=0,
        help_text="Where it sits among the slots this is attached to. Ties fall back to the slot's name.",
    )

    class Meta:
        verbose_name = "interstitial attachment"
        verbose_name_plural = "interstitial attachments"
        ordering = ["interstitial", "position", "slot__name"]
        constraints = [
            models.UniqueConstraint(
                "interstitial", "slot", name="interstitial_attached_once"
            ),
        ]

    def __str__(self):
        # Both ends, so two attachments on one slot — or of one screen —
        # read apart on a page listing attachments alone.
        return f"{self.interstitial} on {self.slot}"
