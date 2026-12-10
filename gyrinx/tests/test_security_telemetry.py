"""Security outcomes must be visible without copying request secrets to logs."""

import asyncio
from threading import Barrier
from unittest.mock import Mock, patch

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.totp.internal import auth as totp_auth
from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.contrib.messages.storage.fallback import FallbackStorage
from django.db import OperationalError
from django.http import HttpResponse, HttpResponseForbidden, HttpResponseRedirect
from django.test import Client, RequestFactory, override_settings
from django.urls import resolve
from django.utils.functional import SimpleLazyObject

from gyrinx.adapter import CustomAccountAdapter
from gyrinx.middleware import EditionMiddleware, SecurityTelemetryMiddleware
from gyrinx.request_context import (
    bind_request_correlation,
    current_request_correlation,
    reset_request_correlation,
)
from gyrinx.security_events import (
    has_pool_timeout,
    login_target_fingerprint,
    record_security_event,
)
from gyrinx.views_csrf import csrf_failure


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "data", "action"),
    [
        ("/accounts/login/", {"login": "nobody", "password": "secret"}, "login"),
        ("/accounts/signup/", {"username": "bad!", "password1": "secret"}, "signup"),
    ],
)
def test_rejected_account_forms_emit_bounded_audit(monkeypatch, path, data, action):
    monkeypatch.setattr(
        "django_recaptcha.fields.ReCaptchaField.validate", lambda self, value: True
    )
    with patch("gyrinx.security_events.track") as audit:
        response = Client(HTTP_USER_AGENT="Googlebot").post(path, data)

    assert response.status_code == 200
    audit.assert_called_once()
    (name,) = audit.call_args.args
    labels = audit.call_args.kwargs
    assert name == "security_request"
    assert labels["action"] == action
    assert labels["outcome"] == "rejected"
    assert labels["reason"] == "form_rejected"
    assert labels["route"] != "unresolved"
    assert labels["request_id"]
    assert "secret" not in str(labels)
    assert "nobody" not in str(labels)
    if action == "login":
        assert len(labels["target_fingerprint"]) == 64
    else:
        assert labels["target_fingerprint"] is None


@pytest.mark.django_db
def test_successful_json_login_is_not_recorded_as_rejected(monkeypatch):
    monkeypatch.setattr(
        "django_recaptcha.fields.ReCaptchaField.validate", lambda self, value: True
    )
    user = get_user_model().objects.create_user(
        username="ajax-login-user", password="password"
    )
    EmailAddress.objects.create(
        user=user, email="ajax-login-user@example.com", verified=True, primary=True
    )

    with patch("gyrinx.security_events.track") as audit:
        response = Client(HTTP_ACCEPT="application/json").post(
            "/accounts/login/",
            {"login": "ajax-login-user", "password": "password"},
        )

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response.json()["location"]
    assert not [
        call for call in audit.call_args_list if call.args == ("security_request",)
    ]


@pytest.mark.django_db
def test_failed_mfa_reauthentication_is_audited():
    user = get_user_model().objects.create_user(
        username="mfa-user", password="password"
    )
    totp_auth.TOTP.activate(user, totp_auth.generate_totp_secret())
    client = Client()
    client.force_login(user)

    with patch("gyrinx.security_events.track") as audit:
        response = client.post("/accounts/2fa/reauthenticate/", {"code": "000000"})

    assert response.status_code == 200
    assert audit.call_args.kwargs["action"] == "mfa"
    assert audit.call_args.kwargs["actor_id"] == str(user.pk)
    assert "000000" not in str(audit.call_args)


def test_permission_response_is_audited_without_user_input():
    request = RequestFactory().get("/private/?token=secret")
    request.user = AnonymousUser()
    middleware = SecurityTelemetryMiddleware(lambda request: HttpResponseForbidden())

    with patch("gyrinx.security_events.track") as audit:
        middleware(request)

    assert audit.call_args.kwargs["action"] == "permission"
    assert "secret" not in str(audit.call_args)


