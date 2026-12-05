"""Platform middleware — edition-agnostic request handling."""

import logging
from datetime import datetime
from threading import Lock
from time import monotonic
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.exceptions import DisallowedHost, RequestDataTooBig
from django.db import connections
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseRedirect
from django.shortcuts import render
from django.template import TemplateDoesNotExist, TemplateSyntaxError
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_vary_headers

from gyrinx.editions import (
    COOKIE_MAX_AGE,
    COOKIE_NAME,
    N23,
    N26,
    PARAM,
    chosen_edition,
    edition_for_path,
    remembered_edition,
)
from gyrinx.impersonation import (
    IMPERSONATE_KEY,
    IMPERSONATE_LOG_KEY,
    IMPERSONATE_MAX_AGE_SECONDS,
    IMPERSONATE_SESSION_KEYS,
    IMPERSONATE_STARTED_KEY,
    can_impersonate,
)
from gyrinx.request_context import bind_request_correlation, reset_request_correlation
from gyrinx.security_events import (
    record_security_event,
    request_id,
    request_route,
    trace_id,
)
from gyrinx.timezones import resolve_request_timezone
from gyrinx.tracker import track

logger = logging.getLogger(__name__)


class ValidateHostMiddleware:
    """Reject invalid hosts before tracing or static serving reads the request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            request.get_host()
        except DisallowedHost:
            record_security_event(
                request, "request", "invalid_host", response_status=400
            )
            return HttpResponseBadRequest()
        return self.get_response(request)


class SecurityTelemetryMiddleware:
    """Record rejected requests and route-level latency without request secrets."""

    _ACCOUNT_ROUTES = {
        "account_login": "login",
        "account_signup": "signup",
        "account_reauthenticate": "reauthentication",
        "account-settings": "email",
        "account_email": "email",
        "account_change_password": "password",
        "account_set_password": "password",
        "account_reset_password": "credential_reset",  # nosec B105 - route category
        "account_confirm_password_reset_code": "credential_reset",  # nosec B105
        "account_complete_password_reset": "credential_reset",  # nosec B105
        "account_reset_password_from_key": "credential_reset",  # nosec B105
        "account_confirm_login_code": "login_code",
        "account_request_login_code": "login_code",
        "mfa_authenticate": "mfa",
        "mfa_reauthenticate": "mfa",
        "mfa_activate_totp": "mfa_management",
        "mfa_deactivate_totp": "mfa_management",
        "mfa_add_webauthn": "mfa_management",
        "mfa_remove_webauthn": "mfa_management",
        "mfa_generate_recovery_codes": "mfa_management",
        "usersessions_list": "session_management",
    }
    _ACCOUNT_ROUTES_BY_PATTERN = {
        "accounts/email/": "email",
        "accounts/password/change/": "password",
        "accounts/password/set/": "password",
        "accounts/sessions/": "session_management",
    }
    _pool_stats_lock = Lock()
    _last_pool_stats = 0.0

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = monotonic()
        request._security_started_at = started
        correlation_token = bind_request_correlation(
            request_id(request), trace_id(request)
        )
        try:
            return self._handle(request, started)
        finally:
            reset_request_correlation(correlation_token)

    def _handle(self, request, started):
        response = self.get_response(request)
        status = response.status_code
        match = getattr(request, "resolver_match", None)
        specific_rejection = getattr(request, "_security_rejection_action", None)
        if (
            not specific_rejection
            and request.method == "POST"
            and match
            and (
                status in (400, 401, 403, 429)
                or (
                    status == 200
                    and not response.get("Content-Type", "").startswith(
                        "application/json"
                    )
                )
            )
        ):
            action = self._ACCOUNT_ROUTES.get(
                match.url_name
            ) or self._ACCOUNT_ROUTES_BY_PATTERN.get(match.route)
            if action:
                record_security_event(
                    request,
                    action,
                    "rate_limited" if status == 429 else "form_rejected",
                    response_status=status,
                )
                specific_rejection = action
        if status == 403 and not specific_rejection:
            record_security_event(
                request, "permission", "forbidden", response_status=status
            )
        elif (
            not specific_rejection
            and status in (301, 302, 303, 307, 308)
            and (not match or match.url_name != "account_logout")
            and urlsplit(response.get("Location", "")).path
            in ("/accounts/login/", "/admin/login/")
        ):
            record_security_event(
                request, "permission", "login_required", response_status=status
            )
        # Cloud Run already records every request. Emit route and duration for
        # failures and a bounded sample of successful application responses.
        if status >= 400 or int(request._security_request_id[:4], 16) % 10 == 0:
            track(
                "http_route_response",
                route=request_route(request),
                method=request.method,
                status=status,
                duration_ms=round((monotonic() - started) * 1000, 1),
                request_id=request._security_request_id,
                trace_id=trace_id(request),
                sampled=status < 400,
            )
        try:
            self._emit_pool_stats()
        except Exception:
            logger.exception("Failed to emit database pool stats")
        return response

    @classmethod
    def _emit_pool_stats(cls):
        now = monotonic()
        if now - cls._last_pool_stats < 60:
            return
        with cls._pool_stats_lock:
            if now - cls._last_pool_stats < 60:
                return
            # Django keeps one pool per process/alias. Reading the registry
            # avoids creating a pool solely to report that it is unused.
            pool = getattr(connections["default"], "_connection_pools", {}).get(
                "default"
            )
            if pool is None:
                return
            stats = pool.get_stats()
            cls._last_pool_stats = now
        track("db_pool_stats", **stats)


class ClearLoggingRequestMiddleware:
    """
    Clear google.cloud.logging's per-thread request reference after each
    response.

    The upstream RequestMiddleware stores the request in a thread-local and
    never removes it. Under a threaded server (gunicorn gthread) threads are
    reused, so each pool thread would otherwise pin its most recent request —
    user, session, any in-memory upload buffer — indefinitely, and log records
    emitted on that thread outside a request would pick up the stale request
    for trace correlation. Must sit above RequestMiddleware in MIDDLEWARE so
    this clear runs after the response is fully generated.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        finally:
            from google.cloud.logging_v2.handlers.middleware.request import (
                _thread_locals,
            )

            _thread_locals.request = None


