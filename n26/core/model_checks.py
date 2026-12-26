"""Resolve an authored check on another fighter under the action's gang lock."""

from n26.core import fighter_check_results, model_treatment
from n26.core.card import build_gang_card
from n26.core.models import Assignment, LedgerEvent
from n26.core.operations import Refusal
from n26.core.promotions import _subtypes
from n26.core.status import Status
from n26.core.trading import computed_members
from n26.library.models import Dice, TreatModel


def definition(config):
    if isinstance(config, TreatModel):
        return model_treatment.definition(config)
    return {
        "type": str(config.model_type_id),
        "subtypes": sorted(
            str(key) for key in config.subtypes.values_list("pk", flat=True)
        ),
        "exclude_recovery": config.exclude_recovery,
        "stat": str(config.stat_id),
        **(
            {
                "results": [str(config.pass_result_id), str(config.fail_result_id)],
                "excluded_profiles": fighter_check_results.ids(
                    config.excluded_profiles
                ),
                "cycle_injuries": fighter_check_results.ids(config.cycle_injuries),
            }
            if config.pass_result_id
            else {}
        ),
        "counter": str(config.counter_id),
        "pass": config.pass_amount,
        "fail": config.fail_amount,
    }


def computed_roster(gang):
    return computed_members(gang, card=build_gang_card(gang, with_statlines=True))


def roster(record, config, *, folds=None):
    from n26.core.models import Miniature

    if folds is None:
        folds = computed_roster(record.gang)
    allowed = set(config.subtypes.values_list("pk", flat=True))
    patients = (
        Miniature.objects.select_related("membership__profile")
        .filter(
            membership__gang=record.gang,
            membership__archived=False,
            membership__profile__profile_type_id=config.model_type_id,
        )
        .exclude(pk=record.fighter_id)
        .exclude(status=Status.LEFT)
        .order_by("name", "pk")
    )
    if config.pass_result_id:
        patients = fighter_check_results.eligible(patients, record, config)
    else:
        patients = patients.exclude(status=Status.DEAD)
    if config.exclude_recovery:
        patients = patients.exclude(status=Status.RECOVERY)
    return [
        patient
        for patient in patients
        if patient.pk in folds
        and (
            not allowed
            or allowed & _subtypes(folds[patient.pk].card, folds[patient.pk])
        )
    ], folds


def candidates(record, config, *, folds=None):
    if isinstance(config, TreatModel):
        return list(
            model_treatment.candidates(record, config).select_related(
                "membership__profile"
            )
        ), None
    return roster(record, config, folds=folds)


def characteristic(fold, stat, actor):
    from n26.core.render import _shape_of, effective_cell_value

    primary = next(
        (node for node in fold.card.all_nodes() if node.is_primary_profile),
        None,
    )
    profile = primary.assignable if primary else None
    statline = getattr(profile, "statline", None)
    values = (
        {cell.statline_type_stat_id: cell.value for cell in statline.stats.all()}
        if statline
        else {}
    )
    if primary and profile:
        for column in _shape_of(profile, statline):
            if column.stat_id == stat.pk:
                raw, _, _ = effective_cell_value(
                    column,
                    values.get(column.pk, ""),
                    fold.changes_for,
                    fold.card.stat_overrides,
                    preserved_stats=primary.preserved_stats,
                )
                number = stat._as_int(str(raw).rstrip('"+').lstrip("+"))
                if number is not None:
                    return number
                break
    raise Refusal(f"Set {actor.name}’s {stat.full_name} on their card before rolling.")


def preview(record, config, terms):
    if isinstance(config, TreatModel):
        return model_treatment.preview(record, config, terms)
    patients, folds = roster(record, config)
    patient = next(
        (model for model in patients if str(model.pk) == terms.get("subject")), None
    )
    if patient is None:
        raise Refusal("Choose an eligible fighter from this gang.")
    return preview_check(record, config, patient, folds)