def test_request_correlation_is_restored_after_response():
    outer_token = bind_request_correlation("a" * 32, "b" * 32)
    request = RequestFactory().get("/private/")
    request.user = AnonymousUser()

    def downstream(current_request):
        correlation = current_request_correlation()
        assert correlation.request_id == current_request._security_request_id
        assert correlation.trace_id is None
        return HttpResponse()

    try:
        SecurityTelemetryMiddleware(downstream)(request)
        restored = current_request_correlation()
        assert restored.request_id == "a" * 32
        assert restored.trace_id == "b" * 32
    finally:
        reset_request_correlation(outer_token)

    assert current_request_correlation() is None


def test_request_correlation_is_restored_after_exception():
    outer_token = bind_request_correlation("a" * 32, "b" * 32)
    request = RequestFactory().get("/private/")
    request.user = AnonymousUser()

    def downstream(current_request):
        correlation = current_request_correlation()
        assert correlation.request_id == current_request._security_request_id
        raise RuntimeError("expected test failure")

    try:
        with pytest.raises(RuntimeError, match="expected test failure"):
            SecurityTelemetryMiddleware(downstream)(request)
        restored = current_request_correlation()
        assert restored.request_id == "a" * 32
        assert restored.trace_id == "b" * 32
    finally:
        reset_request_correlation(outer_token)

    assert current_request_correlation() is None


def test_overlapping_adapted_requests_keep_separate_correlation():
    barrier = Barrier(2)
    seen = {}

    def downstream(request):
        barrier.wait(timeout=5)
        correlation = current_request_correlation()
        seen[request.path] = correlation
        return HttpResponse()

    middleware = SecurityTelemetryMiddleware(downstream)
    first = RequestFactory().get("/first/", HTTP_X_CLOUD_TRACE_CONTEXT="a" * 32 + "/1")
    second = RequestFactory().get(
        "/second/", HTTP_X_CLOUD_TRACE_CONTEXT="b" * 32 + "/1"
    )
    first.user = AnonymousUser()
    second.user = AnonymousUser()

    async def run_requests():
        adapted = sync_to_async(middleware, thread_sensitive=False)
        await asyncio.gather(adapted(first), adapted(second))

    asyncio.run(run_requests())

    assert seen["/first/"].request_id == first._security_request_id
    assert seen["/first/"].trace_id == "a" * 32
    assert seen["/second/"].request_id == second._security_request_id
    assert seen["/second/"].trace_id == "b" * 32
    assert current_request_correlation() is None


@pytest.mark.parametrize(
    ("url_name", "action"),
    [
        ("account_change_password", "password"),
        ("account_reset_password", "credential_reset"),
        ("account_email", "email"),
        ("mfa_activate_totp", "mfa_management"),
        ("usersessions_list", "session_management"),
    ],
)
def test_sensitive_account_forms_use_specific_taxonomy(url_name, action):
    request = RequestFactory().post("/accounts/sensitive/")
    request.user = AnonymousUser()
    request.resolver_match = Mock(url_name=url_name)
    middleware = SecurityTelemetryMiddleware(lambda request: HttpResponse(status=400))

    with patch("gyrinx.security_events.track") as audit:
        middleware(request)

    assert audit.call_args.kwargs["action"] == action
    assert audit.call_args.kwargs["reason"] == "form_rejected"


@pytest.mark.parametrize(
    ("path", "action"),
    [
        ("/accounts/settings/", "email"),
        ("/accounts/email/", "email"),
        ("/accounts/password/change/", "password"),
        ("/accounts/password/set/", "password"),
        ("/accounts/sessions/", "session_management"),
    ],
)
def test_live_account_wrapper_routes_use_specific_taxonomy(path, action):
    match = resolve(path)
    resolved = SecurityTelemetryMiddleware._ACCOUNT_ROUTES.get(
        match.url_name
    ) or SecurityTelemetryMiddleware._ACCOUNT_ROUTES_BY_PATTERN.get(match.route)

    assert resolved == action


def test_login_required_redirect_is_audited_without_next_url():
    request = RequestFactory().get("/private/?token=secret")
    request.user = AnonymousUser()
    middleware = SecurityTelemetryMiddleware(
        lambda request: HttpResponseRedirect(
            "/accounts/login/?next=%2Fprivate%2F%3Ftoken%3Dsecret"
        )
    )

    with patch("gyrinx.security_events.track") as audit:
        middleware(request)

    assert audit.call_args.kwargs["reason"] == "login_required"
    assert "secret" not in str(audit.call_args)


