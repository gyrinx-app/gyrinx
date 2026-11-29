"""The console's own pages, and the helpers an operation's page needs.

Kept out of ``admin.py`` deliberately: that module patches
``admin.site.__class__`` when imported, so an edition importing it would install
the maintenance site before ``gyrinx.analytics.admin`` runs and lose every
maintenance route (see ``gyrinx.maintenance.registry``). Everything here is
import-safe, so edition operation views can pull what they need from it.

These views are plain functions. Mounting them — including the superuser gate —
is ``admin.py``'s job, so no view can be published without the gate.
"""

import uuid as uuid_module
from datetime import timedelta

from django.conf import settings
from django.contrib import admin, messages
from django.contrib.admin.models import CHANGE, LogEntry
from django.db import connection, transaction
from django.db.models import Count
from django.http import HttpResponseForbidden, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone

from gyrinx.maintenance.models import Backfill
from gyrinx.maintenance.registry import operations, resolve_operation
from gyrinx.security_events import record_security_rejection
from gyrinx.site.models import WritePause
from gyrinx.site.write_pause import WritesPaused, pause_scope, resume_scope

__all__ = [
    "backfill_cancel_view",
    "backfill_detail_view",
    "clean_list_scope",
    "maintenance_index_view",
    "write_pause_view",
    "page_context",
    "running_guard",
    "superuser_only",
    "scrub_event_sessions_view",
]


def superuser_only(view):
    """Wrap an admin view in a superuser check.

    ``AdminSite.admin_view`` only enforces ``is_staff``; everything in the
    console can mutate production data, so it needs the tighter gate.
    """

    def wrapped(request, *args, **kwargs):
        if not (request.user.is_authenticated and request.user.is_superuser):
            record_security_rejection(
                request,
                "maintenance",
                "superuser_required",
                response_status=403,
                surface="admin",
                principal_kind="user",
            )
            return HttpResponseForbidden("Superuser required for maintenance views.")
        return view(request, *args, **kwargs)

    wrapped.__name__ = getattr(view, "__name__", "wrapped")
    return wrapped


def page_context(request, title, **extra):
    """Admin chrome plus a title — what every console page starts from."""
    return {**admin.site.each_context(request), "title": title, **extra}


def clean_list_scope(request):
    """Validate the optional list-scope input.

    Returns (list_id_or_None, error_message_or_None). A typo'd UUID is the
    most likely input on the incremental-rollout box — it must produce a
    friendly error, not a 500 from a UUID-typed ORM lookup.
    """
    raw = (request.POST.get("list_id") or request.GET.get("list_id") or "").strip()
    if not raw:
        return None, None
    try:
        return str(uuid_module.UUID(raw)), None
    except ValueError:
        return None, f"'{raw}' is not a valid UUID."


def running_guard(operation):
    """A RUNNING record for this operation, if any — one chain at a time.

    Idempotency makes a duplicate run harmless to the data, but it doubles
    the walk and muddles the audit trail. (If the task runner died and left
    a stale RUNNING record, mark it Failed in the Backfills admin first —
    except for the stat-advancement cleanup, which reads its own records to
    know what it already touched and ignores only Cancelled ones.)
    """
    return (
        Backfill.objects.filter(operation=operation, status=Backfill.Status.RUNNING)
        .order_by("-created")
        .first()
    )


def maintenance_index_view(request):
    ctx = page_context(
        request,
        "Maintenance",
        operations=_operations_listing(),
        recent_backfills=Backfill.objects.order_by("-created")[:25],
        write_pauses=WritePause.objects.order_by("scope"),
    )
    return render(request, "admin/maintenance/index.html", ctx)


def scrub_event_sessions_view(request):
    """Preview and start the bounded cleanup of legacy Event session keys."""
    from gyrinx.maintenance.tasks import (
        SESSION_SCRUB_OPERATION,
        count_legacy_session_keys,
        scrub_event_sessions,
    )

    if request.method == "POST":
        # Serialize the empty-to-running transition across admin processes.
        # Publish only after commit so the task can read its Backfill row.
        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                    ["gyrinx.maintenance", SESSION_SCRUB_OPERATION],
                )
            running = running_guard(SESSION_SCRUB_OPERATION)
            if running:
                messages.error(request, "A session-key cleanup is already running.")
                return HttpResponseRedirect(
                    reverse("admin:maintenance_backfill_detail", args=[running.pk])
                )
            remaining = count_legacy_session_keys()
            backfill = Backfill.objects.create(
                operation=SESSION_SCRUB_OPERATION,
                triggered_by=request.user,
                status=Backfill.Status.RUNNING if remaining else Backfill.Status.DONE,
                summary={"total": remaining, "cleared": 0, "remaining": remaining},
            )
        if remaining:
            try:
                scrub_event_sessions.enqueue(backfill_id=str(backfill.pk))
            except Exception:
                if Backfill.objects.filter(
                    pk=backfill.pk, status=Backfill.Status.RUNNING
                ).update(
                    status=Backfill.Status.FAILED,
                    error="The cleanup task could not be queued.",
                ):
                    messages.error(
                        request, "The cleanup task could not be queued. Try again."
                    )
            else:
                messages.success(request, "Session-key cleanup started.")
        else:
            messages.success(request, "No legacy session keys remain.")
        return HttpResponseRedirect(
            reverse("admin:maintenance_backfill_detail", args=[backfill.pk])
        )

    remaining = count_legacy_session_keys()
    return render(
        request,
        "admin/maintenance/scrub_event_sessions.html",
        page_context(request, "Clear legacy Event session keys", remaining=remaining),
    )


