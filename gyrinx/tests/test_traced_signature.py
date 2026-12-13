"""ty checks the traced signature.

The fixtures live under tests/, which `uv run ty check` excludes, so the
deliberate errors stay out of ci-checks. This module runs ty on them.
Reverting `traced` to an untyped Callable makes the good fixture's
`assert_type` calls fail and the bad calls stop being rejected.
"""

from pathlib import Path

import pytest

from gyrinx.tests.ty_check import TY, ty_check

pytestmark = pytest.mark.core

FIXTURES = Path(__file__).parent / "ty_traced"


def test_traced_signature_fixture_typechecks():
    assert TY.is_file()
    result = ty_check(FIXTURES / "signature_good.py")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert "error[" not in output


def test_traced_signature_fixture_rejects_bad_calls():
    result = ty_check(FIXTURES / "signature_bad.py")
    output = result.stdout + result.stderr
    assert result.returncode == 1, output
    assert "warning[" not in output
    assert output.count("error[invalid-argument-type]") == 8
    assert output.count("error[missing-argument]") == 2
    assert output.count("error[too-many-positional-arguments]") == 2
    assert 'found `Literal["x"]`' in output