def preview_check(record, config, patient, folds):
    threshold = characteristic(folds[record.fighter_id], config.stat, record.fighter)
    if config.pass_result_id:
        return {
            "subject": str(patient.pk),
            "subject_name": patient.name,
            "patient": str(patient.pk),
            "patient_name": patient.name,
            "actor": record.fighter.name,
            "stat": config.stat.full_name,
            "threshold": threshold,
            "status_revision": patient.status_revision,
            "conflicts": fighter_check_results.ids(config.conflicting_actions),
            "branches": {
                "pass": fighter_check_results.branch(
                    record, patient, config.pass_result, fold=folds[patient.pk]
                ),
                "fail": fighter_check_results.branch(
                    record, patient, config.fail_result, fold=folds[patient.pk]
                ),
            },
        }
    from n26.core.action_records import _counter_assignment

    balance = _counter_assignment(
        record.gang, patient, config.counter, "fighter", record.action
    )
    before = balance.counter_value.value
    return {
        "subject": str(patient.pk),
        "subject_name": patient.name,
        "actor": record.fighter.name,
        "stat": config.stat.full_name,
        "threshold": threshold,
        "balance": str(balance.pk),
        "before": before,
        "counter": config.counter.name,
        "pass": config.pass_amount,
        "fail": config.fail_amount,
    }


def apply(op, record, config, target, dice):
    if isinstance(config, TreatModel):
        return model_treatment.apply(op, record, config, target, dice)
    rolled, faces = dice.roll(Dice.TWO_D6)
    passed = rolled <= target["threshold"]
    op.event(
        record.fighter,
        LedgerEvent.Kind.ROLLED,
        roll=rolled,
        dice=Dice.TWO_D6,
        action_record=record,
        note=config.stat.full_name,
    )
    if config.pass_result_id:
        branch = target["branches"]["pass" if passed else "fail"]
        fighter_check_results.apply(
            op,
            record,
            config.pass_result if passed else config.fail_result,
            target,
            branch,
        )
        return {
            "roll": rolled,
            "faces": faces,
            "passed": passed,
            "details": branch["details"],
            "status": branch.get("status"),
        }
    delta = config.pass_amount if passed else config.fail_amount
    balance = Assignment.objects.get(pk=target["balance"], gang_root=record.gang)
    after = op.tally(balance, delta, note=str(record.action), action_record=record)
    return {
        "roll": rolled,
        "faces": faces,
        "passed": passed,
        "after": after,
        "delta": after - target["before"],
    }


def roll_receipts(target, result):
    if not result or result["roll"] is None:
        return []
    roll = result["roll"]
    if not target.get("treatment"):
        return [
            {
                "total": roll,
                "dice": "2D6",
                "faces": result.get("faces", []),
                "description": f"{target['threshold']} or less passes the {target['stat']} check.",
            }
        ]
    if not target.get("care"):
        return [
            {
                "total": roll,
                "dice": "D6",
                "faces": [roll],
                "description": f"Treatment succeeds on {target['threshold']}+.",
            }
        ]
    modifier = target["units"]
    rolls = [
        {
            "total": roll,
            "dice": "D6",
            "faces": [roll],
            "modifier": modifier,
            "description": f"Treatment roll with {modifier:+} for supplies"
            if modifier
            else "Treatment roll",
        }
    ]
    if result["injury_roll"] is not None:
        face = result["injury_roll"] % 10
        rolls.append(
            {
                "total": face,
                "dice": "D6",
                "faces": [face],
                "description": f"{result['injury_roll']}: {result['injury']} (fixed tens die {target['tens']})",
            }
        )
    return rolls


def summary(target, result):
    if "treatment" in target:
        return model_treatment.summary(target, result)
    if "branches" in target:
        title = f"{target['actor']} will roll for {target['subject_name']}"
        description = f"Roll 2D6. A total of {target['threshold']} or less passes the {target['stat']} check."
        if result:
            return {
                "label": "",
                "passed": result["passed"],
                "title": f"{target['actor']}’s {target['stat']} check for {target['subject_name']}",
                "description": "",
                "details": result["details"],
                "meta": "",
            }
        groups = []
        for key, label in (("pass", "Pass"), ("fail", "Fail")):
            branch = target["branches"][key]
            preview = branch.get("preview", {"items": branch["details"]})
            groups.append({"result": key, "label": label, **preview})
        return {
            "label": "",
            "title": title,
            "description": description,
            "groups": groups,
            "meta": "",
        }
    if result:
        return {
            "label": "",
            "passed": result["passed"],
            "title": f"{target['actor']}’s {target['stat']} check",
            "description": "",
            "details": [f"Target: {target['subject_name']}"],
            "meta": "",
        }
    return {
        "label": "",
        "title": f"{target['actor']} will roll for {target['subject_name']}",
        "description": f"Roll 2D6. A total of {target['threshold']} or less passes the {target['stat']} check.",
        "groups": [
            {
                "label": key.title(),
                "result": key,
                "summary": f"{target['subject_name']} {target[key]:+d} {target['counter']}",
            }
            for key in ("pass", "fail")
        ],
        "meta": "",
    }