class RequestSizeExceptionMiddleware:
    """
    Middleware to catch RequestDataTooBig exceptions and return a 400 response.

    This ensures that overly large requests are properly handled as client errors
    (400 Bad Request) instead of server errors (500 Internal Server Error).

    The issue is that Django's default exception handling doesn't always properly
    convert RequestDataTooBig (a SuspiciousOperation) to a 400 response,
    especially when the exception is raised during middleware processing
    (like CSRF middleware) before the view is called.

    See: https://github.com/gyrinx-app/gyrinx/issues/1097
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        """
        Process exceptions raised during request handling.

        If the exception is RequestDataTooBig, return a 400 Bad Request response
        instead of letting it bubble up as a 500 error.
        """
        if isinstance(exception, RequestDataTooBig):
            context = {
                "error_code": 400,
                "error_message": "Request Too Large",
                "error_description": (
                    "The request body is too large. "
                    "Please reduce the size of your upload."
                ),
            }
            try:
                return render(request, "errors/error.html", context, status=400)
            except TemplateDoesNotExist, TemplateSyntaxError:
                # Fallback to simple response if template rendering fails
                return HttpResponse(
                    "400 Bad Request: The request body is too large.",
                    status=400,
                    content_type="text/plain",
                )
        return None


class EditionMiddleware:
    """Set the current edition and remember it for signed-in users.

    Run after AuthenticationMiddleware. Edition pages update the preference
    cookie; shared pages use it without updating it. GET and HEAD requests to
    the site root redirect to N26 when that is the remembered edition. An
    explicit edition parameter overrides the preference.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path_edition = edition_for_path(request.path)
        chosen = chosen_edition(request)
        user = getattr(request, "user", None)
        signed_in = user is not None and user.is_authenticated
        remembered = remembered_edition(request) if signed_in else None

        request.path_edition = path_edition
        request.edition = chosen or path_edition or remembered or N23

        # Remove the override so shared links do not change another user's preference.
        if chosen is not None and request.method in ("GET", "HEAD"):
            response = HttpResponseRedirect(self._address_itself(request))
            self._remember(request, response, chosen, remembered, signed_in)
            return response

        if (
            signed_in
            and remembered == N26
            and request.path == "/"
            and request.method in ("GET", "HEAD")
        ):
            response = HttpResponseRedirect(reverse("n26-dashboard"))
            # Cache the redirect separately for each cookie value.
            patch_vary_headers(response, ("Cookie",))
            return response

        response = self.get_response(request)
        self._remember(request, response, path_edition, remembered, signed_in)
        return response

    @staticmethod
    def _address_itself(request):
        """Remove all edition parameters to prevent redirect loops."""
        params = request.GET.copy()
        params.pop(PARAM, None)
        query = params.urlencode()
        return f"{request.path}?{query}" if query else request.path

    @staticmethod
    def _remember(request, response, edition, remembered, signed_in):
        """Update the preference only for a signed-in user with a changed edition.

        Shared pages supply no edition and must leave the cookie unchanged.
        """
        if not signed_in or edition is None or edition == remembered:
            return
        response.set_cookie(
            COOKIE_NAME,
            edition,
            max_age=COOKIE_MAX_AGE,
            samesite="Lax",
            secure=request.is_secure(),
            httponly=True,
        )