@pytest.mark.django_db
def test_mfa_cancel_logout_is_not_a_permission_rejection():
    user = get_user_model().objects.create_user(username="mfa-cancel-user")
    client = Client()
    client.force_login(user)

    with patch("gyrinx.security_events.track") as audit:
        response = client.post("/accounts/logout/", {"next": "/accounts/login/"})

    assert response.status_code == 302
    assert response["Location"] == "/accounts/login/"
    assert not [
        call for call in audit.call_args_list if call.args == ("security_request",)
    ]


@pytest.mark.parametrize("path", ["/", "/static/probe.0123456789ab.css"])
@override_settings(
    DEBUG=False,
    ALLOWED_HOSTS=["testserver"],
    SECURE_SSL_REDIRECT=False,
    WHITENOISE_AUTOREFRESH=False,
)
def test_disallowed_host_is_audited_without_echoing_host(
    path, settings, tmp_path, caplog
):
    settings.STATIC_ROOT = tmp_path
    asset = b"body { color: black; }"
    (tmp_path / "probe.0123456789ab.css").write_bytes(asset)
    client = Client(raise_request_exception=False)
    trace = "0123456789abcdef0123456789abcdef"

    with patch("gyrinx.security_events.track") as audit:
        response = client.get(
            path,
            HTTP_HOST="forged.example",
            HTTP_X_CLOUD_TRACE_CONTEXT=f"{trace}/1;o=1",
        )

    assert response.status_code == 400
    audit.assert_called_once()
    assert audit.call_args.args == ("security_request",)
    assert audit.call_args.kwargs["action"] == "request"
    assert audit.call_args.kwargs["reason"] == "invalid_host"
    assert audit.call_args.kwargs["request_id"]
    assert audit.call_args.kwargs["trace_id"] == trace
    assert "forged.example" not in str(audit.call_args)
    assert not [record for record in caplog.records if record.exc_info]
    assert "Error ID:" not in caplog.text

    if path.startswith("/static/"):
        response = client.get(path)
        assert response.status_code == 200
        assert b"".join(response.streaming_content) == asset


def test_trace_context_is_validated_and_request_id_is_generated():
    request = RequestFactory().post(
        "/accounts/login/",
        HTTP_X_CLOUD_TRACE_CONTEXT="0123456789abcdef0123456789abcdef/1;o=1",
    )
    request.user = AnonymousUser()

    with patch("gyrinx.security_events.track") as audit:
        record_security_event(request, "login", "form_rejected")

    assert audit.call_args.kwargs["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert len(audit.call_args.kwargs["request_id"]) == 32


def test_rejected_login_target_is_stable_across_case_and_whitespace():
    factory = RequestFactory()
    first = factory.post("/accounts/login/", {"login": " User@Example.com "})
    second = factory.post("/accounts/login/", {"login": "user@example.com"})

    assert login_target_fingerprint(first) == login_target_fingerprint(second)
    assert "user@example.com" not in login_target_fingerprint(first)


@override_settings(TRUSTED_X_FORWARDED_FOR_HOPS=2)
def test_allauth_uses_trusted_client_ip_entry():
    request = RequestFactory().get(
        "/accounts/login/",
        HTTP_X_FORWARDED_FOR="203.0.113.9, 192.0.2.5, 10.0.0.1",
    )
    assert CustomAccountAdapter().get_client_ip(request) == "192.0.2.5"


def test_anonymous_csrf_redirect_is_audited():
    request = RequestFactory().post("/accounts/login/")
    request.user = AnonymousUser()
    request.session = {}
    request._messages = FallbackStorage(request)

    with patch("gyrinx.security_events.track") as audit:
        response = csrf_failure(request, reason="token=secret")

    assert response.status_code == 302
    assert audit.call_args.kwargs["action"] == "csrf"
    assert audit.call_args.kwargs["reason"] == "token_or_origin_rejected"
    assert "secret" not in str(audit.call_args)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("accept", "expected_status"),
    [("text/html", 302), ("application/json", 403)],
)
def test_csrf_rejection_is_not_counted_as_auth_or_permission(accept, expected_status):
    client = Client(enforce_csrf_checks=True, HTTP_ACCEPT=accept)
    with patch("gyrinx.security_events.track") as telemetry:
        response = client.post(
            "/accounts/login/",
            {"login": "target@example.com", "password": "secret"},
            HTTP_REFERER="http://testserver/accounts/login/",
        )

    assert response.status_code == expected_status
    security_calls = [
        call for call in telemetry.call_args_list if call.args == ("security_request",)
    ]
    assert len(security_calls) == 1
    assert security_calls[0].kwargs["action"] == "csrf"


