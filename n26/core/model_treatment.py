"""A D6 treatment resolves the selected fighter's condition and lasting effects."""

from django.db.models import Exists, OuterRef

from n26.core import medical_care
from n26.core.models import Assignment, LedgerEvent, Miniature
from n26.core.operations import Refusal
from n26.core.status import Status
from n26.library.models import Dice, Modifier


def definition(config):
    return {
        **(
            {"care": medical_care.definition(config.medical_care)}
            if config.medical_care_id
            else {}
        ),
        "model_type": str(config.model_type_id),
        "slot_type": str(config.slot_type_id),
        "threshold": config.threshold,
        "recover_critical": config.recover_critical,
        "restrict_profiles": config.restrict_profiles,
        "profiles": sorted(
            str(key) for key in config.profiles.values_list("pk", flat=True)
        ),
    }


def candidates(record, config):
    models = (
        Miniature.objects.filter(
            membership__archived=False,
            membership__gang_id=record.gang_id,
            membership__profile__profile_type_id=config.model_type_id,
        )
        .exclude(pk=record.fighter_id)
        .exclude(status=Status.DEAD)
    )
    if config.medical_care_id:
        models = models.filter(status=Status.CRITICAL)
    if config.restrict_profiles:
        models = models.filter(membership__profile__in=config.profiles.all())
    return models.order_by("name", "pk")


def choices(record, config):
    return [
        (str(key), name)
        for key, name in candidates(record, config).values_list("pk", "name")
    ]


def lasting_effects(record, config, patient):
    return (
        Assignment.objects.filter(
            gang_root_id=record.gang_id,
            miniature_root=patient,
            archived=False,
            removes=False,
            chosen_for__archived=False,
            pickable__record_only=False,
            pickable__slot_type_id=config.slot_type_id,
        )
        .select_related("pickable")
        .annotate(
            critical_effect=Exists(
                Modifier.objects.filter(
                    library_pickable_set=OuterRef("pickable_id"),
                    op_sets_status__status=Status.CRITICAL,
                )
            )
        )
        .order_by("pk")
    )


def preview(record, config, terms):
    selected = terms.get("subject")
    patient = next(
        (
            patient
            for patient in candidates(record, config)
            if str(patient.pk) == selected
        ),
        None,
    )
    if patient is None:
        raise Refusal("Choose an eligible fighter from this gang.")
    if config.medical_care_id:
        return medical_care.preview(record, config, patient, terms)
    automatic = config.recover_critical and patient.status == Status.CRITICAL
    effects = lasting_effects(record, config, patient)
    if automatic:
        effects = effects.filter(critical_effect=True)
    return {
        "treatment": True,
        "subject": str(patient.pk),
        "subject_name": patient.name,
        "actor": record.fighter.name,
        "status": patient.status,
        "status_revision": patient.status_revision,
        "automatic": automatic,
        "threshold": config.threshold,
        "effects_to_heal": [
            {"key": str(row.pk), "name": row.pickable.name} for row in effects
        ],
    }


def apply(op, record, config, target):
    if config.medical_care_id:
        return medical_care.apply(op, record, config, target)
    patient = candidates(record, config).get(pk=target["subject"])
    rolled = None
    if not target["automatic"]:
        rolled = Dice.roll(Dice.D6)
        op.event(
            record.fighter,
            LedgerEvent.Kind.ROLLED,
            roll=rolled,
            dice=Dice.D6,
            action_record=record,
            note=str(record.action),
        )
    success = rolled is None or rolled >= target["threshold"]
    if success:
        keys = [row["key"] for row in target["effects_to_heal"]]
        for effect in lasting_effects(record, config, patient).filter(pk__in=keys):
            op.remove(effect, action_record=record, before_pick=effect)
        op.set_status(
            patient, Status.RECOVERY, note=str(record.action), action_record=record
        )
    return {"roll": rolled, "success": success}


def summary(target, result):
    if target.get("care"):
        return medical_care.summary(target, result)
    patient = target["subject_name"]
    threshold = target["threshold"]
    injuries = [row["name"] for row in target["effects_to_heal"]]
    if result is not None:
        title = (
            f"{patient} went into Recovery"
            if result["success"]
            else f"{patient}’s treatment had no effect"
        )
        description = (
            f"D6 rolled {result['roll']}. A {threshold}+ was needed."
            if result["roll"] is not None
            else "The fighter was critically injured and recovered without a roll."
        )
        return {
            "label": "",
            "title": title,
            "description": description,
            "details": [f"Removed · {name}" for name in injuries]
            if result["success"]
            else [],
            "meta": "",
        }
    description = f"On a {threshold}+ on a D6, remove lasting injuries and put {patient} into Recovery. A lower roll leaves their card unchanged."
    if target["automatic"]:
        description = f"{patient} is critically injured. They will go into Recovery without rolling."
    return {
        "label": "",
        "title": f"{target['actor']} will tend {patient}",
        "description": description,
        "details": injuries,
        "meta": "",
    }
