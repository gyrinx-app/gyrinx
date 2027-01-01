from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from n26.library.models.assignable import (
    Assignable,
    Counter,
    Family,
    Optioned,
    Subtype,
    exclusive_has_no_trade_points,
)
from n26.library.models.base import Content
from n26.library.models.collection import Collection
from n26.library.models.gang_type import GangType
from n26.library.models.statline import Statline, StatlineType
from n26.library.offers import Suggest

#: The core profile types. Other model classifications use subtypes.
TYPE_NAMES = ("Fighter", "Vehicle")


class ProfileType(Content):
    """A model's Type: **Fighter or Vehicle**, and nothing else.

    The rules are closed about this: every model has a Type, which is
    Fighter or Vehicle, plus any number of Subtypes (Beast, Flying,
    Leader, Specialist and the rest). Ganger, Champion and Leader are
    *Subtypes*, and a Chaos Spawn or a sentry gun is a Fighter or a
    Vehicle like anything else. So there are exactly two of these rows,
    created as standard content and never authored by hand.

    Each fixes the shape of the statline its profiles carry.
    """

    family = Family.FOUNDATION
    modifiers = models.ManyToManyField(
        "library.Modifier",
        blank=True,
        related_name="library_profiletype_set",
        help_text="Applies to every model whose primary profile has this type.",
    )

    name = models.CharField(
        max_length=200,
        choices=[(name, name) for name in TYPE_NAMES],
        help_text="Fighter or Vehicle.",
    )
    statline_type = models.ForeignKey(
        StatlineType, on_delete=models.PROTECT, related_name="profile_types"
    )

    class Meta:
        verbose_name = "profile type"
        verbose_name_plural = "profile types"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="profile_type_unique_per_pack"
            ),
            # The closed set, enforced where it cannot be argued with:
            # everything else a model might be called is a Subtype.
            models.CheckConstraint(
                condition=models.Q(name__in=TYPE_NAMES),
                name="profile_type_is_fighter_or_vehicle",
            ),
        ]

    def __str__(self):
        return self.name


class Profile(Content, Assignable, Optioned):
    """A fighter or vehicle entry — the thing a model is hired as.

    Assignable: hiring is a gang-hosted assignment naming a profile, and
    a Venator's Legacy is a second profile assignment on the model. Its
    statline shape follows its profile type, and it takes option sets.
    """

    family = Family.GANG
    # Reverse one-to-one created by Statline.profile. Nothing is assigned here.
    statline: Statline

    #: What a new profile usually comes with, offered on its create
    #: page as a quick build-out (library/offers.py). The class
    #: reference is the validation: a kind that does not exist cannot
    #: be written down, and one built-ins cannot name fails the guard.
    #: Blank on the form means skipped.
    SUGGESTED_BUILT_INS = (
        Suggest("Starting XP", Counter, named="XP"),
        Suggest("Equipment list", Collection),
        Suggest("Subtypes", Subtype, many=True),
    )

    # The inherited price covers the fighter before built-in and option-set prices.
    # reference_price combines the amounts charged by hiring.

    profile_type = models.ForeignKey(
        ProfileType, on_delete=models.PROTECT, related_name="profiles"
    )
    gang_type = models.ForeignKey(
        GangType,
        on_delete=models.PROTECT,
        related_name="profiles",
        help_text="The kind of gang this profile belongs to. Every profile has one.",
    )
    hireable = models.BooleanField(
        default=True,
        verbose_name="Offered for hire",
        help_text=(
            "Untick for a model nobody hires directly — one that arrives "
            "when something else brings it, a pet behind its collar. An "
            "“adds a model” effect can still bring it in."
        ),
    )
    # ``built_ins`` comes from the Assignable mixin: coming with things is
    # a property of anything acquirable, not of profiles alone. A mount
    # comes with its guns; a gang type comes with its equipment list.

    class Meta:
        verbose_name = "profile"
        verbose_name_plural = "profiles"
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "pack",
                Lower("name"),
                Lower("qualifier"),
                name="profile_unique_per_pack",
            ),
            exclusive_has_no_trade_points("profile"),
            # The floor, where an importer cannot step over it. ``clean``
            # says the same thing in words for an author filling a form;
            # this is what holds when nothing calls it.
            models.CheckConstraint(
                condition=models.Q(price__gte=0),
                name="profile_price_is_not_below_zero",
            ),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        """A fighter is never priced below nothing.

        The shared price column is signed, because some of what a model
        carries makes it worth less than it was. Being hired is not one of
        those: nobody is paid to take a fighter on, and a negative here
        would be an author's slip rather than a rule.
        """
        super().clean()
        if self.price < 0:
            raise ValidationError({"price": "A fighter's price cannot be below zero."})

    @property
    def statline_type(self):
        """The statline shape this profile's type calls for."""
        return self.profile_type.statline_type

    @property
    def has_statline(self):
        return hasattr(self, "statline")

    def stats(self):
        """``{field_name: formatted value}``, or ``{}`` if none is defined."""
        return self.statline.as_dict() if self.has_statline else {}


class FighterGroup(Content):
    """Recruit several fighters together. Add profiles before putting the group live."""

    family = Family.GANG
    name = models.CharField(max_length=200)

    class Meta:
        ordering = ["name", "pk"]
        constraints = [
            models.UniqueConstraint(
                "pack", Lower("name"), name="fighter_group_name_per_pack"
            ),
        ]

    def check_complete(self):
        """A missing profile must never silently reduce the group."""
        if self.archived or self.pack.archived:
            raise ValidationError("This group is archived.")
        roster = list(
            FighterGroupLine.objects.filter(group=self, archived=False).select_related(
                "profile__pack", "pack"
            )
        )
        if not roster:
            raise ValidationError("Add a fighter before putting the group live.")
        for line in roster:
            if (
                line.staged
                or line.pack.archived
                or line.profile.archived
                or line.profile.pack.archived
                or line.profile.staged
            ):
                raise ValidationError(
                    f"Choose a live profile for {line.profile} or remove it from the group."
                )

    def __str__(self):
        return self.name


class FighterGroupLine(Content):
    """Each copy chooses its own starting equipment from this profile."""

    group = models.ForeignKey(
        FighterGroup, on_delete=models.CASCADE, related_name="lines"
    )
    profile = models.ForeignKey(
        Profile, on_delete=models.PROTECT, related_name="group_lines"
    )
    position = models.PositiveIntegerField(
        default=0, help_text="Lower numbers appear first."
    )
    quantity = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
        help_text="How many fighters use this profile.",
    )

    class Meta:
        ordering = ["position", "pk"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gte=1),
                name="fighter_group_positive_quantity",
            ),
        ]

    def __str__(self):
        return f"{self.quantity} × {self.profile}"
