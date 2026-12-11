"""Pub/Sub request validation, task execution and lifecycle bookkeeping."""

import base64
import json
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.test import Client, RequestFactory, override_settings
from django.urls import reverse

from gyrinx.tasks import TaskRoute



@pytest.fixture
def client():
    return Client()


def make_pubsub_message(
    task_name,
    task_id="test-123",
    args=None,
    kwargs=None,
    enqueued_at="2025-01-01T00:00:00Z",
):
    """Create a Pub/Sub push message envelope."""
    data = {
        "task_id": task_id,
        "task_name": task_name,
        "args": args or [],
        "kwargs": kwargs or {},
        "enqueued_at": enqueued_at,
    }
    data_b64 = base64.b64encode(json.dumps(data).encode()).decode()
    return {
        "message": {
            "messageId": "msg-123",
            "data": data_b64,
        },
        "subscription": "projects/test/subscriptions/test-sub",
    }


def _test_task(name: str = "World"):
    """A simple test task function."""
    return f"Hello, {name}!"


@pytest.fixture
def bypass_oidc():
    """Fixture to bypass OIDC verification for tests."""
    with patch("gyrinx.tasks.views._verify_oidc_token", return_value=True):
        yield


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_get(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    response = client.get(url)
    assert response.status_code == 405


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_invalid_json(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    response = client.post(url, data="not json", content_type="application/json")
    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_invalid_json_emits_bounded_security_event(client, bypass_oidc):
    with patch("gyrinx.security_events.track") as telemetry:
        response = client.post(
            reverse("tasks:pubsub"),
            data="not json secret-value",
            content_type="application/json",
        )

    assert response.status_code == 400
    event = next(
        call for call in telemetry.call_args_list if call.args == ("security_request",)
    )
    assert event.kwargs["action"] == "service_payload"
    assert event.kwargs["reason"] == "invalid_envelope_json"
    assert event.kwargs["surface"] == "pubsub"
    assert "secret-value" not in str(event)


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_missing_data(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    response = client.post(
        url,
        data=json.dumps({"message": {}}),
        content_type="application/json",
    )
    assert response.status_code == 400


@pytest.mark.django_db
@pytest.mark.parametrize(
    "error_message",
    [
        "FATAL: remaining connection slots are reserved",
        "FATAL: too many connections for role",
        "couldn't get a connection after 5.00 sec",
    ],
)
@pytest.mark.core
def test_pubsub_handler_returns_429_when_db_at_capacity(
    client, bypass_oidc, error_message
):

    from django.db import OperationalError

    url = reverse("tasks:pubsub")
    with (
        patch(
            "gyrinx.tasks.views.connection.ensure_connection",
            side_effect=OperationalError(error_message),
        ),
        patch("gyrinx.security_events.track") as telemetry,
    ):
        response = client.post(
            url,
            data=json.dumps(make_pubsub_message("any_task")),
            content_type="application/json",
        )
    assert response.status_code == 429
    timeout_calls = [
        call for call in telemetry.call_args_list if call.args == ("db_pool_timeout",)
    ]
    assert len(timeout_calls) == 1


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_unknown_task(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    envelope = make_pubsub_message("nonexistent_task")
    response = client.post(
        url,
        data=json.dumps(envelope),
        content_type="application/json",
    )
    assert response.status_code == 400
    # Keep unknown task names out of public errors.
    assert response.content == b"Unknown task"


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_missing_task_name(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    data = {
        "task_id": "test-123",
        "args": [],
        "kwargs": {},
    }
    data_b64 = base64.b64encode(json.dumps(data).encode()).decode()
    envelope = {
        "message": {
            "messageId": "msg-123",
            "data": data_b64,
        },
    }
    response = client.post(
        url,
        data=json.dumps(envelope),
        content_type="application/json",
    )
    assert response.status_code == 400
    assert b"Missing task_name" in response.content


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_executes_registered_task(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message("_test_task", kwargs={"name": "Test"})
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert response.content == b"OK"


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_defers_a_scoped_task_while_writes_are_paused(
    client, bypass_oidc
):
    from gyrinx.site.models import WritePause
    from gyrinx.site.write_pause import pause_scope

    calls = []

    def scoped_task():
        calls.append("called")

    WritePause.objects.create(scope="test-pubsub-pause")
    pause_scope("test-pubsub-pause", actor=None, reason="Maintenance")
    routes = [TaskRoute(scoped_task, write_scope="test-pubsub-pause")]

    with patch("gyrinx.tasks.registry._tasks", routes):
        response = client.post(
            reverse("tasks:pubsub"),
            data=json.dumps(make_pubsub_message("scoped_task")),
            content_type="application/json",
        )

    assert response.status_code == 503
    assert response["Retry-After"] == "30"
    assert calls == []


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_returns_500_on_task_error(client, bypass_oidc):

    def failing_task():
        raise ValueError("Task failed!")

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(failing_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message("failing_task")
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 500
    assert b"Task failed" in response.content


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_passes_args_and_kwargs(client, bypass_oidc):

    received = {}

    def capture_task(*args, **kwargs):
        received["args"] = args
        received["kwargs"] = kwargs

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(capture_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "capture_task",
            args=["arg1", "arg2"],
            kwargs={"key1": "value1", "key2": 42},
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200
    assert received["args"] == ("arg1", "arg2")
    assert received["kwargs"] == {"key1": "value1", "key2": 42}


# =============================================================================
# OIDC Token Verification Tests
# =============================================================================


@override_settings(DEBUG=False)
@pytest.mark.core
def test_oidc_missing_bearer_token_emits_bounded_security_event():
    from gyrinx.tasks.views import _verify_oidc_token

    request = RequestFactory().post("/tasks/pubsub/")
    with patch("gyrinx.security_events.track") as telemetry:
        assert _verify_oidc_token(request) is False

    event = telemetry.call_args
    assert event.args == ("security_request",)
    assert event.kwargs["action"] == "service_auth"
    assert event.kwargs["reason"] == "missing_bearer_token"
    assert event.kwargs["principal_kind"] == "service_account"


@pytest.mark.parametrize(
    ("configured", "claim_email", "expected"),
    [
        (None, "pubsub-invoker@project-a.iam.gserviceaccount.com", True),
        (None, "other@project-a.iam.gserviceaccount.com", False),
        ("custom@example.test", "custom@example.test", True),
        (
            "custom@example.test",
            "pubsub-invoker@project-a.iam.gserviceaccount.com",
            False,
        ),
    ],
)
@pytest.mark.core
def test_oidc_sender_matches_provisioned_service_account(
    monkeypatch, configured, claim_email, expected
):
    from gyrinx.tasks.views import _verify_oidc_token

    monkeypatch.setenv("CLOUD_RUN_SERVICE_URL", "https://service.test")
    if configured is None:
        monkeypatch.delenv("TASKS_SERVICE_ACCOUNT", raising=False)
    else:
        monkeypatch.setenv("TASKS_SERVICE_ACCOUNT", configured)

    request = RequestFactory().post(
        "/tasks/pubsub/", HTTP_AUTHORIZATION="Bearer signed-token"
    )
    with (
        override_settings(DEBUG=False, GCP_PROJECT_ID="project-a"),
        patch(
            "google.oauth2.id_token.verify_oauth2_token",
            return_value={"email": claim_email},
        ) as verify,
    ):
        assert _verify_oidc_token(request) is expected

    verify.assert_called_once()
    assert verify.call_args.kwargs["audience"] == "https://service.test"


@pytest.mark.core
def test_oidc_sender_fails_closed_without_identity(monkeypatch):
    from gyrinx.tasks.views import _verify_oidc_token

    monkeypatch.setenv("CLOUD_RUN_SERVICE_URL", "https://service.test")
    monkeypatch.delenv("TASKS_SERVICE_ACCOUNT", raising=False)
    request = RequestFactory().post(
        "/tasks/pubsub/", HTTP_AUTHORIZATION="Bearer signed-token"
    )
    with (
        override_settings(DEBUG=False, GCP_PROJECT_ID=None),
        patch("google.oauth2.id_token.verify_oauth2_token") as verify,
    ):
        assert _verify_oidc_token(request) is False
    verify.assert_not_called()


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_rejects_when_oidc_fails(client):

    url = reverse("tasks:pubsub")
    envelope = make_pubsub_message("_test_task")

    with patch("gyrinx.tasks.views._verify_oidc_token", return_value=False):
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 403
    assert response.content == b"Unauthorized"


@pytest.mark.django_db
@pytest.mark.core
def test_pubsub_handler_allows_when_oidc_succeeds(client):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with (
        patch("gyrinx.tasks.views._verify_oidc_token", return_value=True),
        patch("gyrinx.tasks.registry._tasks", routes),
    ):
        envelope = make_pubsub_message("_test_task")
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200


@pytest.fixture
def task_execution():
    """Create a TaskExecution record for testing."""
    from gyrinx.tasks.models import TaskExecution

    return TaskExecution.objects.create(
        task_id="test-task-550e8400",
        task_name="_test_task",
        args=[],
        kwargs={},
        enqueued_at=datetime.now(UTC),
    )


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("raw_enqueued_at", "expected"),
    [
        ("2025-01-01T15:04:05+00:00", datetime(2025, 1, 1, 15, 4, 5, tzinfo=UTC)),
        ("2025-01-01T00:00:00Z", datetime(2025, 1, 1, tzinfo=UTC)),
    ],
)
def test_handler_parses_enqueued_at(
    client, bypass_oidc, task_execution, raw_enqueued_at, expected
):
    from django.tasks.signals import task_started

    captured = {}

    def capture(sender, task_result, **kwargs):
        captured["enqueued_at"] = task_result.enqueued_at

    task_started.connect(capture)
    try:
        routes = [TaskRoute(_test_task)]
        with patch("gyrinx.tasks.registry._tasks", routes):
            envelope = make_pubsub_message(
                "_test_task",
                task_id=task_execution.task_id,
                enqueued_at=raw_enqueued_at,
            )
            response = client.post(
                reverse("tasks:pubsub"),
                data=json.dumps(envelope),
                content_type="application/json",
            )
    finally:
        task_started.disconnect(capture)

    assert response.status_code == 200
    assert captured["enqueued_at"] == expected


@pytest.mark.django_db
@pytest.mark.core
def test_handler_transitions_to_running_on_start(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200

    task_execution.refresh_from_db()
    assert task_execution.status == "SUCCESSFUL"


@pytest.mark.django_db
@pytest.mark.core
def test_handler_sets_started_at_on_start(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    task_execution.refresh_from_db()
    assert task_execution.started_at is not None


@pytest.mark.django_db
@pytest.mark.core
def test_handler_transitions_to_successful_on_success(
    client, bypass_oidc, task_execution
):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200

    task_execution.refresh_from_db()
    assert task_execution.status == "SUCCESSFUL"


@pytest.mark.django_db
@pytest.mark.core
def test_handler_sets_finished_at_on_success(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    task_execution.refresh_from_db()
    assert task_execution.finished_at is not None


@pytest.mark.django_db
@pytest.mark.core
def test_handler_stores_return_value_on_success(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
            kwargs={"name": "Test"},
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    task_execution.refresh_from_db()
    assert task_execution.return_value == "Hello, Test!"


@pytest.mark.django_db
@pytest.mark.core
def test_handler_transitions_to_failed_on_error(
    client, bypass_oidc, task_execution, caplog
):

    def failing_task():
        raise ValueError("Task failed!")

    task_execution.task_name = "failing_task"
    task_execution.save()

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(failing_task)]

    with (
        patch("gyrinx.tasks.registry._tasks", routes),
        patch("gyrinx.tasks.executor.logger") as task_logger,
    ):
        envelope = make_pubsub_message(
            "failing_task",
            task_id=task_execution.task_id,
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 500
    assert "Task failed!" not in caplog.text
    task_logger.error.assert_called_once()
    assert task_logger.error.call_args.kwargs == {
        "extra": {
            "task_id": task_execution.task_id,
            "task_name": "failing_task",
            "error_type": "ValueError",
            "context": {"message_id": "msg-123"},
        }
    }

    task_execution.refresh_from_db()
    assert task_execution.status == "FAILED"


@pytest.mark.django_db
@pytest.mark.core
def test_handler_stores_error_message_on_failure(client, bypass_oidc, task_execution):

    def failing_task():
        raise ValueError("Something went wrong!")

    task_execution.task_name = "failing_task"
    task_execution.save()

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(failing_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "failing_task",
            task_id=task_execution.task_id,
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    task_execution.refresh_from_db()
    assert "Something went wrong!" in task_execution.error_message


@pytest.mark.django_db
@pytest.mark.core
def test_handler_stores_error_traceback_on_failure(client, bypass_oidc, task_execution):

    def failing_task():
        raise ValueError("Traceback test!")

    task_execution.task_name = "failing_task"
    task_execution.save()

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(failing_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "failing_task",
            task_id=task_execution.task_id,
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    task_execution.refresh_from_db()
    assert "Traceback" in task_execution.error_traceback


@pytest.mark.django_db
@pytest.mark.core
def test_handler_missing_task_execution_continues(client, bypass_oidc):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id="00000000-0000-0000-0000-000000000000",
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200


@pytest.mark.django_db
@pytest.mark.core
def test_handler_creates_transition_records(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    transitions = list(task_execution.states.history)
    assert len(transitions) == 2


@pytest.mark.django_db
@pytest.mark.core
def test_full_task_lifecycle_success(client, bypass_oidc, task_execution):

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(_test_task)]

    assert task_execution.status == "READY"
    assert task_execution.started_at is None
    assert task_execution.finished_at is None

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "_test_task",
            task_id=task_execution.task_id,
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 200

    task_execution.refresh_from_db()
    assert task_execution.status == "SUCCESSFUL"
    assert task_execution.started_at is not None
    assert task_execution.finished_at is not None
    assert task_execution.is_complete is True
    assert task_execution.is_success is True


@pytest.mark.django_db
@pytest.mark.core
def test_full_task_lifecycle_failure(client, bypass_oidc, task_execution):

    def failing_task():
        raise RuntimeError("Epic failure!")

    task_execution.task_name = "failing_task"
    task_execution.save()

    url = reverse("tasks:pubsub")
    routes = [TaskRoute(failing_task)]

    with patch("gyrinx.tasks.registry._tasks", routes):
        envelope = make_pubsub_message(
            "failing_task",
            task_id=task_execution.task_id,
        )
        response = client.post(
            url,
            data=json.dumps(envelope),
            content_type="application/json",
        )

    assert response.status_code == 500

    task_execution.refresh_from_db()
    assert task_execution.status == "FAILED"
    assert task_execution.started_at is not None
    assert task_execution.finished_at is not None
    assert task_execution.is_complete is True
    assert task_execution.is_failed is True
    assert "Epic failure!" in task_execution.error_message
