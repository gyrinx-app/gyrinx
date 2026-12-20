"""Post-cycle action granted by the Escher Chymist Cult archetype."""

from django.core.exceptions import ValidationError
from django.db import transaction

from n26.core.status import Status
from n26.library import authoring
from n26.library.models import (
    Action,
    Hidden,
    Modifier,
    Pickable,
    Profile,
    Slot,
    Stat,
    Subtype,
)

NAME = "Death Rites"
BENEFITS = "Death Rites conversion benefits"


def _find(model, name, **filters):
    return (
        model.objects.in_default_pack()
        .unarchived()
        .live()
        .filter(name__iexact=name, **filters)
        .first()
    )


def _carrier():
    return _find(
        Pickable,
        "Chymist Cult",
        qualifier__in=("", "Escher archetype"),
        slot_type__name__iexact="Gang Archetype",
    )


def _destination():
    return _find(
        Profile,
        "Death-Maiden",
        qualifier="",
        gang_type__name__iexact="Escher",
        profile_type__name="Fighter",
    )


def foundation_modifiers():
    from django.db.models import Q

    query = Q(
        library_hidden_set__name=BENEFITS,
        library_hidden_set__qualifier="",
    )
    carrier = _carrier()
    if carrier:
        query |= Q(
            library_pickable_set=carrier,
            adds_assignable__action__name=NAME,
            targets_miniature__reach="every_model",
        )
    return Modifier.objects.in_default_pack().filter(query).distinct()


def check():
    action = _find(Action, NAME, qualifier="")
    configured = bool(
        action
        and action.outcomes.filter(
            outcome__model_check__pass_result__isnull=False,
            outcome__model_check__fail_result__isnull=False,
        ).exists()
    )
    carrier = _carrier()
    granted = bool(
        configured
        and carrier
        and carrier.modifiers.filter(
            adds_assignable__action=action, targets_miniature__reach="every_model"
        ).exists()
    )
    return int(bool(_find(Hidden, BENEFITS, qualifier=""))) + int(configured) + int(
        granted
    ), 3


@transaction.atomic
def create():
    from n26.library.standard_content import (
        _create_lasting_effect_tables,
        _create_medical_escort,
        _create_model_characteristics,
    )

    _create_model_characteristics()
    stats = Stat.objects.in_default_pack()
    effects = _find(Hidden, BENEFITS, qualifier="") or authoring.create_hidden(
        BENEFITS,
        [
            (
                authoring.targets_model(),
                authoring.ef_changes_stat(
                    stats.get(field_name="toughness"), "improve", 1
                ),
            )
        ],
    )
    destination = _destination()
    if not destination:
        # The catalogue import finishes this recipe once its destination exists.
        return
    action = _find(Action, NAME, qualifier="")
    if (
        action
        and not action.outcomes.filter(
            outcome__model_check__pass_result__isnull=False,
            outcome__model_check__fail_result__isnull=False,
        ).exists()
    ):
        raise ValidationError(
            "The existing Death Rites action uses a different outcome."
        )
    if not action:
        _create_lasting_effect_tables()
        escort = _find(Action, "Medical Escort", qualifier="")
        if not escort:
            _create_medical_escort()
            escort = _find(Action, "Medical Escort", qualifier="")
        injury_slot = _find(Slot, "Lasting Injury")
        injury_results = [
            member.pickable
            for member in injury_slot.picklist.available_members().select_related(
                "pickable"
            )
            if member.pickable.name in {"Critical Injury", "Memorable Death"}
        ]
        if len(injury_results) != 2:
            raise ValidationError(
                "The Lasting Injury table needs Critical Injury and Memorable Death before creating Death Rites."
            )
        success = authoring.fighter_check_result(
            profile=destination,
            clear_effect_type=injury_slot.slot_type,
            effects=effects,
            status=Status.ACTIVE,
        )
        failure = authoring.fighter_check_result(
            status=Status.DEAD, stash_equipment=True
        )
        check_model = authoring.model_check(
            destination.profile_type,
            stats.get(field_name="intelligence"),
            pass_result=success,
            fail_result=failure,
            require_target_selection=True,
            excluded_profiles=[destination],
            subtypes=[
                _find(Subtype, name) or authoring.create_subtype(name)
                for name in ("Leader", "Champion", "Ganger", "Prospect")
            ],
            cycle_injuries=injury_results,
            conflicting_actions=[escort],
            warn_patient_action=True,  # For workers reading the earlier outcome schema.
        )
        outcome = authoring.create_outcome(
            "Convert a fighter", check_model, fighter_details=[None]
        )
        action = authoring.create_action(
            NAME,
            "post_cycle",
            requires_ended_cycle=True,
            warn_selected_fighter_action=True,
            outcomes=[outcome],
            use_price=[{"payer": "gang", "resource": "credits", "amount": 60}],
        )
    carrier = _carrier()
    if (
        carrier
        and not carrier.modifiers.filter(
            adds_assignable__action=action, targets_miniature__reach="every_model"
        ).exists()
    ):
        authoring.modifier(
            "Death Rites for Chymist Cult fighters",
            authoring.targets_every_model(
                authoring.is_profile_type(destination.profile_type)
            ),
            authoring.ef_adds(action),
            attach_to=carrier,
        )


def grant_imported(created):
    relevant = any(
        (isinstance(row, Pickable) and row.name.casefold() == "chymist cult")
        or (isinstance(row, Profile) and row.name.casefold() == "death-maiden")
        for row in created
    )
    if relevant and _find(Hidden, BENEFITS, qualifier="") and _destination():
        create()
