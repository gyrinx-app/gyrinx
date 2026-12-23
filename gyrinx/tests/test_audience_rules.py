"""The staff preview and background refresh use the same typed conditions."""

import json
from datetime import UTC, date, datetime

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError

from gyrinx.accounts.audience_rules import criteria, explain, matches, validate_rules


def condition(field, op, value, **options):
    return {"field": field, "op": op, "value": value, **options}


def group(*children, match="all"):
    return {"match": match, "conditions": list(children)}


TODAY = date(2025, 2, 28)
FACTS = {
    "date_joined": datetime(2024, 2, 29, 22, tzinfo=UTC),
    "last_login": datetime(2025, 1, 28, 11, tzinfo=UTC),
    "is_staff": False,
    "groups": {3},
    "patreon_status": "active",
    "patreon_tier": " GUILDER ",
    "gangs_n23": 8,
    "gangs_n26": 3,
    "fighters_n23": 74,
    "fighters_n26": 26,
}


@pytest.mark.parametrize(
    ("rule", "expected"),
    [
        (condition("fighters", "gte", 100, edition="combined"), True),
        (condition("fighters", "gte", 100, edition="n23"), False),
        (condition("gangs", "lte", 3, edition="n26"), True),
        (condition("gangs", "eq", 11, edition="combined"), True),
        (condition("account_age", "gte", 1, unit="years"), True),
        (condition("account_age", "eq", 12, unit="months"), True),
        (condition("account_age", "eq", 365, unit="days"), True),
        (condition("date_joined", "between", "2024-02-01", end="2024-02-29"), True),
        (condition("date_joined", "before", "2024-02-29"), False),
        (condition("date_joined", "after", "2024-02-29"), False),
        (condition("last_login", "within", 1, unit="months"), True),
        (condition("last_login", "older", 30, unit="days"), True),
        (condition("group", "in", 3), True),
        (condition("group", "not_in", 3), False),
        (condition("is_staff", "eq", False), True),
        (condition("patreon_status", "eq", "inactive"), False),
        (condition("patreon_tier", "gte", "scummer"), True),
        (condition("patreon_tier", "lte", "scummer"), False),
        (condition("patreon_tier", "eq", "guilder"), True),
    ],
)
def test_preview_and_refresh_agree(rule, expected):
    tree = group(rule)
    validate_rules(tree)
    assert matches(tree, FACTS, today=TODAY) is expected
    assert explain(tree, FACTS, today=TODAY)["matched"] is expected


def test_explanation_includes_short_circuited_conditions():
    tree = group(
        condition("gangs", "eq", 0, edition="combined"),
        group(
            condition("group", "in", 3), condition("is_staff", "eq", True), match="any"
        ),
    )
    validate_rules(tree, group_ids={3})
    assert not matches(tree, FACTS)
    result = explain(tree, FACTS, group_names={3: "Testers"})
    assert not result["matched"]
    counts, membership = result["conditions"]
    assert counts["actual"] == "11"
    assert membership["matched"]
    assert membership["conditions"][0]["expected"] == "member of Testers"
    assert not membership["conditions"][1]["matched"]


@pytest.mark.parametrize(
    "status,tier",
    [
        ("declined", "Uphiver"),
        ("former", "Guilder"),
        ("active", "Free"),
        ("active", "Unknown"),
    ],
)
def test_paid_tier_requires_current_membership_even_for_upper_bounds(status, tier):
    facts = dict(FACTS, patreon_status=status, patreon_tier=tier)
    assert not matches(group(condition("patreon_tier", "lte", "uphiver")), facts)


def test_missing_login_is_neither_recent_nor_old():
    facts = dict(FACTS, last_login=None)
    for op in ("older", "within"):
        assert not matches(group(condition("last_login", op, 30, unit="days")), facts)


@pytest.mark.parametrize(
    "tree",
    [
        None,
        [],
        group(),
        group(group(group(condition("group", "in", 3)))),
        group(*[condition("group", "in", 3)] * 31),
        group(condition("group", "in", 3), match="either"),
        group(condition("group", "in", 42)),
        group(condition("group", "in", "3")),
        group(condition("is_staff", "eq", 0)),
        group(condition("date_joined", "before", "2024-02-30")),
        group(condition("date_joined", "between", "2024-02-29", end="2023-02-28")),
        group(condition("patreon_tier", "gte", "other")),
        group(condition("patreon_status", "eq", [])),
        group(condition("fighters", "gte", True, edition="combined")),
        group(condition("gangs", "gte", -1, edition="n23")),
        group(condition("gangs", "gte", 1)),
        group(condition("gangs", "gte", 1, edition="other")),
        group(condition("last_login", "older", 1, unit="hours")),
        group(condition("group", "in", 3, edition="combined")),
        group(condition("user__id", "eq", 3)),
        group(condition("group", [], 3)),
        group(condition([], "in", 3)),
    ],
)
def test_reject_invalid_rules(tree):
    with pytest.raises(ValidationError):
        validate_rules(tree, group_ids={3})


@pytest.mark.django_db
def test_editor_metadata_round_trips_through_json(django_assert_num_queries):
    team = Group.objects.create(name="Testers")
    with django_assert_num_queries(1):
        fields = json.loads(json.dumps(criteria()))
    with django_assert_num_queries(0):
        for field in fields:
            for op in field["operators"]:
                options = {}
                if field["editions"]:
                    options["edition"] = field["editions"][0]["value"]
                if field["units"]:
                    options["unit"] = field["units"][0]["value"]
                if op["value"] == "between":
                    options["end"] = "2025-01-01"
                if field["choices"]:
                    value = field["choices"][0]["value"]
                elif field["type"] == "date":
                    value = "2024-01-01"
                else:
                    value = 1
                tree = group(condition(field["field"], op["value"], value, **options))
                validate_rules(tree)
                assert (
                    matches(tree, FACTS, today=TODAY)
                    == explain(tree, FACTS, today=TODAY)["matched"]
                )
        groups = next(f for f in fields if f["field"] == "group")
        assert {"value": team.pk, "label": "Testers"} in groups["choices"]
