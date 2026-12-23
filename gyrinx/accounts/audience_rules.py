"""The staff criteria catalogue and the rules shared by preview and refresh.

Validate a rule tree once at the boundary. Matching reads only the supplied
facts. All day boundaries are UTC so the staff member's timezone cannot change
the preview relative to a scheduled refresh.
"""

from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, date, datetime

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from gyrinx.badges import PATREON_BADGES, rank_for_tier_title

_LIMIT = 30
_NUMERIC = {"gte": "at least", "eq": "exactly", "lte": "at most"}
_EDITIONS = {"combined": "Combined", "n23": "N23", "n26": "N26"}
_UNITS = {"days": "days", "months": "months", "years": "years"}
_TIERS = {badge.slug: badge.title for badge in PATREON_BADGES}


@dataclass(frozen=True)
class _Criterion:
    label: str
    type: str
    operators: dict
    choices: dict | None = None
    editions: dict | None = None
    units: dict | None = None


_FIELDS = {
    "gangs": _Criterion("Gangs created", "number", _NUMERIC, editions=_EDITIONS),
    "fighters": _Criterion("Fighters created", "number", _NUMERIC, editions=_EDITIONS),
    "date_joined": _Criterion(
        "Account created",
        "date",
        {"before": "before", "after": "after", "between": "between (inclusive)"},
    ),
    "account_age": _Criterion("Account age", "number", _NUMERIC, units=_UNITS),
    "last_login": _Criterion(
        "Last login",
        "number",
        {"within": "within the last", "older": "earlier than the last"},
        units=_UNITS,
    ),
    "group": _Criterion(
        "User group", "select", {"in": "member of", "not_in": "outside"}
    ),
    "is_staff": _Criterion("Staff", "select", {"eq": "is"}, {True: "Yes", False: "No"}),
    "patreon_status": _Criterion(
        "Patreon membership",
        "select",
        {"eq": "is"},
        {"active": "Active", "inactive": "Inactive"},
    ),
    "patreon_tier": _Criterion("Active Patreon tier", "select", _NUMERIC, _TIERS),
}


def _options(mapping):
    return [
        {"value": value, "label": label} for value, label in (mapping or {}).items()
    ]


def criteria():
    """Return JSON-ready editor choices. Only the group list is database-backed."""
    groups = dict(Group.objects.order_by("name").values_list("pk", "name"))
    return [
        {
            "field": key,
            "label": field.label,
            "type": field.type,
            "operators": _options(field.operators),
            "choices": _options(groups if key == "group" else field.choices),
            "editions": _options(field.editions),
            "units": _options(field.units),
        }
        for key, field in _FIELDS.items()
    ]


def _valid_date(value):
    if isinstance(value, str):
        try:
            return date.fromisoformat(value).isoformat() == value
        except ValueError:
            return False
    return False


def _validate_condition(condition, group_ids):
    key = condition.get("field")
    op = condition.get("op")
    if not isinstance(key, str) or key not in _FIELDS:
        raise ValidationError("Choose a condition.")
    field = _FIELDS[key]
    if not isinstance(op, str) or op not in field.operators:
        raise ValidationError(f"Choose a comparison for {field.label}.")
    required = {"field", "op", "value"}
    for name, options in (("edition", field.editions), ("unit", field.units)):
        if options:
            required.add(name)
            option = condition.get(name)
            if not isinstance(option, str) or option not in options:
                raise ValidationError(f"Choose a valid {name} for {field.label}.")
    value = condition.get("value")
    if field.type == "number":
        if type(value) is not int or not 0 <= value <= 2_147_483_647:
            raise ValidationError(
                f"Enter a whole number from 0 to 2,147,483,647 for {field.label}."
            )
    elif field.type == "date":
        if not _valid_date(value):
            raise ValidationError("Enter a valid account creation date.")
        if op == "between":
            required.add("end")
            if not _valid_date(condition.get("end")) or condition["end"] < value:
                raise ValidationError("Enter an end date on or after the start date.")
    elif key == "group":
        if (
            type(value) is not int
            or value <= 0
            or (group_ids is not None and value not in group_ids)
        ):
            raise ValidationError("Choose an existing user group.")
    elif not any(
        type(value) is type(choice) and value == choice
        for choice in field.choices or {}
    ):
        raise ValidationError(f"Choose a value for {field.label}.")
    if required != condition.keys():
        raise ValidationError(f"Check the fields for {field.label}.")


