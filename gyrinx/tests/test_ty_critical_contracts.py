"""ty checks enrolled critical-path contracts.

One invocation covers the good and bad fixtures. Both live under tests/,
which `uv run ty check` excludes, so the deliberate errors stay out of
ci-checks. Each bad call is pinned to its ty rule on the line that contains
it. The good fixture has to typecheck in the same run, including assert_type,
so the test cannot pass by every call erroring.
"""

import re
from pathlib import Path

import pytest

from gyrinx.tests.ty_check import TY, ty_check

pytestmark = pytest.mark.core

FIXTURES = Path(__file__).parent / "ty_contracts"
GOOD = FIXTURES / "contracts_good.py"
BAD = FIXTURES / "contracts_bad.py"

_DIAGNOSTIC = re.compile(
    r"^(?P<file>.+):(?P<line>\d+):\d+: "
    r"(?P<kind>error|warning)\[(?P<rule>[a-z0-9-]+)\] (?P<message>.*)$"
)

# Unique text in contracts_bad.py, the rule ty must report on that line, and
# a fragment of the diagnostic. A rule that stops firing, or moves off the
# call, fails the test.
EXPECTED = (
    ('amount="1"', "invalid-argument-type", 'Expected `int`, found `Literal["1"]`'),
    (
        "fighter=nullable",
        "invalid-argument-type",
        "Expected `ListFighter`, found `ListFighter | None`",
    ),
    (
        'user="guest"',
        "invalid-argument-type",
        'Expected `FlatPageReader | None`, found `Literal["guest"]`',
    ),
    (
        "user.is_authenticated",
        "missing-union-attribute",
        "Attribute `is_authenticated` is not defined on `None`",
    ),
    (
        'ack_deadline="600"',
        "invalid-argument-type",
        'Expected `int`, found `Literal["600"]`',
    ),
    (
        "run_task(func,",
        "invalid-argument-type",
        "Expected `TaskFunction`, found `TaskFunction | None`",
    ),
    (
        '"schema": 1',
        "invalid-argument-type",
        'Invalid argument to key "schema"',
    ),
    (
        'balance_columns(groups, "2")',
        "invalid-argument-type",
        'Expected `int`, found `Literal["2"]`',
    ),
    (
        'CreditAmount(fixed="10")',
        "invalid-argument-type",
        'Expected `int`, found `Literal["10"]`',
    ),
    (
        "contribution.separation.key",
        "missing-union-attribute",
        "Attribute `key` is not defined on `None`",
    ),
    (
        "return previous.pk",
        "missing-union-attribute",
        "Attribute `pk` is not defined on `None` in union `PhaseCreditReceipt | None`",
    ),
)

GOOD_CALLS = (
    "handle_counter_spend(",
    "amount=1,",
    "accessible_flatpages(site_id=1, user=user)",
    "ack_deadline=600",
    "run_task(func, task_name=",
    '"schema": 2',
    "balance_columns(groups, 2)",
    "CreditAmount(fixed=10)",
    "contribution.separation.key if contribution.separation else None",
    "if previous:",
    "assert_type(",
)


def _line(source: str, needle: str) -> int:
    matches = [
        number
        for number, line in enumerate(source.splitlines(), start=1)
        if needle in line
    ]
    assert len(matches) == 1, (needle, matches)
    return matches[0]


def test_ty_rejects_critical_path_contract_mistakes():
    assert TY.is_file()
    good_source = GOOD.read_text()
    bad_source = BAD.read_text()
    for snippet in GOOD_CALLS:
        assert snippet in good_source

    result = ty_check(GOOD, BAD, verbose=True)
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "Indexed 2 file(s)" in output
    assert "warning[" not in output

    diagnostics = []
    for raw in output.splitlines():
        match = _DIAGNOSTIC.match(raw)
        if match is None:
            assert "error[" not in raw, raw
            assert "warning[" not in raw, raw
            continue
        assert match.group("kind") == "error", raw
        assert match.group("file").endswith("contracts_bad.py"), raw
        diagnostics.append(match)

    remaining = diagnostics
    for needle, rule, fragment in EXPECTED:
        line = _line(bad_source, needle)
        found = next(
            (
                item
                for item in remaining
                if int(item.group("line")) == line
                and item.group("rule") == rule
                and fragment in item.group("message")
            ),
            None,
        )
        assert found is not None, (needle, line, rule, output)
        remaining.remove(found)
    assert remaining == [], output
