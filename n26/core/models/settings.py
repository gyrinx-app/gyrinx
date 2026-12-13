"""Register typed setting models under stable keys.

The decorator stores group_key and applies_to on each class. Import each
model from models/__init__.py so its decorator runs and registers it in
SETTING_GROUPS. New setting kinds require a model and migration.
"""

from typing import TYPE_CHECKING, Self

from django.db import models
from ulid import ULID

from gyrinx.typed_manager import ModelObjects
from n26.core.models.abstract import Base

# Library models import n26.core.models, so a runtime import cycles.
if TYPE_CHECKING:
    from n26.library.models.defaults import DefaultAssignmentSet

SETTING_GROUPS = {}


def setting_group(key, applies_to):
    def decorate(cls):
        cls.group_key = key
        cls.applies_to = applies_to
        SETTING_GROUPS[key] = cls
        return cls

    return decorate


@setting_group("profile-role", "assignment")
class ProfileRole(Base):
    objects: ModelObjects[Self]

    class Role(models.TextChoices):
        PRIMARY = "primary", "Primary"
        LEGACY = "legacy", "Legacy"

    assignment = models.OneToOneField(
        "n26.Assignment", on_delete=models.CASCADE, related_name="profile_role"
    )
    role = models.CharField(max_length=20, choices=Role, default=Role.PRIMARY)
    # A conversion grants the new profile's rules, subtypes and equipment lists.
    # Later built-in propagation must also preserve the fighter's existing kit and XP.
    converted_from = models.ForeignKey(
        "library.Profile",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
    )

    class Meta:
        verbose_name = "profile role"
        verbose_name_plural = "profile roles"

    def __str__(self):
        return f"{self.assignment.assignable}: {self.get_role_display()}"


@setting_group("chosen-option", "assignment")
class ChosenProfileOption(Base):
    """One option a hire took, recorded on the membership.

    Derivable from which default assignments exist, but stored so display
    can show the option's name directly and a later edit can read the
    previous option. One row per set taken.
    """

    objects: ModelObjects[Self]

    default_set: DefaultAssignmentSet

    assignment = models.ForeignKey(
        "n26.Assignment", on_delete=models.CASCADE, related_name="chosen_options"
    )
    default_set = models.ForeignKey(
        "library.DefaultAssignmentSet", on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        verbose_name = "chosen option"
        verbose_name_plural = "chosen options"
        constraints = [
            models.UniqueConstraint(
                "assignment", "default_set", name="chosen_option_unique"
            ),
        ]

    def __str__(self):
        return str(self.default_set)


@setting_group("counter-value", "assignment")
class CounterValue(Base):
    """The running value of one counter assignment.

    User changes go through ``op.tally``, which records a ledger event.
    Hiring and cloning also create it.
    """

    objects: ModelObjects[Self]

    assignment = models.OneToOneField(
        "n26.Assignment", on_delete=models.CASCADE, related_name="counter_value"
    )
    # Django creates this column from the foreign key. Nothing is assigned here.
    assignment_id: ULID
    value = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "counter value"
        verbose_name_plural = "counter values"

    def __str__(self):
        return f"{self.assignment.assignable}: {self.value}"
