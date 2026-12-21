from dataclasses import asdict
from urllib.parse import urlencode
from uuid import uuid4

from django.middleware.csrf import get_token
from django.urls import reverse
from django.utils.text import capfirst

from n26.core.action_workflow import BUSINESS_FIELDS


def page_data(request, page, target, *, errors=None, conflict=False):
    context = page.context
    fighter = context["miniature"]
    record = context.get("record")
    form = context.get("form")
    values = {name: "" for name in BUSINESS_FIELDS}
    values.update(
        {
            "command_key": str(uuid4()),
            "gang_id": str(fighter.gang.pk),
            "revision": str(record.revision) if record else "",
            "target_kind": target.kind,
            "target_id": target.key,
            "target_step": target.step,
            "target_allowance": target.allowance or "",
            "target_pick": target.pick or "",
            "target_allowance_present": "1" if target.allowance is not None else "0",
            "target_pick_present": "1" if target.pick is not None else "0",
            "submitted_summary": "",
        }
    )
    if form:
        for name in form.fields:
            value = form[name].value()
            values[name] = "" if value is None else str(value)
    if context.get("decline_promotion"):
        values["request_key"] = str(context["promotion_request_key"])
    if request.method == "POST":
        for name in values:
            if name in request.POST:
                values[name] = request.POST[name]
    scalar_names = (
        "stage",
        "correction",
        "earned_threshold",
        "back",
        "back_href",
        "resume_href",
        "back_label",
        "done_href",
        "tactics_href",
        "weapon_bearer_href",
        "weapon_bearer_label",
        "visit_href",
        "blocked_visit_href",
        "visit_note",
        "cancel_href",
        "undo_href",
        "undo_label",
        "undo_detail",
        "correct_href",
        "change_href",
        "selection_summary",
        "outcome_href",
        "tracking_unavailable",
        "submit_label",
        "submit_variant",
        "roll_value",
        "advancement_title",
        "roll_explanation",
        "threshold_roll",
        "promotion_description",
        "decline_promotion",
        "skill_random",
        "skill_resolved",
        "skill_selected",
        "skill_title",
        "skill_description",
        "skill_confirmation",
        "skill_selected_group",
        "skill_empty",
        "selected_pick",
        "show_outcome",
        "outcome_description",
        "post_cycle_warning",
        "post_cycle_usage",
        "retained_payment",
        "retained_roll",
        "hold_reason",
        "keeps_stashed_weapons",
        "recovery_only",
    )
    facts = {name: context.get(name) for name in scalar_names}
    facts.update(
        {
            "outcome": record.recorded_outcome if record and record.outcome_id else "",
            "steps": [asdict(step) for step in context.get("steps", [])],
            "prices": [asdict(price) for price in context.get("prices", [])],
            "payments": [
                [asdict(fact) for fact in tally.facts]
                for tally in context.get("payment_tallies", [])
            ],
            "receipt": [asdict(fact) for fact in context.get("receipt", [])],
            "outcomes": context.get("outcomes", []),
            "tacticTables": [asdict(row) for row in context["tactic_tables"]]
            if "tactic_tables" in context
            else None,
            "medicalOptions": context.get("medical_options"),
            "fittings": context.get("fittings"),
            "weaponProfiles": context.get("weapon_profiles"),
            "wholeWeapons": context.get("whole_weapons", False),
            "modelChoices": context.get("model_choices"),
            "requireTargetSelection": context.get("require_target_selection", False),
            "effectSelection": context.get("effect_selection"),
            "items": [
                {
                    "key": row["key"],
                    "name": row["item"].item_name,
                    "current": row["item"].current_tier,
                    "tier": row["item"].candidate_tier,
                    "effect": row["item"].effect[:1].upper() + row["item"].effect[1:],
                    "before": row["item"].rating_before,
                    "after": row["item"].rating_after,
                }
                for row in context.get("item_options", [])
            ],
            "advancements": [
                {
                    "key": row["option"].id,
                    "name": row["option"].name,
                    "minimum": row["option"].roll_minimum,
                    "rating": row["option"].rating,
                    "forcedRandom": row["option"].forced_random,
                }
                for row in context.get("advancement_options", [])
            ],
            "roll": context.get("advancement_roll"),
            "skillRoll": context.get("skill_roll"),
            "skillResultRoll": context.get("skill_result_roll"),
            "skillGroups": context.get("skill_groups", []),
            "attempts": context.get("skill_attempts", []),
            "reviewChoice": context.get("review_choice"),
            "changes": context.get("change_preview", []),
        }
    )
    if facts["reviewChoice"]:
        facts["reviewChoice"] = {
            **facts["reviewChoice"],
            "description": capfirst(facts["reviewChoice"]["description"]),
        }
    draft_key = f"n26-action-draft:{request.user.pk}:{fighter.pk}:{target.kind}:{target.key}:{target.step}:{target.pick}:{target.allowance}"
    fields = list(form.fields) if form else []
    if context.get("dice_entry"):
        fields.append("table_dice")
        facts["diceEntry"] = context["dice_entry"]
    if context["stage"] == "review" and (review := facts["reviewChoice"]):
        if review.get("boon"):
            fields.extend(["roll_boon", "roll_override"])
        if review.get("modifiers"):
            fields.append("roll_modifiers")
        if review.get("choice"):
            fields.append("roll_choice")
            if review["choice"].get("fixed"):
                fields.append("roll_status")
                if request.method == "GET":
                    values["roll_status"] = (
                        "yes"
                        if review["choice"]["current"]
                        == review["choice"]["matched"]["value"]
                        else "no"
                    )
            if request.method == "GET" and (matched := review["choice"].get("matched")):
                values["roll_choice"] = matched["value"]
        if review.get("previous"):
            fields.append("roll_participant")
    values["draft_key"] = draft_key
    here = request.path
    recovery_href = (
        here
        + "?"
        + urlencode({**target.query, "recover": "1", "gang_id": str(fighter.gang.pk)})
    )
    return {
        "title": record.recorded_name
        if record and context["stage"] in {"done", "undo"}
        else str(context["action"]),
        "modelName": fighter.name,
        "gangName": fighter.gang.name,
        "gangHref": reverse("n26-gang", args=[fighter.gang.pk]),
        "modelHref": reverse("n26-edit-fighter", args=[fighter.pk]),
        "postCycleHref": context.get("post_cycle_href", ""),
        "postCycleName": context.get("post_cycle_name", ""),
        "facts": facts,
        "values": values,
        "errors": errors
        if errors is not None
        else dict(form.errors)
        if form and form.is_bound
        else {},
        "initialConflict": conflict,
        "fields": fields,
        "hiddenFields": [field.name for field in form.hidden_fields()] if form else [],
        "action": here + ("?" + request.GET.urlencode() if request.GET else ""),
        "commandHref": reverse("n26-action-command", args=[fighter.pk]),
        "displayHref": reverse("n26-action-display", args=[fighter.pk])
        + "?"
        + urlencode(
            {
                "target_kind": target.kind,
                "target_id": target.key,
                "target_step": target.step,
                "target_allowance": target.allowance or "",
                "target_pick": target.pick or "",
                "target_allowance_present": "1"
                if target.allowance is not None
                else "0",
                "target_pick_present": "1" if target.pick is not None else "0",
                **(
                    {"recover": "1", "gang_id": str(fighter.gang.pk)}
                    if request.GET.get("recover") == "1"
                    else {}
                ),
            }
        ),
        "csrfToken": get_token(request),
        "recoveryKey": f"n26-action:{request.user.pk}:{fighter.gang.pk}:{fighter.pk}",
        "draftKey": draft_key,
        "draftScope": f"n26-action-draft:{request.user.pk}:{fighter.pk}:",
        "recoveryHref": recovery_href,
        "signInHref": reverse("account_login")
        + "?"
        + urlencode({"next": recovery_href}),
    }
