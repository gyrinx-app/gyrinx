"""Compile named action results with shared, ordered changes."""

from django.core.exceptions import ValidationError

from n26.library.models import Dice

DICE = (Dice.D3, Dice.D6, Dice.TWO_D6)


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


def compile_table(spec, counter):
    from n26.library import authoring

    if not isinstance(spec, dict) or spec.get("dice") not in DICE:
        raise ValidationError("Choose the dice to roll.")
    dice = spec["dice"]
    modifiers = [
        {"label": _label(m.get("label")), "amount": _number(m.get("amount"))}
        for m in _rows(spec.get("modifiers", []))
    ]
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
            if amount < 0 or reward not in ("", *DICE):
                raise ValidationError(
                    "Choose a fixed or rolled amount of zero or more."
                )
            if item.get("kind") == "credits" and (amount or reward):
                change = authoring.give_gang_credits(amount)
            elif item.get("kind") == "counter" and item.get("mode") in (
                "add",
                "subtract",
                "set",
            ):
                change = authoring.counter_change(
                    counter(item.get("counter")), item["mode"], amount
                )
            else:
                raise ValidationError(
                    "Choose a counter change or a positive credit reward."
                )
            changes.append((change, reward))
        results.append((name, bands, changes))
    expected = -float("inf")
    for low, high in sorted(intervals):
        if low != expected:
            raise ValidationError(
                "Cover every modified total once, without gaps or overlaps."
            )
        expected = high + 1
    if expected != float("inf"):
        raise ValidationError("Include both an upper and a lower open-ended result.")
    return authoring.roll_for_result(dice, modifiers, results)
