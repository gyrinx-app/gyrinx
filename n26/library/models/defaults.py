"""What a profile comes with, and what may be chosen instead.

Nothing is ever replaced: a choice decides which set **materialises at
hire**, and the option not taken simply never comes into being. No
default has to exist and then be suppressed per fighter.

Anything acquirable is ``(built_ins, [options])``, and the shape is the
documentation:

``built_ins``   always granted, no choice offered
``options``     ordered alternatives; the head of the list is what is
                taken unasked, and a UI puts the choice in front of the
                player whenever the list is non-empty

A profile offers its options at hire; a mount in an equipment list offers
them when bought. Same grammar, so the same two models — which is why
they name a *carrier* rather than a profile.

Options come in **groups**, and each group is one set of the offer — the
rulebook's "one of the following" or "any of the following":

* Ungrouped options form the carrier's *default group* — no row to create
  first, an author just adds options. It is **one-of**: a hire takes
  exactly one, the head of the list unasked.
* An ``OptionGroup`` is a further set, for a separate pick. ``choose``
  says how it works: ``ONE`` is another one-of (exactly one, head is the
  default); ``ANY`` is the rulebook's "may select any of the below
  options" — take any number, none by default.

Pricing is a sum: a hire is priced at ``profile.price`` plus the
built-ins' price plus every chosen set's price. Usually only one of
those carries the base number, and which one is the content manager's
choice — put it all on ``built_ins`` and leave the profile's own
``price`` at zero, or the other way round.

Picks that are genuinely entangled (the Sanctioner replaces its claw
and/or baton with *one* pick) stay one-of, enumerated as combinations
within their group — the content manager decides how to carve it up.
"""

from typing import TYPE_CHECKING

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower

from n26.core.constraints import NamesAnAssignable, exactly_one_of
from n26.library.models.base import Content

if TYPE_CHECKING:
    from django.db.models.fields.related_descriptors import RelatedManager

#: What a default assignment may name. Not profiles (a fighter cannot come
#: with a fighter — that is what OpAddsMiniature is for) and not injuries.
#: Collections are here because a profile's equipment list arrives the way
#: its kit does: in the built-ins, materialised at hire. A weapon profile
#: member is an extra ammo type for a weapon arriving in the same hire —
#: it materialises stacked on that weapon's assignment, mirroring
#: ``buy_weapon_profile``.
#: A slot is here so a thing can arrive already being asked — a fighter
#: entry that comes with the Gang Legacy choice open. A **pickable** is
#: deliberately absent: without its slot it shows nothing and does
#: nothing, so building one in could only be a mistake. To arrive with
#: the choice already made, name the slot and give it a starting pick
#: (``default_pickable``). An **asset** is here because an asset of a
#: held-one-each kind — a Settlement — arrives built into its campaign
#: type, on every gang that joins. An **asset table** is here for the same
#: reason: the core Territory table is built into its campaign type, and
#: an arbitrator opens a journal's table to one campaign by building it
#: into the campaign's additions.
DEFAULT_ASSIGNABLE_FIELDS = (
    "weapon",
    "weapon_profile",
    "wargear",
    "subtype",
    "skill",
    "rule",
    "hidden",
    "collection",
    "counter",
    "slot",
    "asset",
    "asset_table",
    "action",
    "rank_table",
)


class DefaultAssignmentSet(Content):
    """A named set of things an assignable comes with, free, at arrival.

    Materialised when the holder arrives — hired, founded or bought —
    and caused by the holder, so removing the holder takes the set's
    members along.
    """

    # Reverse relation created by DefaultAssignment.default_set.
    members: RelatedManager[DefaultAssignment]

    name = models.CharField(max_length=200)
    price: int
    price = models.PositiveIntegerField(  # ty: ignore[invalid-assignment]  # descriptor; the annotation is the stored int
        default=0,
        help_text=(
            "Credits this set adds to a hire. Options are priced "
            "absolutely, not as a delta: plain talons 0, razor-sharp 25."
        ),
    )

    class Meta:
        verbose_name = "default assignment set"
        verbose_name_plural = "default assignment sets"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="default_assignment_set_unique_per_pack"
            ),
        ]

    def __str__(self):
        return f"{self.name} (+{self.price}cr)" if self.price else self.name


