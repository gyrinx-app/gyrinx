"""Project the existing Fighter Edit activity and history reads into React props."""

from dataclasses import asdict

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
    card = context.get("hire_time_card")
    if card:
        return {
            "act": card.act,
            "activityId": card.activity_id,
            "url": card.action,
            "title": card.title,
            "about": card.about,
            "help": card.help,
            "label": card.button_label,
            "facts": [asdict(fact) for fact in card.facts],
            "marked": card.marked,
            "equipHref": context["hire_time_equip_url"],
        }

    state = context.get("hire_time_state")
    if not state:
        return None
    return {
        "act": state.act,
        "activityId": state.activity_id,
        "url": context["hire_time_action_url"],
        "title": "Spend hire-time TP",
        "about": (
            "Reopen this action to correct it. Previous spending still counts."
            if state.act == "reopen"
            else "Spend this model's starting Trade Points at the Trading Post."
        ),
        "help": "",
        "label": state.button_label,
        "facts": [],
        "marked": False,
        "equipHref": "",
    }


def activity_props(context):
    """Use prepared facts only, including URLs already resolved for this player."""
    model_id = str(context["miniature"].pk)
    progression = context["progression"]
    return {
        "gangId": str(context["gang"].pk),
        "hireTime": _hire_time_props(context),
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
