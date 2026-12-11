from types import SimpleNamespace

import pytest

from n26.core.views.action_flows import _steps
from n26.library.models import ApplyChanges, ResolveAdvancement

pytestmark = pytest.mark.django_db


def advancement_record(*, target=None):
    outcome = SimpleNamespace(operation=ResolveAdvancement())
    other = SimpleNamespace(operation=ApplyChanges())
    members = [SimpleNamespace(outcome=choice) for choice in (outcome, other)]
    return SimpleNamespace(
        action=SimpleNamespace(
            outcomes=SimpleNamespace(select_related=lambda *_: members)
        ),
        outcome_id="outcome",
        outcome=outcome,
        review={"target": target or {}},
        skill_selection=None,
    )


def shape(steps):
    return [(step.label, step.current, step.complete, step.skipped) for step in steps]


@pytest.fixture
def promotion(monkeypatch):
    monkeypatch.setattr(
        "n26.core.promotions.replaces_roll", lambda record, configured: True
    )


@pytest.fixture
def no_promotion(monkeypatch):
    monkeypatch.setattr(
        "n26.core.promotions.replaces_roll", lambda record, configured: False
    )


def test_a_promotion_skips_the_roll_and_review_keeps_its_number(promotion):
    steps = _steps(
        advancement_record(),
        stage="review",
        links={"roll": "/roll/", "advancement": "/choose/", "done": "/done/"},
    )

    assert shape(steps) == [
        ("Choice", False, True, False),
        ("Roll", False, False, True),
        ("Promotion", False, True, False),
        ("Skill or power", False, False, True),
        ("Review", True, False, False),
        ("Completed", False, False, False),
    ]
    assert [step.href for step in steps if step.href] == ["/choose/"]


def test_a_result_that_grants_a_skill_takes_the_skill_step(no_promotion):
    steps = _steps(advancement_record(target={"skill": "catfall"}), stage="review")

    assert [step.label for step in steps] == [
        "Choice",
        "Roll",
        "Advancement",
        "Skill or power",
        "Review",
        "Completed",
    ]
    assert not any(step.skipped for step in steps)
    assert [step.complete for step in steps] == [True, True, True, True, False, False]


def test_before_the_result_is_known_nothing_is_skipped(no_promotion):
    steps = _steps(advancement_record(), stage="roll")

    assert not any(step.skipped for step in steps)
    assert [step.current for step in steps].index(True) == 1


def test_a_page_outside_the_steps_marks_none_current(no_promotion):
    steps = _steps(advancement_record(), stage="cancel")

    assert not any(step.current or step.complete for step in steps)