class ImpersonationMiddleware:
    """Swap ``request.user`` to an impersonated user when an admin is impersonating.

    Runs after ``AuthenticationMiddleware`` / allauth, so ``request.user`` is the
    real, authenticated admin when we check permission — and before the view, so the
    swap flows through everything derived from ``request.user`` (simple-history
    attribution, the ``CampaignAction`` / ``ListAction`` ledgers, permissions,
    notifications, templates). The admin's login is never touched; impersonation
    lives entirely in the session as a per-request overlay.

    Only the auth layer knows: ``request.impersonator`` holds the real admin and
    ``request.is_impersonating`` is set while the overlay is active.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.impersonator = None
        request.is_impersonating = False
        self._maybe_impersonate(request)
        return self.get_response(request)

    def _maybe_impersonate(self, request):
        session = getattr(request, "session", None)
        if session is None:
            return

        target_id = session.get(IMPERSONATE_KEY)
        if not target_id:
            return

        admin = getattr(request, "user", None)

        # The real principal must still be allowed to impersonate. If the admin
        # logged out or lost superuser, drop the overlay immediately.
        if not can_impersonate(admin):
            self._stop(session, "revoked")
            return

        # Never impersonate on the Django admin — the admin keeps admin access and
        # a guaranteed escape hatch even when the target isn't staff.
        if request.path.startswith("/admin/"):
            return

        # Auto-expire long-running sessions.
        if self._expired(session):
            self._stop(session, "expired")
            return

        target = get_user_model().objects.filter(pk=target_id, is_active=True).first()
        if target is None or target.pk == admin.pk:
            self._stop(session, "revoked")
            return

        request.impersonator = admin
        request.user = target
        request.is_impersonating = True

    @staticmethod
    def _expired(session):
        started = session.get(IMPERSONATE_STARTED_KEY)
        if not started:
            return False
        try:
            started_dt = datetime.fromisoformat(started)
        except TypeError, ValueError:
            # Unparseable timestamp — treat as expired so we fail closed.
            return True
        return (
            timezone.now() - started_dt
        ).total_seconds() > IMPERSONATE_MAX_AGE_SECONDS

    @staticmethod
    def _stop(session, reason):
        """Close the open log for this session and clear the overlay keys."""
        log_id = session.get(IMPERSONATE_LOG_KEY)
        if log_id:
            from gyrinx.site.models import ImpersonationLog

            ImpersonationLog.objects.filter(pk=log_id, ended_at__isnull=True).update(
                ended_at=timezone.now(), ended_reason=reason
            )
        for key in IMPERSONATE_SESSION_KEYS:
            session.pop(key, None)


class TimezoneMiddleware:
    """Activate the reader's timezone so ``|date`` and ``localtime`` follow it.

    Must sit after ``ImpersonationMiddleware`` so an overlay uses the target's
    zone rather than the admin's. The zone is deactivated after the response
    so a pooled worker cannot leak it into the next request.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        tzname = resolve_request_timezone(request)
        request.timezone_name = tzname
        if tzname:
            timezone.activate(ZoneInfo(tzname))
        else:
            timezone.deactivate()
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
