import hashlib
import hmac
import json
import logging
import re
from enum import Enum
from typing import Self

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models

from gyrinx.analytics.nouns import Edition, edition_for_noun, noun_choices
from gyrinx.base_models import AppBase
from gyrinx.client_ip import get_client_ip
from gyrinx.request_context import current_request_correlation
from gyrinx.tracker import track
from gyrinx.typed_manager import HistoryAwareObjects

logger = logging.getLogger(__name__)
SENSITIVE_CONTEXT_KEY = re.compile(
    r"password|passwd|passphrase|secret|token|session[_-]?key|session[_-]?id|authorization|cookie|api[_-]?key|credential|signature",
    re.IGNORECASE,
)


def redact_sensitive_context(value):
    if isinstance(value, dict):
        return {
            key: "[redacted]"
            if SENSITIVE_CONTEXT_KEY.search(str(key))
            else redact_sensitive_context(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_sensitive_context(item) for item in value]
    return value


class EventVerb(models.TextChoices):
    CREATE = "create", "Create"
    UPDATE = "update", "Update"
    DELETE = "delete", "Delete"
    VIEW = "view", "View"

    ARCHIVE = "archive", "Archive"
    RESTORE = "restore", "Restore"

    SUBMIT = "submit", "Submit"
    CONFIRM = "confirm", "Confirm"

    JOIN = "join", "Join"
    LEAVE = "leave", "Leave"

    ASSIGN = "assign", "Assign"
    UNASSIGN = "unassign", "Unassign"

    ACTIVATE = "activate", "Activate"
    DEACTIVATE = "deactivate", "Deactivate"

    APPROVE = "approve", "Approve"
    REJECT = "reject", "Reject"

    IMPORT = "import", "Import"
    EXPORT = "export", "Export"

    ADD = "add", "Add"
    REMOVE = "remove", "Remove"
    CLONE = "clone", "Clone"
    RESET = "reset", "Reset"

    LOGIN = "login", "Login"
    LOGOUT = "logout", "Logout"
    SIGNUP = "signup", "Signup"

    CLICK = "click", "Click"


class EventField(models.TextChoices):
    PASSWORD = "password", "Password"
    EMAIL = "email", "Email"
    MFA = "mfa", "Multi-Factor Authentication"
    SESSION = "session", "Session"

    INFO = "info", "Info"
    STATS = "stats", "Stats"


class Event(AppBase):
    objects: HistoryAwareObjects[Self]

    noun = models.CharField(
        max_length=50,
        choices=noun_choices,
        help_text="The type of object being acted upon",
    )
    verb = models.CharField(
        max_length=50, choices=EventVerb.choices, help_text="The action being performed"
    )

    edition = models.CharField(
        max_length=20,
        choices=Edition.choices,
        default=Edition.UNKNOWN,
        db_index=True,
        help_text="The edition (or the platform) the action happened in",
    )

    object_id = models.UUIDField(
        null=True, blank=True, help_text="UUID of the object being acted upon"
    )
    object_type = models.ForeignKey(
        ContentType,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        help_text="Type of the object for generic relations",
    )
    object = GenericForeignKey("object_type", "object_id")

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True,
        help_text="IP address of the user when the action was taken",
    )

    session_fingerprint = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        help_text="One-way identifier used to link events from the same session.",
    )
    request_id = models.CharField(max_length=32, null=True, blank=True, db_index=True)
    trace_id = models.CharField(max_length=32, null=True, blank=True, db_index=True)

    field = models.CharField(
        max_length=50,
        choices=EventField.choices,
        null=True,
        blank=True,
        help_text="The field being modified for UPDATE events",
    )

    context = models.JSONField(
        default=dict, blank=True, help_text="Additional context data in JSON format"
    )

    class Meta:
        db_table = "core_event"
        verbose_name = "event"
        verbose_name_plural = "events"
        ordering = ["-created"]
        indexes = [
            models.Index(fields=["-created"]),
            models.Index(fields=["noun", "verb"]),
            models.Index(fields=["owner"]),
            models.Index(fields=["object_type", "object_id"]),
        ]

    def __str__(self):
        return f"{self.owner} {self.verb} {self.noun} at {self.created}"

    def save(self, *args, **kwargs):
        if not self.edition or self.edition == Edition.UNKNOWN:
            self.edition = edition_for_noun(self.noun)

        self.context = redact_sensitive_context(self.context)

        super().save(*args, **kwargs)

        try:
            track(
                f"event_{self.verb}_{self.noun}",
                n=1,
                value=None,
                id=str(self.id),
                noun=self.noun,
                verb=self.verb,
                edition=self.edition,
                user_id=str(self.owner_id) if self.owner_id else None,
                username=self.owner.username if self.owner else None,
                object_id=str(self.object_id) if self.object_id else None,
                object_type=self.object_type.model if self.object_type else None,
                ip_address=self.ip_address,
                session_fingerprint=self.session_fingerprint,
                request_id=self.request_id,
                trace_id=self.trace_id,
                field=self.field,
                context=self.context,
            )
        except Exception as exc:
            logger.error(
                "Failed to log event to stream",
                extra={"error_type": type(exc).__name__},
            )


def ensure_json_serializable(data):
    if isinstance(data, dict):
        return {k: ensure_json_serializable(v) for k, v in data.items()}
    elif isinstance(data, (list, tuple)):
        return [ensure_json_serializable(item) for item in data]
    elif isinstance(data, (str, int, float, bool, type(None))):
        return data
    elif isinstance(data, Enum):
        return data.value
    else:
        try:
            json.dumps(data)
            return data
        except TypeError, ValueError:
            return str(data)


BOT_USER_AGENT_RE = re.compile(
    r"bot|crawler|spider|slurp|read-aloud|bingpreview|facebookexternalhit",
    re.IGNORECASE,
)


def is_bot_request(request):
    user_agent = request.META.get("HTTP_USER_AGENT", "")
    return bool(BOT_USER_AGENT_RE.search(user_agent))


def fingerprint_session(session_key):
    if not session_key:
        return None
    return hmac.new(
        settings.SECRET_KEY.encode(), session_key.encode(), hashlib.sha256
    ).hexdigest()


def log_event(
    user, noun, verb, object=None, request=None, ip_address=None, field=None, **context
):
    try:
        if (
            request is not None
            and verb in (EventVerb.VIEW, EventVerb.CLICK)
            and is_bot_request(request)
        ):
            return None

        session_fingerprint = None
        if (
            request
            and hasattr(request, "session")
            and hasattr(request.session, "session_key")
        ):
            session_fingerprint = fingerprint_session(request.session.session_key)

        if not ip_address and request:
            ip_address = get_client_ip(request)

        correlation = current_request_correlation()
        event_data = {
            "owner": user,
            "noun": noun,
            "verb": verb,
            "ip_address": ip_address,
            "session_fingerprint": session_fingerprint,
            "request_id": correlation.request_id if correlation else None,
            "trace_id": correlation.trace_id if correlation else None,
            "field": field,
            "context": ensure_json_serializable(context),
        }

        if object:
            object_id = object.pk
            as_uuid = getattr(object_id, "to_uuid", None)
            event_data["object_id"] = object_id if as_uuid is None else as_uuid()
            event_data["object_type"] = ContentType.objects.get_for_model(object)

        return Event.objects.create(**event_data)
    except Exception as exc:
        logger.error(
            "Failed to log event: %s %s",
            noun,
            verb,
            extra={
                "user_id": getattr(user, "id", None),
                "noun": noun,
                "verb": verb,
                "error_type": type(exc).__name__,
            },
        )
        return None
