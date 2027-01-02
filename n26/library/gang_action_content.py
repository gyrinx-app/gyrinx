"""Compile the gang branch of the action builder and read it back as a snapshot.

The builder supports one fixed change or one roll threshold. A failed check
has an empty ApplyChanges. Validate the stored graph again before a report
or a cycle accepts it, including changes made through other authoring pages.
"""

from django.core.exceptions import ValidationError
from django.db.models import F, Prefetch

from n26.library import authoring
from n26.library.models import (
    Action,
    ActionOutcome,
    ApplyChange,
    Dice,
    GangActionOptions,
    GangChange,
    Pickable,
    PicklistMember,
    RollResult,
    Slot,
)
from n26.library.roll_tables import DICE, check_intervals, validate_reward

# 2D3 uses two ordinary D3 rolls. It is not a new die for slot tables.
GANG_DICE = (*DICE, "2d3")


def role_picks():
    """A live hire policy distinguishes roles from hidden loadout choices."""
    slots = (
        Slot.objects.unarchived()
        .live()
        .filter(
            hidden=True,
            allow_dismissal=False,
            follows_status=False,
            mode=Slot.Mode.STANDARD,
            assigned_to=Slot.WillBeAssignedTo.BEARER,
            min_picks=1,
            max_picks=1,
            slot_type_id=F("picklist__slot_type_id"),
            picklist__archived=False,
            picklist__pack__archived=False,
            picklist__staged=False,
        )
    )
    return (
        PicklistMember.available_for_choices(slots.values("picklist_id"))
        .filter(
            pickable__record_only=False,
            pickable__hire_policy__archived=False,
            pickable__hire_policy__staged=False,
            pickable__slot_type_id=F("picklist__slot_type_id"),
        )
        .values("pickable_id")
    )


def roll_range(dice):
    if dice == "2d3":
        return (2, 6)
    if dice not in GANG_DICE:
        raise ValidationError("Choose the dice for this gang action.")
    totals = Dice.rolls(dice)
    return totals[0], totals[-1]


def _validate_change(change, timing, target):
    kind = GangChange.Kind
    if change.kind not in kind.values:
        raise ValidationError("Choose a gang change.")
    if change.kind == kind.PAY and timing != Action.Timing.REWARDS:
        raise ValidationError(
            "Only battle rewards can deduct a payment from battle earnings."
        )
    if change.kind == kind.REMINDER and timing != Action.Timing.WRAP_UP:
        raise ValidationError("Set a reminder during battle wrap-up.")
    if change.kind == kind.RECOVER and target != GangActionOptions.Target.RECOVERING:
        raise ValidationError("Choose fighters in Recovery before clearing Recovery.")
    if change.kind == kind.RECOVERY and target != GangActionOptions.Target.PARTICIPANT:
        raise ValidationError("Choose a participant to enter Recovery.")
    if (
        change.kind in (kind.PAY, kind.CREDITS)
        and not 1 <= change.amount <= 2_147_483_647 // 12
    ):
        raise ValidationError("Enter a positive credit amount up to 178956970.")


def saved_roles(action):
    """Keep a saved restriction even if the role is no longer offered.

    Another builder may have replaced the options since this action was
    loaded. Only a still-linked row can supply a saved role.
    """
    if not action:
        return {}
    options = (
        GangActionOptions.objects.filter(pk=action.gang_options_id, action=action)
        .select_related("participant_role", "target_role")
        .first()
    )
    if not options:
        return {}
    return {
        "participantRole": options.participant_role,
        "targetRole": options.target_role,
    }


