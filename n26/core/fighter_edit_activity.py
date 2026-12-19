"""Project the existing Fighter Edit activity and history reads into React props."""

from dataclasses import asdict
from uuid import uuid4

from django.contrib.humanize.templatetags.humanize import naturaltime
from django.urls import reverse
from django.utils import formats, timezone

from n26.core.action_flow_display import action_panel_props


def _time_props(when):
    if when is None:
        return None
    local = timezone.localtime(when)
    return {
        "iso": local.isoformat(),
        "relative": naturaltime(local),
        "absolute": formats.date_format(local, "DATETIME_FORMAT"),
    }


def _hire_time_props(context):
    review = context.get("hire_time_review")
    if review is None:
        return None
    state = review.state
    return {
        "act": state.act,
        "activityId": state.activity_id,
        "revision": review.revision,
        "requestKey": str(uuid4()),
        "url": context["hire_time_action_url"],
        "title": "Hire-time Trade Points",
        "about": {
            "start": "Spend this model’s personal Trade Points at the Trading Post.",
            "finish": "Complete the action when you have finished equipping this model.",
            "reopen": "Reopen this action to correct it. Previous spending still counts.",
        }[state.act],
        "label": state.button_label,
        "facts": [asdict(fact) for fact in review.facts],
        "remaining": review.remaining,
        "equipHref": context["hire_time_equip_url"],
    }


def activity_props(context):
    """Use prepared facts only, including URLs already resolved for this player."""
    model_id = str(context["miniature"].pk)
    progression = context["progression"]
    return {
        "gangId": str(context["gang"].pk),
        "hireTime": _hire_time_props(context),
        "commandHref": reverse("n26-action-command", args=[model_id]),
        "marks": [
            {
                "href": item["href"],
                "name": panel.name,
                "threshold": item["threshold"],
                "target": item["target"],
                "requestKey": str(uuid4()),
            }
            for panel in context["action_panels"]
            for item in panel.menu
            if "target" in item
        ],
        "panels": action_panel_props(context["action_panels"]),
        "missingCounters": [
            {"id": str(counter.pk), "name": str(counter)}
            for counter in context["missing_progression_counters"]
        ],
        "rankSummaries": [
            {
                "id": str(rank.table_id),
                "table": rank.table_name,
                "counter": rank.counter_name,
                "value": rank.value,
                "title": rank.current_title,
                "nextThreshold": rank.next_threshold,
                "nextTitle": rank.next_title,
                "remaining": rank.remaining,
            }
            for rank in progression.summaries
        ],
        "rankHistory": [
            {
                "tableId": str(rank.table_id),
                "table": rank.table_name,
                "counter": rank.counter_name,
                "threshold": rank.threshold,
                "title": rank.title,
                "state": rank.state_label,
                "action": rank.action_name,
                "result": rank.result,
                "receiptHref": reverse(
                    "n26-action-flow", args=[model_id, rank.record_id, "done"]
                )
                if rank.record_id and rank.state == "completed"
                else "",
            }
            for rank in progression.history
        ],
        "actionHistory": [
            {
                "id": str(panel.action_id),
                "name": panel.name,
                "results": [
                    {
                        "id": str(result.key),
                        "label": result.label,
                        "href": result.href,
                        "detail": result.detail,
                        "time": _time_props(result.when),
                        "threshold": result.earned_threshold,
                        "reportHref": result.report_href,
                        "appliedByHand": result.applied_by_hand,
                        "reopenHref": result.reopen_href,
                        "commandKey": result.command_key,
                        "revision": result.revision,
                        "undoHref": result.undo_href,
                    }
                    for result in panel.completed
                ],
            }
            for panel in context["action_history_panels"]
        ],
        "results": [
            {
                "name": result.name,
                "kind": result.kind,
                "removed": result.removed,
                "time": _time_props(result.when),
            }
            for result in context["result_history"]
        ],
    }
