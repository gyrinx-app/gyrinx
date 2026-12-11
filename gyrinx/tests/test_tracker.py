import json
import logging

import pytest

from gyrinx import tracker


@pytest.fixture
def caplog_json(caplog):
    """Capture INFO-level tracker records and expose their JSON payloads."""
    caplog.set_level(logging.INFO, logger="gyrinx.tracker")

    def get_json_logs():
        logs = []
        for record in caplog.records:
            if record.name == "gyrinx.tracker":
                try:
                    logs.append(json.loads(record.message))
                except json.JSONDecodeError:
                    pass
        return logs

    caplog.get_json_logs = get_json_logs
    yield caplog


def test_track_event_with_all_parameters(caplog_json):

    tracker.track(
        "complex_event",
        n=3,
        value=99.9,
        user="test_user",
        action="create",
        resource="fighter",
        status=200,
    )

    logs = caplog_json.get_json_logs()
    assert len(logs) == 1
    assert logs[0] == {
        "event": "complex_event",
        "n": 3,
        "value": 99.9,
        "labels": {
            "user": "test_user",
            "action": "create",
            "resource": "fighter",
            "status": 200,
        },
    }


def test_multiple_track_calls(caplog_json):

    tracker.track("event1")
    tracker.track("event2", n=2)
    tracker.track("event3", value=3.0)

    logs = caplog_json.get_json_logs()
    assert len(logs) == 3
    assert logs[0] == {"event": "event1", "n": 1}
    assert logs[1] == {"event": "event2", "n": 2}
    assert logs[2] == {"event": "event3", "n": 1, "value": 3.0}


def test_track_redacts_sensitive_labels_and_bounds_attacker_values(caplog_json):
    tracker.track(
        "rejected_payload",
        authorization="Bearer secret",
        nested={"api_token": "secret", "safe": "x" * 1000},
        values=list(range(100)),
    )

    labels = caplog_json.get_json_logs()[0]["labels"]
    assert labels["authorization"] == "[redacted]"
    assert labels["nested"]["api_token"] == "[redacted]"
    assert len(labels["nested"]["safe"]) == 512
    assert len(labels["values"]) == 30
