"""Small, bounded audit records for rejected HTTP requests."""

import hashlib
import hmac
import re
import sys
from time import monotonic
from uuid import uuid4

from django.conf import settings
from django.core import signals
from django.core.exceptions import PermissionDenied, SuspiciousOperation
from django.db import connections
from django.dispatch import receiver
from django.http import Http404
from django.utils.functional import SimpleLazyObject
from psycopg_pool import PoolTimeout

from gyrinx.client_ip import get_client_ip
from gyrinx.tracker import track

_TRACE_ID = re.compile(r"^[0-9a-fA-F]{32}$")


def resolved_actor_id(request):
    """Return an actor only when authentication already resolved successfully."""
    user = request.__dict__.get("_cached_user", request.__dict__.get("user"))
    if user is None or isinstance(user, SimpleLazyObject):
        return None
    return str(user.pk) if user.is_authenticated else None


def request_route(request):
    """Use a route pattern, never a URL containing user input or query data."""
    match = getattr(request, "resolver_match", None)
    return match.route if match else "unresolved"


def request_id(request):
    if not hasattr(request, "_security_request_id"):
        request._security_request_id = uuid4().hex
    return request._security_request_id


def error_id(request):
    if not hasattr(request, "_security_error_id"):
        request._security_error_id = str(uuid4())
    return request._security_error_id


def trace_id(request):
    raw = request.META.get("HTTP_X_CLOUD_TRACE_CONTEXT", "").split("/", 1)[0]
    return raw.lower() if _TRACE_ID.fullmatch(raw) else None


def login_target_fingerprint(request):
    """Link rejected attempts against one login without logging its identifier."""
    try:
        raw = request.POST.get("login")
    except Exception:
        # An invalid or oversized body must not turn a rejection into a 500.
        return None
    if not isinstance(raw, str):
        return None
    normalized = raw.strip().casefold()
    if not normalized or len(normalized) > 512:
        return None
    return hmac.new(
        settings.SECRET_KEY.encode(),
        b"login-target\0" + normalized.encode(),
        hashlib.sha256,
    ).hexdigest()


def record_security_event(
    request,
    action,
    reason,
    *,
    outcome="rejected",
    response_status=None,
    surface=None,
    principal_kind=None,
    actor=None,
):
    user = actor if actor is not None else getattr(request, "user", None)
    track(
        "security_request",
        action=action,
        outcome=outcome,
        reason=reason,
        surface=surface,
        principal_kind=principal_kind,
        response_status=response_status,
        route=request_route(request),
        method=request.method,
        actor_id=str(user.pk) if user is not None and user.is_authenticated else None,
        target_fingerprint=login_target_fingerprint(request)
        if action == "login"
        else None,
        client_ip=get_client_ip(request),
        request_id=request_id(request),
        trace_id=trace_id(request),
    )


def record_security_rejection(request, action, reason, **kwargs):
    """Record a specific rejection and suppress the middleware fallback."""
    request._security_rejection_action = action
    record_security_event(request, action, reason, **kwargs)


def has_pool_timeout(exception):
    """Find a pool timeout behind Django's database exception wrapper."""
    seen = set()
    while exception is not None and id(exception) not in seen:
        if isinstance(exception, PoolTimeout):
            return True
        seen.add(id(exception))
        exception = exception.__cause__ or exception.__context__
    return False


def database_pool_stats():
    """Read the existing default pool without opening a database connection."""
    pools = getattr(connections["default"], "_connection_pools", {})
    pool = pools.get("default")
    return pool.get_stats() if pool is not None else None


def emit_pool_timeout(request):
    """Record a failed database checkout without exception or request contents."""
    track(
        "db_pool_timeout",
        error_id=error_id(request),
        route=request_route(request),
        request_id=request_id(request),
        trace_id=trace_id(request),
        pool=database_pool_stats(),
    )


@receiver(signals.got_request_exception)
def record_request_exception(sender, request, **kwargs):
    """Correlate an unhandled request failure with its pool or exception event."""
    exception = sys.exception()
    if exception is None or isinstance(
        exception, (Http404, PermissionDenied, SuspiciousOperation)
    ):
        return
    if has_pool_timeout(exception):
        emit_pool_timeout(request)
        return
    started = getattr(request, "_security_started_at", None)
    track(
        "http_request_exception",
        error_id=error_id(request),
        error_type=type(exception).__name__,
        route=request_route(request),
        method=request.method,
        actor_id=resolved_actor_id(request),
        client_ip=get_client_ip(request),
        duration_ms=(
            round((monotonic() - started) * 1000, 1) if started is not None else None
        ),
        request_id=request_id(request),
        trace_id=trace_id(request),
    )
