"""Retryable changes to a single battle under the campaign lock."""

from django.http import Http404

from n26.core.campaign_permissions import (
    may_change_battle_scenario,
    may_record_campaign,
    may_record_outcome,
)
from n26.core.forms import BattleOutcomeForm
from n26.core.models import TableCommandReceipt
from n26.core.operations import Refusal
from n26.core.views.campaign_commands import fingerprint
from n26.core.views.campaign_table_pages import form_errors, posted_key
from n26.core.views.scenarios import connection_form


def _changed(message):
    return {"errors": {"__all__": [message]}, "status": 409}


def _apply(request, op, battle, action):
    if request.POST.get("revision") != str(battle.revision):
        return _changed("This battle changed. Check the latest details before saving.")
    if action == "outcome":
        if not may_record_outcome(battle, op.actor):
            return _changed("You can no longer record this outcome.")
        form = BattleOutcomeForm(request.POST, battle=battle)
        if not form.is_valid():
            return {"errors": form_errors(form), "status": 422}
        saved = op.record_outcome(battle, **form.cleaned_data)
        notice = "Outcome recorded."
    elif action == "scenario":
        if not may_change_battle_scenario(battle, op.actor):
            return _changed("You can no longer change this scenario.")
        form, errors = connection_form(request, battle=battle)
        if errors:
            return {"errors": errors, "status": 422}
        if not form.is_valid():
            return {"errors": form_errors(form), "status": 422}
        saved = op.connect_scenario(
            battle, form.cleaned_data["scenario_rolls"], revision=battle.revision
        )
        notice = "Scenario saved."
    elif action == "archive":
        saved = op.remove_battle(battle, revision=battle.revision)
        notice = "Battle archived."
    elif action == "restore":
        saved = op.restore_battle(battle, revision=battle.revision)
        notice = "Battle restored."
    else:
        raise Http404
    return {"status": 200, "notice": notice, "version": saved.revision}


def battle_command(request, op, battle, action):
    """Resolve a retry before checking a permission the first save may have removed."""
    campaign, actor = op.campaign, op.actor
    if campaign.archived or actor is None:
        raise Http404
    key = posted_key(request)
    if not key:
        return _changed("Reload this battle before saving.")
    command = f"battle-{action}"
    payload = {
        "digest": fingerprint(
            battle.pk,
            [
                (field, request.POST.getlist(field))
                for field in sorted(request.POST)
                if field not in {"request_key", "csrfmiddlewaretoken"}
            ],
        )
    }
    receipt = TableCommandReceipt.objects.filter(
        campaign=campaign, request_key=key
    ).first()
    if receipt:
        if (
            receipt.actor_id != actor.pk
            or receipt.command != command
            or receipt.payload != payload
        ):
            return _changed(
                "This save key was used for a different change. Check the battle before trying again."
            )
        return {**receipt.result, "recorded": True, "replayed": True}

    if actor.pk != campaign.owner_id and (
        action in ("archive", "restore")
        or not may_record_campaign(campaign, actor)
        or not any(gang.owner_id == actor.pk for gang in battle.gangs.all())
    ):
        raise Http404
    try:
        result = _apply(request, op, battle, action)
    except Refusal as error:
        result = _changed(error.public_message)
    TableCommandReceipt.objects.create(
        campaign=campaign,
        actor=actor,
        request_key=key,
        command=command,
        payload=payload,
        result=result,
    )
    return {**result, "recorded": True, "replayed": False}