def test_wrapped_pool_timeout_is_recognised():
    from psycopg_pool import PoolTimeout

    wrapped = OperationalError("connection unavailable")
    wrapped.__cause__ = PoolTimeout("pool exhausted")

    assert has_pool_timeout(wrapped)
    assert not has_pool_timeout(OperationalError("other database error"))


@pytest.mark.django_db
@override_settings(DEBUG=False)
@pytest.mark.parametrize(
    ("method", "accept", "message"),
    [
        ("GET", "text/html", "then refresh this page"),
        ("POST", "text/html", "check whether your change went through"),
        ("GET", "application/json", "Try again in a few moments"),
    ],
)
def test_pool_timeout_in_middleware_returns_503(method, accept, message):
    from psycopg_pool import PoolTimeout

    wrapped = OperationalError("connection unavailable")
    wrapped.__cause__ = PoolTimeout("pool exhausted")

    with (
        patch.object(EditionMiddleware, "__call__", side_effect=wrapped),
        patch("gyrinx.security_events.track") as telemetry,
        patch(
            "gyrinx.security_events.database_pool_stats",
            return_value={"pool_size": 6, "pool_available": 0},
        ),
        patch(
            "django.template.context.RequestContext.bind_template",
            side_effect=AssertionError("Error rendering must skip context processors"),
        ),
    ):
        response = Client(raise_request_exception=False).generic(
            method, "/", HTTP_ACCEPT=accept
        )

    assert response.status_code == 503
    assert response["Retry-After"] == "10"
    assert response["Cache-Control"] == "no-store"
    assert response["Content-Type"].startswith(accept)
    assert message.encode() in response.content
    telemetry.assert_called_once()
    assert telemetry.call_args.args == ("db_pool_timeout",)
    labels = telemetry.call_args.kwargs
    assert labels["request_id"]
    assert labels["pool"] == {"pool_size": 6, "pool_available": 0}
    assert labels["error_id"].encode() in response.content


@pytest.mark.django_db
@override_settings(DEBUG=False)
def test_unhandled_exception_has_correlated_bounded_event():
    def fail_user_lookup():
        raise OperationalError("session unavailable")

    def fail_after_authentication(request):
        request.user = SimpleLazyObject(fail_user_lookup)
        raise ValueError("secret")

    with (
        patch.object(
            EditionMiddleware, "__call__", side_effect=fail_after_authentication
        ),
        patch("gyrinx.security_events.track") as telemetry,
    ):
        response = Client(raise_request_exception=False).get(
            "/", HTTP_X_CLOUD_TRACE_CONTEXT="0123456789abcdef0123456789abcdef/1"
        )

    assert response.status_code == 500
    exception_calls = [
        call
        for call in telemetry.call_args_list
        if call.args == ("http_request_exception",)
    ]
    assert len(exception_calls) == 1
    labels = exception_calls[0].kwargs
    assert labels["error_type"] == "ValueError"
    assert labels["request_id"]
    assert labels["trace_id"] == "0123456789abcdef0123456789abcdef"
    assert labels["error_id"].encode() in response.content
    assert "secret" not in str(labels)
    assert labels["actor_id"] is None


def test_pool_stats_use_existing_pool_without_opening_connection(monkeypatch):
    pool = Mock()
    pool.get_stats.return_value = {"pool_size": 6, "pool_available": 0}
    db = Mock()
    db._connection_pools = {"default": pool}
    monkeypatch.setattr("gyrinx.security_events.connections", {"default": db})
    monkeypatch.setattr(SecurityTelemetryMiddleware, "_last_pool_stats", 0.0)
    monkeypatch.setattr("gyrinx.middleware.monotonic", lambda: 120.0)

    with patch("gyrinx.middleware.track") as telemetry:
        SecurityTelemetryMiddleware._emit_pool_stats()

    telemetry.assert_called_once_with("db_pool_stats", pool_size=6, pool_available=0)
