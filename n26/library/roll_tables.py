"""Compile named action results with shared, ordered changes."""

from django.core.exceptions import ValidationError

from n26.library.models import (
    Action,
    Counter,
    CounterChange,
    Dice,
    GangChange,
    GiveGangCredits,
    Pickable,
    Picklist,
    Profile,
    RollResult,
    SlotType,
)
from n26.write_pause import guarded_write

DICE = (Dice.D3, Dice.D6, Dice.TWO_D6)


def validate_reward(
    change, dice, participant, previous, replacement, *, subject="fighter"
):
    """Only these changes can run inline with the roll, without a new decision."""
    if subject == Action.Subject.GANG:
        if (
            not isinstance(change, GangChange)
            or dice
            or participant
            or previous
            or replacement
        ):
            raise ValidationError("Choose a gang change for this result.")
        return
    if not isinstance(change, (GiveGangCredits, CounterChange)):
        raise ValidationError("Choose a counter or credit change for a roll result.")
    if change.amount < 0 or dice not in ("", *DICE):
        raise ValidationError("Choose a fixed or rolled amount of zero or more.")
    if isinstance(change, GiveGangCredits) and not (change.amount or dice):
        raise ValidationError("Choose a positive credit reward.")
    if (
        isinstance(change, CounterChange)
        and change.mode not in CounterChange.Mode.values
    ):
        raise ValidationError("Choose how to change the counter.")
    if participant:
        if not previous or not isinstance(change, CounterChange):
            raise ValidationError(
                "Choose a previous action to change its participant’s counter."
            )
        if replacement:
            raise ValidationError(
                "A result cannot reward and replace the same participant."
            )


def check_intervals(intervals):
    """The same bands must work for every possible adjusted total."""
    expected = -float("inf")
    for low, high in sorted(intervals):
        if low != expected:
            raise ValidationError(
                "Cover every modified total once, without gaps or overlaps."
            )
        expected = high + 1
    if expected != float("inf"):
        raise ValidationError("Include both an upper and a lower open-ended result.")


def _rows(value):
    if not isinstance(value, list) or not all(isinstance(row, dict) for row in value):
        raise ValidationError("Check the roll table entries.")
    return value


def _label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ValidationError("Use 1 to 200 characters for each result and modifier.")
    return value.strip()


def _number(value):
    if type(value) not in (str, int):
        raise ValidationError("Enter a whole number for each roll and modifier.")
    try:
        number = int(value)
    except ValueError:
        raise ValidationError(
            "Enter a whole number for each roll and modifier."
        ) from None
    if abs(number) > 32767:
        raise ValidationError("Use a smaller roll or modifier.")
    return number


def _replacement(result, previous, choice):
    from n26.library.forms import statline_form_for

    rows = _rows(result.get("statRolls", []))
    if not result.get("replacement"):
        if rows:
            raise ValidationError(
                "Choose the replacement profile before setting its characteristics."
            )
        return None, []
    if not previous:
        raise ValidationError(
            "Choose the previous action whose participant will be replaced."
        )
    profile = choice(Profile, result["replacement"], "replacement profile")
    if not rows:
        return profile, []
    form = statline_form_for(profile.statline_type)
    cells = {str(c.stat_id): c for c in form.type_stats}
    rolls = []
    seen = set()
    for row in rows:
        key = row.get("stat")
        if not isinstance(key, str) or key not in cells or key in seen:
            raise ValidationError(
                "Choose a different characteristic from the replacement profile for each roll."
            )
        seen.add(key)
        values = row.get("values")
        if (
            not isinstance(values, list)
            or len(values) != 6
            or not all(isinstance(v, str) and v.strip() for v in values)
        ):
            raise ValidationError("Enter a value for each face of the D6.")
        rolls.append(
            {"cell": str(cells[key].pk), "values": [v.strip() for v in values]}
        )
    for face in range(6):
        check = form(
            {cells[row["stat"]].field_name: row["values"][face] for row in rows}
        )
        if not check.is_valid():
            raise ValidationError(
                "Check the characteristic values for the replacement."
            )
    return profile, rolls


