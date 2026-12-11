"""Task execution monitoring, transition history and local queue cleanup."""

from django.contrib import admin
from django.http import HttpRequest
from django.urls import NoReverseMatch, reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import SafeString

from gyrinx.tasks.models import (
    QueuedTask,
    TaskExecution,
    TaskExecutionStateTransition,
)


@admin.register(TaskExecution)
class TaskExecutionAdmin(admin.ModelAdmin):
    """Admin view for task executions."""

    list_display = [
        "id_short",
        "task_name",
        "status_badge",
        "enqueued_at",
        "started_at",
        "finished_at",
        "duration_display",
    ]
    list_filter = ["status", "task_name"]
    search_fields = ["id", "task_id", "task_name"]
    readonly_fields = [
        "id",
        "task_id",
        "task_name",
        "status",
        "args",
        "kwargs",
        "related_links",
        "return_value",
        "error_message",
        "error_traceback",
        "enqueued_at",
        "started_at",
        "finished_at",
        "created",
        "modified",
    ]
    ordering = ["-enqueued_at"]
    date_hierarchy = "enqueued_at"

    fieldsets = (
        (
            "Task Info",
            {
                "fields": (
                    "id",
                    "task_id",
                    "task_name",
                    "status",
                    "args",
                    "kwargs",
                    "related_links",
                ),
            },
        ),
        (
            "Timing",
            {
                "fields": ("enqueued_at", "started_at", "finished_at"),
            },
        ),
        (
            "Result",
            {
                "fields": ("return_value",),
                "classes": ("collapse",),
            },
        ),
        (
            "Error Details",
            {
                "fields": ("error_message", "error_traceback"),
                "classes": ("collapse",),
            },
        ),
        (
            "Metadata",
            {
                "fields": ("created", "modified"),
                "classes": ("collapse",),
            },
        ),
    )

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Disable adding tasks through admin."""
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: TaskExecution | None = None
    ) -> bool:
        """Disable editing tasks through admin."""
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: TaskExecution | None = None
    ) -> bool:
        """Allow deletion for cleanup purposes."""
        return True

    @admin.display(description="ID")
    def id_short(self, obj: TaskExecution) -> str:
        """Display shortened UUID."""
        return str(obj.id)[:8]

    @admin.display(description="Status")
    def status_badge(self, obj: TaskExecution) -> SafeString:
        """Display status with color-coded badge."""
        colors = {
            "READY": "#6c757d",  # gray
            "RUNNING": "#0d6efd",  # blue
            "SUCCESSFUL": "#198754",  # green
            "FAILED": "#dc3545",  # red
        }
        color = colors.get(obj.status, "#6c757d")
        return format_html(
            '<span style="background-color: {}; color: white; padding: 2px 8px; '
            'border-radius: 3px; font-size: 11px;">{}</span>',
            color,
            obj.status,
        )

    @admin.display(description="Duration")
    def duration_display(self, obj: TaskExecution) -> str:
        """Display task duration if available."""
        duration = obj.duration
        if duration:
            total_seconds = duration.total_seconds()
            if total_seconds < 1:
                return f"{total_seconds * 1000:.0f}ms"
            elif total_seconds < 60:
                return f"{total_seconds:.2f}s"
            else:
                minutes = int(total_seconds // 60)
                seconds = total_seconds % 60
                return f"{minutes}m {seconds:.0f}s"
        return "-"

    @admin.display(description="Related objects")
    def related_links(self, obj: TaskExecution) -> SafeString | str:
        """Link supported task keyword IDs to their admin objects.

        The task-specific mapping supplies each keyword, admin route and label.
        Omit absent IDs and routes that are not installed.
        """
        kwargs = obj.kwargs or {}
        # (kwargs key, admin change-view name, label)
        specs_by_task = {
            "complete_campaign_list_clone": [
                ("campaign_id", "admin:core_campaign_change", "Campaign"),
                ("stub_id", "admin:core_list_change", "Stub list"),
                ("original_list_id", "admin:core_list_change", "Original list"),
            ],
        }
        specs = specs_by_task.get(obj.task_name, [])
        rows = []
        for key, url_name, label in specs:
            obj_id = kwargs.get(key)
            if not obj_id:
                continue
            try:
                rows.append((reverse(url_name, args=[obj_id]), label))
            except NoReverseMatch:
                continue
        if not rows:
            return "-"
        return format_html_join(
            " · ", '<a href="{}">{}</a>', ((url, label) for url, label in rows)
        )


@admin.register(QueuedTask)
class QueuedTaskAdmin(admin.ModelAdmin):
    """Inspect undelivered and retrying local queue records.

    Successful or exhausted deliveries remove their queue record. Production
    uses Pub/Sub rather than this local queue.
    """

    list_display = [
        "id_short",
        "task_name",
        "attempts_display",
        "available_at",
        "locked_by",
        "locked_until",
    ]
    list_filter = ["task_name", "locked_by"]
    search_fields = ["id", "task_id", "task_name"]
    readonly_fields = [
        "id",
        "task_id",
        "task_name",
        "args",
        "kwargs",
        "enqueued_at",
        "available_at",
        "attempts",
        "max_attempts",
        "locked_until",
        "locked_by",
        "last_error",
        "created",
        "modified",
    ]
    ordering = ["available_at", "created"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: QueuedTask | None = None
    ) -> bool:
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: QueuedTask | None = None
    ) -> bool:
        """Allow deletion so a stuck/poison row can be cleared by hand."""
        return True

    @admin.display(description="ID")
    def id_short(self, obj: QueuedTask) -> str:
        return str(obj.id)[:8]

    @admin.display(description="Attempts")
    def attempts_display(self, obj: QueuedTask) -> str:
        return f"{obj.attempts}/{obj.max_attempts}"


@admin.register(TaskExecutionStateTransition)
class TaskExecutionStateTransitionAdmin(admin.ModelAdmin):
    """Admin view for task execution state transitions."""

    list_display = [
        "id_short",
        "instance_short",
        "transition_display",
        "transitioned_at",
    ]
    list_filter = ["to_status", "from_status"]
    search_fields = ["instance__id", "instance__task_id"]
    readonly_fields = [
        "id",
        "instance",
        "from_status",
        "to_status",
        "transitioned_at",
        "metadata",
    ]
    ordering = ["-transitioned_at"]
    date_hierarchy = "transitioned_at"

    def has_add_permission(self, request: HttpRequest) -> bool:
        """Disable adding transitions through admin."""
        return False

    def has_change_permission(
        self, request: HttpRequest, obj: TaskExecutionStateTransition | None = None
    ) -> bool:
        """Disable editing transitions through admin."""
        return False

    def has_delete_permission(
        self, request: HttpRequest, obj: TaskExecutionStateTransition | None = None
    ) -> bool:
        """Disable deleting transitions through admin."""
        return False

    @admin.display(description="ID")
    def id_short(self, obj: TaskExecutionStateTransition) -> str:
        """Display shortened UUID."""
        return str(obj.id)[:8]

    @admin.display(description="Task")
    def instance_short(self, obj: TaskExecutionStateTransition) -> str:
        """Display shortened task ID."""
        return str(obj.instance_id)[:8]

    @admin.display(description="Transition")
    def transition_display(self, obj: TaskExecutionStateTransition) -> str:
        """Display transition as arrow."""
        if obj.from_status:
            return f"{obj.from_status} → {obj.to_status}"
        return f"(initial) → {obj.to_status}"