class DefaultAssignment(NamesAnAssignable, Content):
    """One thing something always comes with, free, when it is acquired.

    A fighter entry comes with the weapons in its hands at hire, a skill
    it always knows, a counter's opening value, and its equipment list.
    A piece of wargear comes with whatever arrives with it: a beast with
    its claws. No choice is offered; a thing that may be swapped for
    something else is an option, not a built-in.
    """

    # Deliberately parallel to ``n26.Assignment`` — same mixin, same
    # ``assignable=`` constructor, same ``assignable`` property — because
    # that is exactly what it becomes at hire: one of these makes one of
    # those, free, caused by the membership. The permitted kinds differ,
    # and should: a player can be assigned a fighter profile, but a
    # profile cannot come with one — that is what ``OpAddsMiniature`` is
    # for. (A comment, not the docstring: the docstring is shown to
    # authors on the authoring pages.)
    ASSIGNABLE_FIELDS = DEFAULT_ASSIGNABLE_FIELDS

    #: The key assignable kinds use in their ``ATTACHMENT_ASKS`` to say
    #: which of this row's columns matter when they are the thing named
    #: (library/offers.py).
    attachment_context = "built-in"

    default_set = models.ForeignKey(
        DefaultAssignmentSet, on_delete=models.CASCADE, related_name="members"
    )
    weapon = models.ForeignKey(
        "library.Weapon",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    weapon_profile = models.ForeignKey(
        "library.WeaponProfile",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text=(
            "An extra ammo type for a weapon in the same hire — the "
            "Sanctioner's choke gas grenades for its launcher array."
        ),
    )
    wargear = models.ForeignKey(
        "library.Wargear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    subtype = models.ForeignKey(
        "library.Subtype",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    skill = models.ForeignKey(
        "library.Skill",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    rule = models.ForeignKey(
        "library.Rule",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    hidden = models.ForeignKey(
        "library.Hidden",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    collection = models.ForeignKey(
        "library.Collection",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    counter = models.ForeignKey(
        "library.Counter",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    slot = models.ForeignKey(
        "library.Slot",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    asset = models.ForeignKey(
        "library.Asset",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    asset_table = models.ForeignKey(
        "library.AssetTable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    action = models.ForeignKey(
        "library.Action",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    rank_table = models.ForeignKey(
        "library.RankTable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    amount = models.PositiveIntegerField(
        default=0,
        help_text='A counter\'s opening value — the 61 in "Starting XP 61".',
    )
    default_pickable = models.ForeignKey(
        "library.Pickable",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        help_text=(
            "A slot's starting pick — what the choice arrives already settled on."
        ),
    )
    gun_member = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
        help_text=(
            "The weapon member of this set that this extra profile rides — "
            "which gun the line lands under. Blank means the profile rides "
            "whatever matching weapon the acquirer already holds, the way "
            "an option set arms a gun the built-ins bring."
        ),
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "default assignment"
        verbose_name_plural = "default assignments"
        ordering = ["default_set", "position"]
        constraints = [
            models.CheckConstraint(
                condition=exactly_one_of(DEFAULT_ASSIGNABLE_FIELDS),
                name="default_assignment_exactly_one",
            ),
        ]

    def __str__(self):
        return str(self.assignable) if self.assignable else "nothing"

    def clean(self):
        super().clean()
        self._clean_gun_member()
        if self.default_pickable_id is None:
            return
        if self.slot_id is None:
            raise ValidationError(
                {
                    "default_pickable": (
                        "A starting pick belongs to a slot. Identify the "
                        "slot for this pick."
                    )
                }
            )
        if self.default_pickable.slot_type_id != self.slot.slot_type_id:
            raise ValidationError(
                {
                    "default_pickable": (
                        f"{self.default_pickable} belongs to "
                        f"{self.default_pickable.slot_type}, and "
                        f"{self.slot} offers {self.slot.slot_type} pickables."
                    )
                }
            )

    def _clean_gun_member(self):
        """The cross-row sense of a profile member's anchor, in words.

        Only this row knows both ends, so the database cannot say it:
        the anchor belongs to a weapon-profile member, names a weapon
        member of the same set, and that weapon is the profile's own.
        """
        if self.gun_member_id is None:
            return
        if self.weapon_profile_id is None:
            raise ValidationError(
                {
                    "gun_member": (
                        "Only an extra weapon profile rides a gun. This "
                        "member is not one, so it names no gun."
                    )
                }
            )
        if self.gun_member.default_set_id != self.default_set_id:
            raise ValidationError(
                {
                    "gun_member": (
                        f"{self.gun_member} belongs to another set. A "
                        "profile rides a gun of its own set."
                    )
                }
            )
        if self.gun_member.weapon_id is None:
            raise ValidationError(
                {"gun_member": (f"{self.gun_member} is not a weapon member.")}
            )
        if self.gun_member.archived:
            raise ValidationError(
                {
                    "gun_member": (
                        f"{self.gun_member} has been taken off "
                        f"{self.default_set.name}, so no acquisition brings "
                        f"that gun any more."
                    )
                }
            )
        if self.gun_member.weapon_id != self.weapon_profile.weapon_id:
            raise ValidationError(
                {
                    "gun_member": (
                        f"{self.weapon_profile} is a profile of "
                        f"{self.weapon_profile.weapon}, and "
                        f"{self.gun_member} brings a different weapon."
                    )
                }
            )

    @property
    def dependent_members(self):
        """Return weapon-profile members anchored to this weapon member."""
        return self.default_set.members.filter(archived=False, gun_member=self)


#: Which kinds may offer options. Narrow on purpose: a profile offers
#: them at hire, a wargear offers them when bought. Widening is one line
#: plus a migration, as with DEFAULT_ASSIGNABLE_FIELDS.
OPTION_CARRIER_FIELDS = ("profile", "wargear")


class OptionGroup(NamesAnAssignable, Content):
    """A further set of options, for a separate, additional pick.

    A Sanctioner chooses its melee weapon *and* may add grenades —
    two sets, prices adding up, instead of every combination written
    out. Most things need no set made at all: options created without
    one form the main pick-one set on their own.
    """

    # Reverse relation from Option.group.
    options: RelatedManager[Option]

    # The carrier is a union of one nullable key per kind — the same
    # shape ``Assignment`` and ``DefaultAssignment`` use, because
    # assignables are a mixin with no shared table. Both keys share a
    # related name, so ``thing.option_groups`` reads the same on a
    # profile and a wargear. (A comment, not the docstring: the
    # docstring is shown to authors on the authoring pages.)
    ASSIGNABLE_FIELDS = OPTION_CARRIER_FIELDS

    class Choose(models.TextChoices):
        #: Exactly one of the group's sets; the head of the list unasked.
        ONE = "one", "One of the following"
        #: "May select any of the below options" — any number, none unasked.
        ANY = "any", "Any of the following"
        #: The book's "may take one of the following": at most one, and
        #: none unasked — the alternatives exclude each other but taking
        #: neither is fine.
        ONE_OR_NONE = "one-or-none", "One of the following, or none"

    profile = models.ForeignKey(
        "library.Profile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="option_groups",
    )
    wargear = models.ForeignKey(
        "library.Wargear",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="option_groups",
    )
    name = models.CharField(
        max_length=200,
        verbose_name="Label (players never see this)",
        help_text=(
            'A label to tell sets apart on this page, e.g. "Extra '
            'grenades". Players never see it.'
        ),
    )
    choose = models.CharField(
        max_length=20,
        choices=Choose,  # ty: ignore[invalid-argument-type]  # TextChoices class; stubs want an iterable of pairs
        default=Choose.ONE,
        help_text=(
            "One of the following: the first option is taken unless the "
            "player picks another. Any of the following: none are taken "
            "unless the player adds them. One of the following, or none: "
            "at most one, and none unless the player picks it."
        ),
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "option group"
        verbose_name_plural = "option groups"
        ordering = ["position"]
        constraints = [
            models.CheckConstraint(
                condition=exactly_one_of(OPTION_CARRIER_FIELDS),
                name="option_group_exactly_one_carrier",
            ),
        ]

    def __str__(self):
        return f"{self.carrier}: {self.name}"

    @property
    def carrier(self):
        """The thing offering this set. Reads better than ``assignable``
        for a row that *belongs to* one rather than *names* one."""
        return self.assignable


class Option(NamesAnAssignable, Content):
    """One thing a player may pick when this is acquired.

    The name and the price are what the hire screen shows them.
    """

    # The set of things an option brings is named separately and only
    # for authors: set names are unique across a pack, so two profiles
    # both offering "As standard" would fight over one name — the verb
    # derives a set name from the carrier instead. (A comment, not the
    # docstring: the docstring is shown to authors on the authoring
    # pages.)
    ASSIGNABLE_FIELDS = OPTION_CARRIER_FIELDS

    profile = models.ForeignKey(
        "library.Profile",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="options",
    )
    wargear = models.ForeignKey(
        "library.Wargear",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="options",
    )
    name = models.CharField(
        max_length=200,
        help_text=(
            'What a player is offered, e.g. "As standard" or "with '
            'razor-sharp talons". This is the wording on the hire screen.'
        ),
    )
    group = models.ForeignKey(
        OptionGroup,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="options",
        verbose_name="Set",
        help_text=(
            "The set of options this joins. Blank is the main pick-one "
            "set: one of those is taken, the first unless the player "
            "chooses another."
        ),
    )
    default_set = models.ForeignKey(
        DefaultAssignmentSet, on_delete=models.PROTECT, related_name="offered_by"
    )
    position = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "option"
        verbose_name_plural = "options"
        ordering = ["position"]
        constraints = [
            models.CheckConstraint(
                condition=exactly_one_of(OPTION_CARRIER_FIELDS),
                name="option_exactly_one_carrier",
            ),
        ]

    def __str__(self):
        return f"{self.carrier}: {self.name}"

    @property
    def carrier(self):
        return self.assignable

    @property
    def price(self):
        """What taking this adds to the acquisition. Stored on the set,
        because a price is a property of the kit, and the same kit
        offered twice is priced the same both times."""
        return self.default_set.price

    def clean(self):
        if self.group_id and self.group.assignable != self.assignable:  # ty: ignore[missing-union-attribute]  # group_id is set, so the group row is present
            raise ValidationError({"group": "This group belongs to something else."})