@guarded_write
def compile_table(spec, choice, **kwargs):
    from n26.library import authoring

    if not isinstance(spec, dict) or spec.get("dice") not in DICE:
        raise ValidationError("Choose the dice to roll.")
    dice = spec["dice"]
    picklist = (
        choice(Picklist, spec["picklist"], "gang picklist")
        if spec.get("picklist")
        else None
    )
    if picklist and not picklist.members.exists():
        raise ValidationError("Add options to the gang picklist first.")
    previous = (
        choice(Action, spec["previous"], "previous action")
        if spec.get("previous")
        else None
    )
    if previous and previous.timing != Action.Timing.POST_CYCLE:
        raise ValidationError(
            "Choose a post-cycle action for the previous participant."
        )
    match_when = (
        choice(Pickable, spec["matchWhen"], "gang pick")
        if spec.get("matchWhen")
        else None
    )
    match_slot = (
        choice(SlotType, spec["matchSlot"], "selection type")
        if spec.get("matchSlot")
        else None
    )
    fixed_match = spec.get("fixedMatch", False)
    if not isinstance(fixed_match, bool) or (fixed_match and not match_slot):
        raise ValidationError("Choose a gang slot before fixing the match.")
    if (match_when and not match_slot) or (match_slot and not picklist):
        raise ValidationError("Choose a gang picklist and a slot type to match.")
    modifiers = []
    for row in _rows(spec.get("modifiers", [])):
        source = row.get("source", "manual")
        if source not in ("manual", "same", "different") or (
            source != "manual" and not picklist
        ):
            raise ValidationError("Choose a gang picklist to compare selections.")
        modifier = {
            "label": _label(row.get("label")),
            "amount": _number(row.get("amount")),
        }
        if source != "manual":
            modifier["source"] = source
        modifiers.append(modifier)
    results = []
    natural = set()
    intervals = []
    names = set()
    for result in _rows(spec.get("results")):
        name = _label(result.get("name"))
        if name.casefold() in names:
            raise ValidationError(
                "Use another name or add a condition to the existing result."
            )
        names.add(name.casefold())
        bands = []
        for row in _rows(result.get("bands")):
            kind = row.get("kind")
            value = _number(row.get("value"))
            if kind == "natural":
                if value not in Dice.rolls(dice) or value in natural:
                    raise ValidationError(
                        "Use each possible natural total at most once."
                    )
                natural.add(value)
                bands.append({"natural": value})
                continue
            if kind not in ("below", "above", "exact", "between"):
                raise ValidationError("Choose how the roll matches a result.")
            low = None if kind == "below" else value
            high = (
                None
                if kind == "above"
                else _number(row.get("end"))
                if kind == "between"
                else value
            )
            if low is not None and high is not None and high < low:
                raise ValidationError("Enter the lower end of the range first.")
            intervals.append(
                (
                    low if low is not None else -float("inf"),
                    high if high is not None else float("inf"),
                )
            )
            bands.append({"low": low, "high": high})
        if not bands:
            raise ValidationError("Give each result a roll condition.")
        changes = []
        for item in _rows(result.get("changes", [])):
            amount = _number(item.get("amount"))
            reward = item.get("dice", "")
            if amount < 0:
                raise ValidationError(
                    "Choose a fixed or rolled amount of zero or more."
                )
            if item.get("kind") == "credits":
                change = authoring.give_gang_credits(amount, **kwargs)
            elif (
                item.get("kind") == "counter"
                and item.get("mode") in CounterChange.Mode.values
            ):
                change = authoring.counter_change(
                    choice(Counter, item.get("counter"), "counter"),
                    item["mode"],
                    amount,
                    **kwargs,
                )
            else:
                raise ValidationError(
                    "Choose a counter change or a positive credit reward."
                )
            recipient = item.get("recipient", "actor")
            if recipient not in ("actor", "participant"):
                raise ValidationError("Choose who receives the reward.")
            changes.append((change, reward, recipient == "participant"))
        effect = result.get("gangEffect", "")
        if effect not in RollResult.GangEffect.values or (effect and not picklist):
            raise ValidationError("Choose a gang picklist before changing a selection.")
        profile, rolls = _replacement(result, previous, choice)
        results.append(
            (name, bands, changes, effect, profile, rolls, result.get("verdict", ""))
        )
    check_intervals(intervals)
    return authoring.roll_for_result(
        dice,
        modifiers,
        results,
        gang_picklist=picklist,
        participant_action=previous,
        match_slot_type=match_slot,
        fixed_match=fixed_match,
        match_when=match_when,
        **kwargs,
    )


@guarded_write
def compile_boon(spec, choice, **kwargs):
    """A fixed award or a threshold on an ordinary result table."""
    from n26.library import authoring
    from n26.library.models import AssetType

    kind = choice(AssetType, spec.get("boonType"), "asset type")
    if kind.ownership != AssetType.Ownership.HOLDING:
        raise ValidationError("Choose a transferable asset type.")
    source = spec.get("boonSource")
    if source not in RollResult.BoonSource.values:
        raise ValidationError("Choose where to collect the boon.")
    guidance = spec.get("guidance", "")
    if not isinstance(guidance, str) or len(guidance) > 300:
        raise ValidationError("Use up to 300 characters of guidance.")
    dice = spec.get("boonDice", "")
    if dice:
        threshold = _number(spec.get("threshold"))
        if dice not in DICE or threshold not in Dice.rolls(dice)[1:]:
            raise ValidationError("Choose a reachable target with a chance of failure.")
        table = compile_table(
            {
                "dice": dice,
                "results": [
                    {
                        "name": "No boon",
                        "bands": [{"kind": "below", "value": threshold - 1}],
                    },
                    {
                        "name": "Boon received",
                        "bands": [{"kind": "above", "value": threshold}],
                    },
                ],
            },
            choice,
            **kwargs,
        )
        success = table.results.get(name="Boon received")
    else:
        table = authoring.roll_for_result(
            "", [], [("Boon received", [], [], "", None, [])], **kwargs
        )
        success = table.results.get()
    authoring.revise(
        success, boon_type=kind, boon_source=source, boon_guidance=guidance.strip()
    )
    return table
