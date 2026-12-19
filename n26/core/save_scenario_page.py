import hashlib
import json
from dataclasses import dataclass
from uuid import UUID, uuid4

from django.contrib import messages
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignEvent
from n26.core.operations import Refusal
from n26.core.scenarios import read_history_note

WRONG = (
    "This link names a scenario component that is not on its table. "
    "Generate the scenario again."
)
MISSING = "No scenario is attached. Generate one first."
SAVED = "Scenario saved to the campaign log."
ALREADY_SAVED = "This change was already saved."
KEY_INVALID = "The save key is invalid. Reopen the form to try again."
KEY_MISMATCH = (
    "These fields could not be matched to the earlier save. Review the current form."
)


def save_scenario_props(
    request, campaign, form, scenario, *, wrong, action_url, cancel_url
):
    name = form["name"]
    if scenario:
        shown = {
            "tone": "ready",
            "message": "",
            "rows": [
                {"heading": result.heading, "label": result.entry.label}
                for result in scenario
            ],
        }
    elif wrong:
        shown = {"tone": "wrong", "message": WRONG, "rows": []}
    else:
        shown = {"tone": "missing", "message": MISSING, "rows": []}
    return {
        "action": action_url,
        "cancelUrl": cancel_url,
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": _recovery_key(request, campaign, form),
        "reviewUrl": _review_url(campaign, form, action_url),
        "title": "Save scenario",
        "lead": (
            f"Give this scenario a name and save it to the {campaign.name} "
            "campaign log."
        ),
        "submitLabel": "Save scenario",
        "errors": [str(error) for error in form.non_field_errors()],
        "name": {
            "label": "Scenario name *",
            "help": str(name.help_text),
            "value": _text(name.value()),
            "errors": [str(error) for error in name.errors],
            "maxLength": name.field.max_length,
        },
        "components": [
            {"name": key, "value": _text(form[key].value())}
            for key in form.scenario_keys
        ],
        "scenario": shown,
        "breadcrumbs": [
            {"label": "Campaigns", "href": reverse("n26-campaigns")},
            {
                "label": campaign.name,
                "href": reverse("n26-campaign", args=[campaign.pk]),
            },
            {"label": "Save scenario"},
        ],
    }


def post_save_scenario(request, campaign, form, *, picks, generator, json_command):
    valid = form.is_valid()
    command = _command_identity(request, form, required=json_command)
    if not command.readable:
        valid = False
    key = command.key
    digest = command.digest
    saved = False
    replayed = False
    conflict = False
    rolls = {}
    if valid or key:
        try:
            with campaign_operation(campaign, actor=request.user) as act:
                replay = _earlier_save(campaign, request.user, key)
                if replay:
                    if replay.command_digest != digest:
                        form.add_error(None, KEY_MISMATCH)
                        conflict = True
                    else:
                        saved = True
                        replayed = True
                        rolls, _name = read_history_note(replay.note)
                elif valid:
                    if key:
                        act.batch = key
                    act.save_scenario(
                        form.cleaned_data["scenario_rolls"],
                        name=form.cleaned_data["name"],
                        command_digest=digest,
                    )
                    saved = True
                    rolls = form.cleaned_data["scenario_rolls"]
        except Refusal as refused:
            form.add_error(None, refused.public_message)
    if not saved:
        if not json_command:
            return None
        return _json_errors(form, status=409 if conflict else 422)
    notice = ALREADY_SAVED if replayed else SAVED
    if json_command and request.GET.get("dialog") == "1":
        return JsonResponse({"message": notice, "requestKey": str(key)})
    messages.success(request, notice)
    next_url = _destination(generator, picks, rolls)
    if json_command:
        return JsonResponse({"nextUrl": next_url})
    return redirect(next_url)


def _text(value):
    return "" if value in (None, "") else str(value)


@dataclass(frozen=True)
class PostedCommand:
    key: UUID | None
    digest: str | None
    readable: bool


def _review_url(campaign, form, action_url):
    from urllib.parse import parse_qsl, urlencode, urlsplit

    rolls = {
        key: _text(form[key].value())
        for key in form.scenario_keys
        if _text(form[key].value())
    }
    picks = dict(parse_qsl(urlsplit(action_url).query))
    base = reverse("n26-save-scenario", args=[campaign.pk])
    query = urlencode({**picks, **rolls})
    return f"{base}?{query}" if query else base


def _recovery_key(request, campaign, form):
    components = [(key, _text(form[key].value())) for key in form.scenario_keys]
    digest = hashlib.sha256(json.dumps(components).encode()).hexdigest()
    return f"save-scenario:{request.user.pk}:{campaign.pk}:{digest}"


def _command_identity(request, form, *, required) -> PostedCommand:
    raw = request.POST.get("request_key", "")
    if not required and not raw:
        return PostedCommand(None, None, True)
    try:
        key = UUID(raw)
    except ValueError:
        form.add_error(None, KEY_INVALID)
        return PostedCommand(None, None, False)
    fields = {name: request.POST.get(name, "") for name in form.fields}
    digest = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
    return PostedCommand(key, digest, True)


def _earlier_save(campaign, actor, key):
    if not key:
        return None
    return campaign.events.filter(
        batch=key, kind=CampaignEvent.Kind.SCENARIO_SAVED, actor=actor
    ).first()


def _destination(generator, picks, rolls):
    from urllib.parse import urlencode

    return f"{generator}?{urlencode({**picks, **rolls})}#scenario"


def _json_errors(form, *, status):
    errors = {
        name: [str(error) for error in messages_]
        for name, messages_ in form.errors.items()
    }
    return JsonResponse({"errors": errors}, status=status)