def validate_rules(rules, *, group_ids=None):
    """Check shape, depth and typed values. Pass current group IDs when editing."""
    count = 0

    def visit(group, nested=False):
        nonlocal count
        if (
            not isinstance(group, dict)
            or group.keys() != {"match", "conditions"}
            or group["match"] not in ("all", "any")
        ):
            raise ValidationError("Choose whether all or any conditions must match.")
        children = group["conditions"]
        if not isinstance(children, list) or not children:
            raise ValidationError("Add at least one condition to each group.")
        for child in children:
            if not isinstance(child, dict):
                raise ValidationError("Choose a condition.")
            if "conditions" in child:
                if nested:
                    raise ValidationError(
                        "A condition group cannot contain another group."
                    )
                visit(child, True)
            else:
                count += 1
                if count > _LIMIT:
                    raise ValidationError(f"Use at most {_LIMIT} conditions.")
                _validate_condition(child, group_ids)

    visit(rules)


def _day(moment):
    return moment.astimezone(UTC).date()


def _elapsed(start, today, unit):
    """Completed calendar units. Clamp anniversaries to the last day of a short month."""
    if unit == "days":
        return (today - start).days
    months = (today.year - start.year) * 12 + today.month - start.month
    if today.day < min(start.day, monthrange(today.year, today.month)[1]):
        months -= 1
    return months if unit == "months" else months // 12


def _within(start, today, amount, unit):
    """Compare with the start of a rolling window, inclusive of its first day."""
    if unit == "days":
        return (today - start).days <= amount
    months = amount * 12 if unit == "years" else amount
    year, month = divmod(today.year * 12 + today.month - 1 - months, 12)
    if year < 1:
        return True
    day = min(today.day, monthrange(year, month + 1)[1])
    return start >= date(year, month + 1, day)


def _compare(actual, op, value):
    if op == "gte":
        return actual >= value
    if op == "lte":
        return actual <= value
    return actual == value


def _evaluate(condition, facts, today):
    """Return the result and the observed value used to explain that result."""
    key, op, value = condition["field"], condition["op"], condition["value"]
    if key in ("gangs", "fighters"):
        edition = condition["edition"]
        if edition == "combined":
            total = facts[f"{key}_n23"] + facts[f"{key}_n26"]
        else:
            total = facts[f"{key}_{edition}"]
        return _compare(total, op, value), total
    if key == "group":
        member = value in facts["groups"]
        return member == (op == "in"), "Member" if member else "Not a member"
    if key == "patreon_tier":
        rank = (
            rank_for_tier_title(facts["patreon_tier"])
            if facts["patreon_status"] == "active"
            else 0
        )
        return rank > 0 and _compare(rank, op, rank_for_tier_title(_TIERS[value])), rank
    if key == "patreon_status":
        active = facts["patreon_status"] == "active"
        return active == (value == "active"), "Active" if active else "Inactive"
    if key == "is_staff":
        return facts[key] == value, "Yes" if facts[key] else "No"
    if key == "last_login":
        if facts[key] is None:
            return False, "Never"
        login = _day(facts[key])
        within = _within(login, today, value, condition["unit"])
        return within == (op == "within"), login
    joined = _day(facts["date_joined"])
    if key == "account_age":
        age = _elapsed(joined, today, condition["unit"])
        return _compare(age, op, value), age
    day = joined.isoformat()
    if op == "between":
        return value <= day <= condition["end"], day
    return (day < value if op == "before" else day > value), day


def matches(rules, facts, *, today=None):
    """Short-circuit the validated tree for one account without database access."""
    if today is None:
        today = datetime.now(UTC).date()
    combine = all if rules["match"] == "all" else any
    return combine(
        matches(child, facts, today=today)
        if "conditions" in child
        else _evaluate(child, facts, today)[0]
        for child in rules["conditions"]
    )


def explain(rules, facts, *, group_names=None, today=None):
    """Report all results, including conditions that short-circuit in matches()."""
    if today is None:
        today = datetime.now(UTC).date()
    results = []
    for child in rules["conditions"]:
        if "conditions" in child:
            results.append(explain(child, facts, group_names=group_names, today=today))
            continue
        matched, actual = _evaluate(child, facts, today)
        key, value = child["field"], child["value"]
        field = _FIELDS[key]
        label = field.label
        if field.editions:
            label += f" ({field.editions[child['edition']]})"
        if key == "group":
            value = (group_names or {}).get(value, f"Group #{value}")
        elif field.choices:
            value = field.choices[value]
        if key == "patreon_tier":
            actual = next(
                (badge.title for badge in PATREON_BADGES if badge.rank == actual),
                "No active paid tier",
            )
        if field.units:
            unit = child["unit"]
            value = f"{value} {unit[:-1] if value == 1 else unit}"
            if key == "account_age":
                actual = f"{actual} {unit[:-1] if actual == 1 else unit}"
        if "end" in child:
            value += f" and {child['end']}"
        results.append(
            {
                "matched": matched,
                "label": label,
                "actual": str(actual),
                "expected": f"{field.operators[child['op']]} {value}",
            }
        )
    combine = all if rules["match"] == "all" else any
    return {
        "match": rules["match"],
        "matched": combine(r["matched"] for r in results),
        "conditions": results,
    }