def compile_action(draft, *, name, choice, integer, editing=None, version=None):
    """Build the same Outcome and RollResult records used by fighter actions."""
    from n26.flags import ALLIANCES, switched_on

    if not switched_on(ALLIANCES):
        raise ValidationError("Gang actions are not available yet.")
    fields = {
        "subject",
        "name",
        "timing",
        "condition",
        "participantRole",
        "target",
        "targetRole",
        "optional",
        "dice",
        "minimum",
        "change",
        "amount",
    }
    if draft.keys() - fields:
        raise ValidationError(
            "Gang actions cannot include fighter settings or extra outcomes."
        )
    timing = draft.get("timing")
    optional = draft.get("optional", False)
    if not isinstance(optional, bool):
        raise ValidationError("Choose whether the gang may skip the result.")

    current_roles = saved_roles(editing)

    def role(key):
        if not draft.get(key):
            return None
        saved = current_roles.get(key)
        if saved and str(saved.pk) == draft[key]:
            return saved
        pick = choice(Pickable, draft[key], "recruitment role")
        if not role_picks().filter(pickable=pick).exists():
            raise ValidationError("Choose a recruitment role.")
        return pick

    shared = {"pack": editing.pack} if editing else {}
    options = authoring.gang_action_options(
        condition=draft.get("condition", "always"),
        participant_role=role("participantRole"),
        target=draft.get("target", "gang"),
        target_role=role("targetRole"),
        optional=optional,
        **shared,
    )
    kind = draft.get("change")
    amount = integer(draft.get("amount", 0), "credits")
    change = authoring.gang_change(kind, amount, **shared)
    _validate_change(change, timing, options.target)
    dice = draft.get("dice", "")
    if dice == "":
        if draft.get("minimum") not in (None, "", "1", 1):
            raise ValidationError("Choose dice before setting a minimum roll.")
        operation = authoring.apply_changes(change, **shared)
    else:
        low, high = roll_range(dice)
        minimum = integer(draft.get("minimum", low), "minimum roll", minimum=low)
        if minimum > high:
            raise ValidationError("Choose a minimum the dice can reach.")
        bands = []
        if minimum > low:
            bands.append(
                (
                    "No change",
                    [{"low": None, "high": minimum - 1}],
                    [],
                    "",
                    None,
                    None,
                    "failure",
                )
            )
        bands.append(
            (
                GangChange.Kind(kind).label,
                [{"low": minimum if minimum > low else None, "high": None}],
                [(change, "", False)],
                "",
                None,
                None,
                "success" if minimum > low else "",
            )
        )
        operation = authoring.roll_for_result(
            dice, [], bands, subject=Action.Subject.GANG, **shared
        )
    if editing:
        return authoring.replace_gang_action(
            editing,
            version=version,
            name=name,
            timing=timing,
            options=options,
            operation=operation,
        )
    return authoring.create_action(
        name,
        timing,
        subject=Action.Subject.GANG,
        gang_options=options,
        outcomes=[authoring.create_outcome(name, operation)],
    )


def with_definitions(actions):
    """Load all participating actions in a fixed number of queries."""
    changes = ApplyChange.objects.select_related("gang_change")
    results = RollResult.objects.select_related("effects").prefetch_related(
        Prefetch("effects__changes", queryset=changes)
    )
    links = ActionOutcome.objects.select_related(
        "outcome__apply_changes", "outcome__roll_for_result"
    ).prefetch_related(
        Prefetch("outcome__apply_changes__changes", queryset=changes),
        Prefetch("outcome__roll_for_result__results", queryset=results),
    )
    return actions.select_related("gang_options").prefetch_related(
        "use_price",
        "usable_by_profile_types",
        "usable_by_subtypes",
        "usable_by_profiles",
        Prefetch("outcomes", queryset=links),
    )


def _changes(effects, action):
    values = []
    for entry in effects.changes.all():
        change = entry.gang_change
        validate_reward(
            change,
            entry.reward_dice,
            entry.for_participant,
            None,
            None,
            subject=Action.Subject.GANG,
        )
        _validate_change(change, action.timing, action.gang_options.target)
        values.append({"kind": change.kind, "amount": change.amount})
    return values


def _rolled(table, action):
    if (
        table.adjustments
        or table.gang_picklist_id
        or table.participant_action_id
        or table.match_when_id
        or table.match_slot_type_id
        or table.fixed_match
    ):
        raise ValidationError("Choose a roll without fighter choices or adjustments.")
    low, high = roll_range(table.dice)
    intervals = []
    results = []
    for result in table.results.all():
        if (
            result.gang_effect
            or result.replacement_profile_id
            or result.replacement_rolls
            or result.boon_type_id
            or len(result.bands) != 1
        ):
            raise ValidationError("Choose a gang result with one roll range.")
        band = result.bands[0]
        if (
            not isinstance(band, dict)
            or set(band) != {"low", "high"}
            or any(
                value is not None
                and (type(value) is not int or not low <= value <= high)
                for value in band.values()
            )
        ):
            raise ValidationError("Check the roll range for each gang result.")
        intervals.append((band["low"] or -float("inf"), band["high"] or float("inf")))
        results.append(
            {
                "name": result.name,
                "bands": result.bands,
                "changes": _changes(result.effects, action),
            }
        )
    check_intervals(intervals)
    results.sort(key=lambda result: result["bands"][0]["low"] or 0)
    if len(results) > 2 or (len(results) == 2 and results[0]["changes"]):
        raise ValidationError("Use a single minimum roll for this gang action.")
    return results


