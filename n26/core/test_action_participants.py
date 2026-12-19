from types import SimpleNamespace

import pytest

from n26.core.action_participants import fighter_usage, participants


def receipt(target, *, extra=False, completed=True):
    return SimpleNamespace(
        fighter_id="Leader",
        fighter=SimpleNamespace(name="Dawn"),
        allowance_id=None,
        action_id="Drill",
        recorded_name="Crew drill",
        outcome_id="Check",
        completed_event_id="event" if completed else None,
        review={"target": target, "additional_use": extra},
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"subject": "Scout", "subject_name": "Rune", "restricted_fighter": "Scout"},
        {"patient": "Scout", "patient_name": "Rune", "warn_patient_action": True},
        {
            "patient": "Scout",
            "subject": "Scout",
            "patient_name": "Rune",
            "restricted_fighter": "Scout",
            "warn_patient_action": True,
        },
    ],
)
def test_selected_fighter_uses_the_rule_on_the_receipt(fields):
    people = participants(receipt(fields))
    assert people.actor.usage == "ordinary"
    assert people.selected.name == "Rune"
    assert people.selected.usage == "restricted"
    usage = fighter_usage([people])
    assert usage["Scout"].restricted_by == [people]
    assert not usage["Scout"].actions
    assert usage["Leader"].ordinary == {"Drill"}


def test_an_unrestricted_selection_and_an_additional_use_leave_ordinary_actions_free():
    people = participants(
        receipt({"subject": "Scout", "subject_name": "Rune"}, extra=True)
    )
    assert people.selected.usage == "none"
    usage = fighter_usage([people])
    assert usage["Leader"].used_additional("Drill", "Check")
    assert not usage["Leader"].ordinary
    assert not usage["Scout"].restricted_by
    assert (
        participants(
            receipt({"patient": "Leader", "warn_patient_action": True})
        ).selected
        is None
    )


@pytest.mark.parametrize(
    "count,selected,expected",
    [
        (2, "second", "Orr"),
        (2, "", None),
        (1, "", "Rune"),
        (0, "", None),
        (1, "unknown", None),
    ],
)
def test_prior_role_uses_only_the_confirmed_fighter(count, selected, expected):
    target = {
        "previous": {
            "label": "Survey route",
            "options": [
                {"value": "first", "label": "Rune"},
                {"value": "second", "label": "Orr"},
            ][:count],
        },
        "selected": {"participant": selected},
    }
    assert not participants(receipt(target, completed=False)).previous
    participant = participants(receipt(target)).previous
    if expected:
        assert (
            participant.name,
            participant.role,
            participant.usage,
            participant.source,
        ) == (expected, "previous", "none", "Survey route")
    else:
        assert not participant
