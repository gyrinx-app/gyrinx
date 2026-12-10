"""Foundation data for the Furnace Brutes' post-cycle action."""

from django.core.exceptions import ValidationError
from django.db import transaction

from n26.library import authoring
from n26.library.models import (
    Action,
    Category,
    Modifier,
    Pickable,
    ProfileType,
    Section,
    Stat,
    Trait,
)

NAME = "Enhance Weapon"


def _find(model, name, **filters):
    return (
        model.objects.in_default_pack()
        .unarchived()
        .filter(name__iexact=name, **filters)
        .first()
    )


def _trait(name, annotation=""):
    return _find(
        Trait, name, annotation=annotation, qualifier=""
    ) or authoring.create_trait(name, annotation)


def _grants(carrier, action):
    return carrier.modifiers.filter(
        adds_assignable__action=action,
        targets_miniature__reach="every_model",
        targets_miniature__is_profile_type__profile_types__name="Fighter",
    )


def carrier():
    return _find(
        Pickable,
        "Furnace Brutes",
        qualifier="",
        slot_type__name__iexact="Gang Archetype",
    )


def foundation_grants():
    source = carrier()
    action = _find(Action, NAME, qualifier="")
    if not action or not source:
        return Modifier.objects.none()
    return _grants(source, action)


def check():
    action = _find(Action, NAME, qualifier="")
    if (
        not action
        or not action.outcomes.filter(outcome__improve_weapon__isnull=False).exists()
    ):
        return 0, 2
    return 1 + int(foundation_grants().exists()), 2


def _grant(action, carrier):
    if carrier and not _grants(carrier, action).exists():
        fighter = _find(ProfileType, "Fighter")
        authoring.modifier(
            "Enhance Weapon for Furnace Brutes fighters",
            authoring.targets_every_model(authoring.is_profile_type(fighter)),
            authoring.ef_adds(action),
            attach_to=carrier,
        )


def grant_imported(created):
    if any(
        isinstance(item, Pickable) and item.name.casefold() == "furnace brutes"
        for item in created
    ):
        action = _find(Action, NAME, qualifier="")
        if action and check()[0]:
            _grant(action, carrier())


def _stat_modifier(stat):
    return Modifier.objects.in_default_pack().unarchived().filter(
        staged=False,
        targets_attached_weapon__isnull=False,
        changes_stat__stat=stat,
        changes_stat__mode="improve",
        changes_stat__amount=1,
    ).first() or authoring.modifier(
        f"Improve weapon {stat.full_name} by 1",
        authoring.targets_attached_weapon(),
        authoring.ef_changes_stat(stat, "improve", 1),
    )


def _add_trait(trait):
    return Modifier.objects.in_default_pack().unarchived().filter(
        staged=False,
        targets_attached_weapon__isnull=False,
        adds_assignable__trait=trait,
    ).first() or authoring.modifier(
        f"Add {trait} to a weapon",
        authoring.targets_attached_weapon(),
        authoring.ef_adds(trait),
    )


@transaction.atomic
def create():
    from n26.library.standard_content import (
        _create_model_characteristics,
        _create_weapon_characteristics,
    )

    action = _find(Action, NAME, qualifier="")
    if action is None:
        _create_model_characteristics()
        _create_weapon_characteristics()
        rule = authoring.improve_weapon(NAME, 5)
        # The catalogue has identically named categories in both sections.
        for category_name in ("Primitive weapons", "Repurposed tools"):
            categories = []
            for section_name in ("Close combat weapons", "Ranged weapons"):
                section = _find(Section, section_name) or authoring.create_section(
                    section_name
                )
                categories.append(
                    _find(Category, category_name, section=section)
                    or authoring.create_category(section, category_name)
                )
            conditions = [authoring.in_categories(*categories)]
            if category_name == "Repurposed tools":
                conditions.append(authoring.has_traits(_trait("Melee")))
            rule.selectors.add(authoring.targets_weapons(*conditions))
        heavy, unwieldy, paired = (
            _trait(name) for name in ("Heavy", "Unwieldy", "Paired")
        )
        stats = Stat.objects.in_default_pack()
        for pos, (name, traits, add) in enumerate(
            [
                ("Lethality", [unwieldy], unwieldy),
                ("Strength", [heavy, paired], heavy),
                ("Armour Piercing", [], None),
            ]
        ):
            stat = stats.get(full_name=name)
            mods = [_stat_modifier(stat)]
            if add:
                mods.append(_add_trait(add))
            authoring.weapon_improvement(
                rule,
                f"Improve {name}",
                pos,
                mods,
                excluded_traits=traits,
                minimum_stat=None if add else stat,
                minimum_value=0 if add else -2,
            )
        for pos, name in enumerate(["Concussive", "Knockback"], 3):
            improvement = authoring.weapon_improvement(
                rule,
                name,
                pos,
                first_rank_requires=heavy if name == "Knockback" else None,
            )
            for level, threshold in enumerate(("6+", "5+", "4+")):
                authoring.weapon_improvement_rank(
                    improvement, _trait(name, threshold), level
                )
        action = authoring.create_action(
            NAME,
            "post_cycle",
            requires_ended_cycle=True,
            outcomes=[authoring.create_outcome("Improve a weapon", rule)],
        )
        authoring.add_action_price_component(action, "credits", "gang", 10)
    if not check()[0]:
        raise ValidationError(
            "The existing Enhance Weapon action has a different outcome."
        )
    _grant(action, carrier())
