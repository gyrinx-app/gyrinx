"""
Default assignment models for content data.

This module contains:
- ContentFighterDefaultAssignment: Default equipment for fighters
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.utils.functional import cached_property
from simple_history.models import HistoricalRecords

from n23.models import CostMixin

from .base import Content
from .weapon import VirtualWeaponProfile


def sync_default_assignment_upgrades(assignment, upgrades):
    """Replace the assignment's upgrades, including pack-scoped rows.

    The relation's default manager hides pack upgrades, so ``set()`` cannot
    remove one that the form no longer has selected.
    """
    field = assignment._meta.get_field("upgrades_field")
    through = field.remote_field.through
    source = field.m2m_field_name()
    target = field.m2m_reverse_field_name()
    wanted = {getattr(upgrade, "pk", upgrade) for upgrade in upgrades}
    existing = set(
        through.objects.filter(**{source: assignment}).values_list(
            f"{target}_id", flat=True
        )
    )
    remove = existing - wanted
    add = wanted - existing
    if remove:
        through.objects.filter(
            **{source: assignment, f"{target}_id__in": remove}
        ).delete()
    if add:
        through.objects.bulk_create(
            [
                through(**{f"{source}_id": assignment.pk, f"{target}_id": pk})
                for pk in add
            ]
        )


class ContentFighterDefaultAssignment(CostMixin, Content):
    """
    Associates a fighter with a piece of equipment by default, including weapon profiles.
    """

    help_text = "Captures the default equipment assignments for a fighter."
    fighter = models.ForeignKey(
        "ContentFighter",
        on_delete=models.CASCADE,
        db_index=True,
        related_name="default_assignments",
    )
    equipment = models.ForeignKey(
        "ContentEquipment", on_delete=models.CASCADE, db_index=True
    )
    weapon_profiles_field = models.ManyToManyField(
        "ContentWeaponProfile",
        blank=True,
    )
    weapon_accessories_field = models.ManyToManyField(
        "ContentWeaponAccessory",
        blank=True,
    )
    upgrades_field = models.ManyToManyField(
        "ContentEquipmentUpgrade",
        blank=True,
        related_name="default_assignments",
        verbose_name="Upgrades",
        help_text="Upgrades that come with this equipment assignment.",
    )
    cost = models.IntegerField(
        default=0, help_text="You typically should not overwrite this."
    )
    history = HistoricalRecords()

    def is_weapon(self):
        return self.equipment.is_weapon()

    def all_profiles(self):
        """Return all profiles for the equipment, including the default profiles."""
        standard_profiles = self.standard_profiles_cached
        weapon_profiles = self.weapon_profiles_cached

        seen = set()
        result = []
        for p in standard_profiles + weapon_profiles:
            if p.id not in seen:
                seen.add(p.id)
                result.append(p)
        return result

    def standard_profiles(self):
        # Performance: this is better in Python because it avoids additional database queries when
        # prefetched.
        return [
            VirtualWeaponProfile(p, self._mods)
            for p in self.equipment.contentweaponprofile_set.all()
            if p.cost == 0
        ]

    @cached_property
    def standard_profiles_cached(self):
        return list(self.standard_profiles())

    def weapon_profiles(self):
        return [
            VirtualWeaponProfile(p, self._mods)
            for p in self.weapon_profiles_field.all()
        ]

    @cached_property
    def weapon_profiles_cached(self):
        return list(self.weapon_profiles())

    # Accessories

    def weapon_accessories(self):
        return list(self.weapon_accessories_field.all())

    @cached_property
    def weapon_accessories_cached(self):
        return self.weapon_accessories()

    # Mods

    @cached_property
    def _mods(self):
        accessories = self.weapon_accessories_cached
        mods = [m for a in accessories for m in a.modifiers.all()]
        mods += [m for u in self.upgrades_field.all() for m in u.modifiers.all()]
        return mods

    # Behaviour

    def __str__(self):
        return f"{self.fighter} – {self.name()}"

    def name(self):
        profiles_names = ", ".join(
            [profile.name for profile in self.weapon_profiles_cached]
        )
        return f"{self.equipment}" + (f" ({profiles_names})" if profiles_names else "")

    class Meta:
        verbose_name = "Default Equipment Assignment"
        verbose_name_plural = "Default Equipment Assignments"
        ordering = ["fighter__type", "equipment__name"]

    def clean(self):
        """
        Validation to ensure cost is not negative and that any weapon profiles
        are associated with the correct equipment.
        """
        if self.cost_int() < 0:
            raise ValidationError("Cost cannot be negative.")

        for profile in self.weapon_profiles_field.all():
            if profile.equipment != self.equipment:
                raise ValidationError("Weapon profiles must be for the same equipment.")

        # M2M rows exist only after the assignment is saved. The admin form
        # checks the submitted selection and sets this flag so a change of
        # equipment is not judged against the previous upgrades.
        if (
            not self.pk
            or not self.equipment_id
            or getattr(self, "_skip_saved_upgrade_check", False)
        ):
            return

        from .equipment import ContentEquipment, ContentEquipmentUpgrade

        # all_content() so a pack-scoped upgrade is still checked. The related
        # manager's default queryset hides pack rows.
        upgrades = list(
            ContentEquipmentUpgrade.objects.all_content().filter(
                default_assignments=self
            )
        )
        for upgrade in upgrades:
            if upgrade.equipment_id != self.equipment_id:
                raise ValidationError("Upgrades must be for the same equipment.")
        if (
            self.equipment.upgrade_mode == ContentEquipment.UpgradeMode.SINGLE
            and len(upgrades) > 1
        ):
            raise ValidationError("This equipment takes one upgrade.")
