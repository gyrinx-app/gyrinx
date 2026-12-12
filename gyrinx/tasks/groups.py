import logging

from gyrinx.tasks.models import TaskExecution

logger = logging.getLogger(__name__)

TERMINAL_STATUSES = ("SUCCESSFUL", "FAILED")


def enqueue_in_group(task, *, group_key, label="", **kwargs):
    result = task.enqueue(**kwargs)
    task_id = getattr(result, "id", None)
    if task_id:
        try:
            updated = TaskExecution.objects.filter(task_id=task_id).update(
                group_key=group_key, label=label
            )
            if not updated:
                logger.warning(
                    "No TaskExecution row for task %s to tag with group_key=%s "
                    "(it won't show in group status)",
                    task_id,
                    group_key,
                )
        except Exception:
            logger.exception(
                "Failed to tag task %s with group_key=%s", task_id, group_key
            )
    return result


def group_status(group_key):
    units = list(
        TaskExecution.objects.filter(group_key=group_key)
        .order_by("enqueued_at")
        .values("task_id", "label", "status")
    )
    counts = {
        "total": len(units),
        "successful": sum(1 for u in units if u["status"] == "SUCCESSFUL"),
        "failed": sum(1 for u in units if u["status"] == "FAILED"),
        "running": sum(1 for u in units if u["status"] == "RUNNING"),
        "ready": sum(1 for u in units if u["status"] == "READY"),
    }
    counts["pending"] = counts["running"] + counts["ready"]
    complete = bool(units) and all(u["status"] in TERMINAL_STATUSES for u in units)
    return {
        "group": group_key,
        "complete": complete,
        "counts": counts,
        "units": units,
    }