def definition(action):
    """The JSON-safe accepted terms, independent of future library edits."""
    if action.subject != Action.Subject.GANG:
        raise ValidationError("Choose a gang action.")
    action.validate_subject()
    if (
        action.use_price.exists()
        or action.usable_by_profile_types.exists()
        or action.usable_by_subtypes.exists()
        or action.usable_by_profiles.exists()
    ):
        raise ValidationError(
            "Remove fighter restrictions and prices from this gang action."
        )
    links = list(action.outcomes.all())
    if len(links) != 1 or links[0].additional_use or links[0].eligibility_counter_id:
        raise ValidationError(
            "A gang action needs one outcome without a fighter allowance."
        )
    outcome = links[0].outcome
    options = action.gang_options
    dice = ""
    if outcome.roll_for_result_id:
        table = outcome.roll_for_result
        dice = table.dice
        results = _rolled(table, action)
    elif outcome.apply_changes_id:
        results = [
            {
                "name": outcome.name,
                "bands": [{"low": None, "high": None}],
                "changes": _changes(outcome.apply_changes, action),
            }
        ]
    else:
        raise ValidationError("Choose a fixed or rolled gang outcome.")
    if len(results[-1]["changes"]) != 1:
        raise ValidationError("Choose one change for the gang action.")
    return {
        "id": str(action.pk),
        "foundation": action.foundation_key,
        "version": str(action.modified),
        "name": action.name,
        "timing": action.timing,
        "condition": options.condition,
        "participantRole": str(options.participant_role_id or ""),
        "target": options.target,
        "targetRole": str(options.target_role_id or ""),
        "optional": options.optional,
        "dice": dice,
        "results": results,
    }


def builder_version(action, *, lock=False):
    """Bind a draft to every record the builder will replace or detach.

    Editors of an outcome or a roll table can save without touching the Action.
    During replacement, take their row locks before reading each set of links.
    """
    import json
    from hashlib import sha256

    from n26.library.models import ApplyChanges, Outcome, RollForResult

    parts = [
        action.pk,
        action.modified,
        action.name,
        action.timing,
        action.gang_options_id,
    ]

    def read(rows):
        if lock:
            rows = rows.select_for_update()
        values = list(rows.order_by("pk").values())
        parts.append(values)
        return values

    read(GangActionOptions.objects.filter(pk=action.gang_options_id))
    links = read(ActionOutcome.objects.filter(action=action))
    outcomes = read(Outcome.objects.filter(pk__in=[row["outcome_id"] for row in links]))
    tables = [
        row["roll_for_result_id"] for row in outcomes if row["roll_for_result_id"]
    ]
    read(RollForResult.objects.filter(pk__in=tables))
    results = read(RollResult.objects.filter(table_id__in=tables))
    effects = [row["apply_changes_id"] for row in outcomes if row["apply_changes_id"]]
    effects.extend(row["effects_id"] for row in results)
    read(ApplyChanges.objects.filter(pk__in=effects))
    changes = read(ApplyChange.objects.filter(apply_changes_id__in=effects))
    read(GangChange.objects.filter(pk__in=[row["gang_change_id"] for row in changes]))
    return sha256(json.dumps(parts, default=str, sort_keys=True).encode()).hexdigest()


def builder_draft(action):
    snapshot = definition(action)
    del snapshot["id"], snapshot["version"], snapshot["foundation"]
    result = snapshot.pop("results")[-1]
    change = result["changes"][0]
    dice = snapshot["dice"]
    return {
        **snapshot,
        "subject": "gang",
        "minimum": result["bands"][0]["low"] or (roll_range(dice)[0] if dice else 1),
        "change": change["kind"],
        "amount": change["amount"],
    }