def write_pause_view(request, scope):
    pause = get_object_or_404(WritePause, scope=scope)
    if request.method == "POST":
        action = request.POST.get("action")
        try:
            if action == "pause":
                reason = request.POST.get("reason", "").strip()
                if not reason:
                    messages.error(request, "Enter a reason before pausing changes.")
                else:
                    pause = pause_scope(scope, actor=request.user, reason=reason)
                    LogEntry.objects.log_actions(
                        request.user.pk,
                        [pause],
                        CHANGE,
                        f"Paused writes (generation {pause.generation}): {reason}",
                    )
                    messages.success(request, f"Changes to {scope} are paused.")
            elif action == "resume":
                try:
                    generation = int(request.POST.get("generation", ""))
                except ValueError:
                    raise WritesPaused(
                        "Reload the page before resuming changes."
                    ) from None
                pause = resume_scope(scope, generation=generation, actor=request.user)
                LogEntry.objects.log_actions(
                    request.user.pk,
                    [pause],
                    CHANGE,
                    f"Resumed writes after generation {generation}.",
                )
                messages.success(request, f"Changes to {scope} resumed.")
        except WritesPaused as exc:
            messages.error(request, str(exc))
        return HttpResponseRedirect(
            reverse("admin:maintenance_write_pause", args=[scope])
        )
    pause.refresh_from_db()
    pause_overlong = bool(
        pause.paused_at
        and pause.paused_at
        <= timezone.now() - timedelta(seconds=settings.WRITE_PAUSE_OVERLONG_SECONDS)
    )
    return render(
        request,
        "admin/maintenance/write_pause.html",
        page_context(
            request,
            f"Write access: {scope}",
            pause=pause,
            pause_overlong=pause_overlong,
        ),
    )


def _operations_listing():
    """List runnable repairs with run counts, newest release date first.

    Undated repairs sort last. Release dates also order repairs that have
    never run.
    """
    ran = _runs_by_operation()
    listing = [
        {
            "key": op.operation,
            "name": op.name,
            "url": reverse(f"admin:{op.url_name}"),
            "description": op.description,
            "added": op.added,
            "runs": ran.get(op.operation, 0),
        }
        for op in operations()
    ]
    # Keep undated repairs last; preserve registration order for equal dates.
    listing.sort(key=lambda op: (op["added"] is None, _reverse_date(op["added"])))
    return listing


def _reverse_date(added):
    """A sort key putting later dates first."""
    return -added.toordinal() if added else 0


def _runs_by_operation():
    """How many records each operation has, in one query.

    ``order_by()`` clears the model's own ordering, which would otherwise
    join the created column into the grouping and count every row on its
    own.
    """
    return dict(
        Backfill.objects.values_list("operation")
        .order_by()
        .annotate(runs=Count("id"))
        .values_list("operation", "runs")
    )


def backfill_detail_view(request, pk):
    backfill = get_object_or_404(Backfill, pk=pk)
    # Use the operation's summary template, or render its summary as key/value pairs.
    operation = resolve_operation(backfill.operation)
    ctx = page_context(
        request,
        str(backfill),
        backfill=backfill,
        detail_template=operation.detail_template if operation else None,
    )
    return render(request, "admin/maintenance/backfill_detail.html", ctx)


def backfill_cancel_view(request, pk):
    """Request a stop for a RUNNING task chain. Sets the record to CANCELLED;
    the chain checks this at the top of its next batch and bails, so the run
    winds down within one batch (no infra intervention). No-op if the record
    is already terminal."""
    backfill = get_object_or_404(Backfill, pk=pk)
    detail_url = reverse("admin:maintenance_backfill_detail", args=[backfill.id])
    if request.method != "POST":
        return HttpResponseRedirect(detail_url)
    # Update only RUNNING records so cancellation cannot overwrite a completed result.
    updated = Backfill.objects.filter(pk=pk, status=Backfill.Status.RUNNING).update(
        status=Backfill.Status.CANCELLED, modified=timezone.now()
    )
    if updated:
        messages.success(
            request,
            "Cancel requested. The run will stop within one batch (the task "
            "checks this before starting each batch).",
        )
    else:
        backfill.refresh_from_db()
        messages.info(
            request,
            f"Nothing to cancel — this run is already {backfill.get_status_display()}.",
        )
    return HttpResponseRedirect(detail_url)
