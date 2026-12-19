"""Scenario generation, sharing and printing inside and outside campaigns."""

from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers

from n26.core.views.permissions import _campaign_form_json, _campaign_form_login
from n26.library.scenario_tables import request_catalogue

SAVE = "save"
RECORD = "record"
DIALOGS = (SAVE, RECORD)


def _generator_url(campaign):
    return (
        reverse("n26-scenario-generator", args=[campaign.pk])
        if campaign
        else reverse("n26-generate-scenario")
    )


def _url(here, query):
    return f"{here}?{urlencode(query)}#scenario" if query else here


def side_job_changes(request, form, here, extra=None, campaign=None):
    """Handle side-job additions, removals and rerolls without regenerating the scenario."""
    from n26.core.scenarios import parse, rolls_of

    if "generate" in request.GET:
        return None
    form.is_valid()
    if any(key != "__all__" for key in form.errors):
        if "reroll_set" in request.GET and _wants_json(request):
            return JsonResponse({"errors": {"__all__": [REROLL_REFUSED]}}, status=422)
        return None
    if "add_side_job" in request.GET:
        picks = form.with_side_job_added()
    elif "remove_side_job" in request.GET:
        try:
            place = int(request.GET["remove_side_job"])
        except ValueError:
            place = 0
        picks = form.with_side_job_removed(place)
    elif "reroll_set" in request.GET:
        return _rerolled(request, form, here, extra, campaign)
    else:
        return None
    found, wrong = parse(request.GET, request_catalogue(request))
    rolls = {} if wrong else rolls_of(found)
    query = urlencode({**picks, **rolls, **(extra or {})})
    return redirect(f"{here}?{query}#scenario-components")


REROLL_REFUSED = (
    "That side job could not be rolled again. Reload the page and try again."
)


def rerolled_rolls(data, catalogue=None):
    """Reroll the named side job on the selected set, or return None for invalid input."""
    from n26.core.scenarios import parse, reroll_side_job

    found, wrong = parse(data, catalogue)
    if wrong:
        return None
    return reroll_side_job(
        found, data.get("reroll", ""), data.get("reroll_set", ""), catalogue=catalogue
    )


def _rerolled(request, form, here, extra, campaign):
    """Redirect with one side job rerolled and the remaining picks and rolls preserved."""
    from n26.core.scenarios import parse, rolls_of
    from n26.library.scenario_tables import SIDE_JOB_KEYS

    found, wrong = parse(request.GET, request_catalogue(request))
    key = request.GET.get("reroll", "")
    set_key = request.GET["reroll_set"]
    rolls = rerolled_rolls(request.GET, request_catalogue(request))
    if rolls is None:
        if _wants_json(request):
            return JsonResponse(
                {"errors": {"reroll_set": [REROLL_REFUSED]}}, status=422
            )
        picks, rolls = form.chosen_picks(), ({} if wrong else rolls_of(found))
    else:
        side_jobs = sum(1 for result in found if result.table.side_job_set)
        picks = form.with_side_job_set(SIDE_JOB_KEYS.index(key) + 1, set_key, side_jobs)
    state = {**picks, **rolls, **(extra or {})}
    if _wants_json(request):
        return _render_generator(request, campaign=campaign, data=state)
    return redirect(_url(here, state))


def reroll_dialog(request, form, here, rolls, extra=None):
    """Build reroll links and dialog props for a valid selected side job.

    Carry current picks and rolls into the request handled by side_job_changes.
    """
    from n26.core.scenarios import parse
    from n26.library.scenario_tables import SIDE_JOB_KEYS

    if not form.catalogue.side_job_sets:
        return None, {}
    state = {
        **(form.chosen_picks() if form.is_valid() else {}),
        **rolls,
        **(extra or {}),
    }
    links = {
        key: f"{here}?{urlencode({**state, 'reroll': key})}#scenario"
        for key in rolls
        if key in SIDE_JOB_KEYS
    }
    key = form.data.get("reroll", "")
    if key not in links:
        return None, links
    found, _ = parse(rolls, request_catalogue(request))
    (result,) = [r for r in found if r.table.key == key]
    return {
        "title": f"Reroll {result.table.name.lower()}",
        "action": here,
        "cancelUrl": f"{here}?{urlencode(state)}#scenario",
        "fields": [
            [name, str(value)] for name, value in {**state, "reroll": key}.items()
        ],
        "sets": [
            {"value": s.key, "label": s.label} for s in form.catalogue.side_job_sets
        ],
        "set": result.table.side_job_set.key,
    }, links


def _picks(request):
    """Return valid non-default scenario picks from the query string."""
    from n26.core.forms import ScenarioGeneratorForm

    form = ScenarioGeneratorForm(request.GET, catalogue=request_catalogue(request))
    return form.chosen_picks() if form.is_valid() else {}


def _dialog_props(request, *, campaigns, battles, campaign, mode, state, form, here):
    """Look up the selected campaign only within the reader's available choices."""
    from uuid import uuid4

    from django.middleware.csrf import get_token

    from n26.core.forms import ConnectScenarioToBattleForm, ScenarioCampaignForm
    from n26.core.scenarios import results
    from n26.core.views.campaign_commands import fingerprint
    from n26.core.views.campaign_table_pages import form_errors

    picks, rolls = state
    if not form:
        form_class = (
            ConnectScenarioToBattleForm if mode == SAVE else ScenarioCampaignForm
        )
        form = form_class(
            catalogue=request_catalogue(request),
            campaigns=campaigns,
            initial={
                **rolls,
                "campaign": str(campaign.pk)
                if campaign
                else request.GET.get("campaign", ""),
                "battle": request.GET.get("battle", ""),
            },
        )
    offered = list(campaigns)
    chosen = next(
        (c for c in offered if str(c.pk) == str(form["campaign"].value())), None
    )
    choices = []
    selected = ""
    revision = None
    if mode == SAVE and chosen:
        catalogue = request_catalogue(request)
        for each in battles.filter(campaign=chosen).order_by("-date", "scenario", "pk"):
            choices.append(
                {
                    "value": str(each.pk),
                    "label": f"{each.title} — {each.date.isoformat()}",
                    "revision": each.revision,
                    "hasScenario": bool(each.scenario_rolls),
                    "components": [
                        component.entry.label
                        for component in results(each.scenario_rolls, catalogue)
                    ],
                }
            )
            if str(each.pk) == str(form["battle"].value()):
                selected = str(each.pk)
                revision = form["revision"].value() if form.is_bound else each.revision
    recovery = fingerprint(here, chosen.pk if chosen else None, rolls)
    base = _url(here, {**picks, **rolls})
    action = reverse(
        "n26-generate-scenario-save" if mode == SAVE else "n26-generate-scenario-record"
    )
    return form, {
        "mode": mode,
        "action": action + (f"?{urlencode(picks)}" if picks else ""),
        "cancelUrl": base,
        "selectionUrl": _url(here, {**picks, **rolls, "dialog": mode}),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"scenario:{request.user.pk}:{mode}:{recovery}",
        "rolls": rolls,
        "campaigns": [{"value": str(c.pk), "label": c.name} for c in offered],
        "campaign": str(chosen.pk) if chosen else "",
        "fixedCampaign": bool(campaign),
        "battles": choices,
        "battle": selected,
        "revision": revision,
        "errors": form_errors(form),
    }


def _render_generator(
    request, *, campaign=None, dialog=None, dialog_form=None, data=None
):
    from django.db.models import Q

    from n26.core.campaign_permissions import recording_campaigns, scenario_battles
    from n26.core.forms import ScenarioGeneratorForm
    from n26.core.scenarios import SCENARIO_PICK_KEYS, parse, rolls_of
    from n26.core.views.scenario_props import scenario_entry, scenario_picks_props

    data = request.GET if data is None else data
    here = _generator_url(campaign)
    catalogue = request_catalogue(request)
    form = ScenarioGeneratorForm(
        data if request.method == "GET" else request.GET, catalogue=catalogue
    )
    valid = form.is_valid()
    scenario, wrong = parse(data, catalogue)
    if wrong:
        scenario = []
    rolls = rolls_of(scenario)
    picks = form.chosen_picks() if valid else {}
    state = {**picks, **rolls}
    connection = _connection(request, campaign)
    campaigns = recording_campaigns(request.user)
    if campaign:
        campaigns = campaigns.filter(pk=campaign.pk)
    may_record = bool(scenario) and campaigns.exists()
    battles = scenario_battles(request.user, campaigns)
    connecting = campaigns.filter(Q(owner=request.user) | Q(battles__in=battles))
    may_connect = may_record and connecting.exists()

    if dialog_form is None and (
        dialog not in DIALOGS or not (may_connect if dialog == SAVE else may_record)
    ):
        dialog = None
    dialog_props = None
    if dialog:
        dialog_form, dialog_props = _dialog_props(
            request,
            campaigns=connecting if dialog == SAVE else campaigns,
            battles=battles,
            campaign=campaign,
            mode=dialog,
            state=(picks, rolls),
            form=dialog_form,
            here=here,
        )
    reroll, links = reroll_dialog(request, form, here, rolls, connection)
    if dialog:
        reroll = None
    record_href = save_href = ""
    if campaign:
        print_page = reverse("n26-campaign-scenario-print", args=[campaign.pk])
        if may_record:
            record_href = f"{reverse('n26-campaign-add-battle', args=[campaign.pk])}?{urlencode(rolls)}"
            save_href = (
                f"{reverse('n26-save-scenario', args=[campaign.pk])}?{urlencode(state)}"
            )
    else:
        print_page = reverse("n26-scenario-print")
        if may_record:
            record_href = _url(here, {**state, "dialog": RECORD})
    page = {
        "href": _url(here, {**state, **connection}),
        "generatorUrl": here,
        "campaign": {
            "name": campaign.name,
            "href": reverse("n26-campaign", args=[campaign.pk]),
            "listHref": reverse("n26-campaigns"),
        }
        if campaign
        else None,
        "connection": connection,
        "picks": scenario_picks_props(form),
        "queryKeys": list(SCENARIO_PICK_KEYS),
        "results": [
            {
                "key": result.table.key,
                "heading": result.heading,
                "entry": scenario_entry(result.entry),
                "set": side.key if (side := result.table.side_job_set) else "",
                "rerollUrl": links.get(result.table.key, ""),
            }
            for result in scenario
        ],
        "wrong": bool(wrong),
        "shareUrl": _url(here, state).removesuffix("#scenario"),
        "printUrl": f"{print_page}?{urlencode(state)}" if scenario else "",
        "connectUrl": _url(here, {**state, **connection, "dialog": SAVE})
        if may_connect
        else "",
        "recordUrl": record_href,
        "saveUrl": save_href,
        "dialog": dialog_props,
        "reroll": reroll,
    }
    if request.method == "GET" and _wants_json(request):
        return JsonResponse(page)
    return render(
        request,
        "n26/scenario_generator.html" if campaign else "n26/generate_scenario.html",
        {
            "campaign": campaign,
            "page": page,
            "form": form,
            "scenario": scenario,
            "wrong": wrong,
            "rolls": rolls,
            "dialog_form": dialog_form,
        },
    )


def _wants_json(request):
    return (
        request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _connection(request, campaign):
    keys = ("battle",) if campaign else ("campaign", "battle")
    return {key: request.GET[key] for key in keys if request.GET.get(key)}


@login_required
@never_cache
@vary_on_headers("Accept")
def scenario_generator(request, pk):
    from n26.core.views.permissions import _any_campaign_or_404

    campaign = _any_campaign_or_404(
        request, pk, with_owner_badge=not _wants_json(request)
    )
    return _generate(request, campaign)


@login_required
@never_cache
@vary_on_headers("Accept")
def generate_scenario(request):
    return _generate(request)


def _generate(request, campaign=None):
    """Generate only on an explicit command. Fixed URLs never roll dice."""
    from n26.core.forms import ScenarioGeneratorForm

    catalogue = request_catalogue(request)
    form = ScenarioGeneratorForm(request.GET, catalogue=catalogue)
    connection = _connection(request, campaign)
    legacy = request.GET.get("format") == "json"
    if "reroll_set" in request.GET and legacy:
        rolls = rerolled_rolls(request.GET, catalogue)
        if rolls is None:
            return JsonResponse({"errors": [REROLL_REFUSED]}, status=400)
        return JsonResponse({"rolls": rolls})
    here = _generator_url(campaign)
    changed = side_job_changes(request, form, here, connection, campaign)
    if changed:
        return changed
    if "generate" in request.GET:
        if form.is_valid():
            rolls = form.generate()
            if legacy:
                return JsonResponse({"rolls": rolls})
            if _wants_json(request):
                return _render_generator(
                    request, campaign=campaign, data={**form.chosen_picks(), **rolls}
                )
            return redirect(_url(here, {**form.chosen_picks(), **rolls, **connection}))
        if legacy:
            return JsonResponse(
                {
                    "errors": [
                        str(error)
                        for errors in form.errors.values()
                        for error in errors
                    ]
                },
                status=400,
            )
        if _wants_json(request):
            from n26.core.views.campaign_table_pages import form_errors

            return JsonResponse({"errors": form_errors(form)}, status=422)
    return _render_generator(
        request, campaign=campaign, dialog=request.GET.get("dialog")
    )


def connection_form(request, *, battle=None):
    """Validate choices before attaching them. A battle page fixes both destination IDs."""
    from n26.core.campaign_permissions import recording_campaigns
    from n26.core.forms import ConnectScenarioToBattleForm, ScenarioGeneratorForm
    from n26.core.views.campaign_table_pages import form_errors
    from n26.library.scenario_tables import PRIMARY_KEYS, SIDE_JOB_KEYS

    data = request.POST.copy()
    catalogue = request_catalogue(request)
    if battle is not None:
        data["campaign"] = str(battle.campaign_id)
        data["battle"] = str(battle.pk)
    if data.get("generate") == "1":
        generator = ScenarioGeneratorForm(data, catalogue=catalogue)
        if not generator.is_valid():
            return None, form_errors(generator)
        rolls = generator.generate()
    elif data.get("reroll_set"):
        rolls = rerolled_rolls(data, catalogue)
        if rolls is None:
            return None, {"__all__": [REROLL_REFUSED]}
    else:
        rolls = None
    if rolls is not None:
        for key in (*PRIMARY_KEYS, *SIDE_JOB_KEYS):
            data.pop(key, None)
        data.update(rolls)
    return ConnectScenarioToBattleForm(
        data,
        catalogue=catalogue,
        campaigns=recording_campaigns(request.user),
    ), {}


def _connect_command(request):
    """Share the battle page's transaction, revision guard and retry receipt."""
    from n26.core.campaigns import campaign_operation
    from n26.core.views.battle_commands import battle_command
    from n26.core.views.battles import battle_or_404
    from n26.core.views.permissions import _recording_campaign_or_404

    key = request.POST.get("request_key", "")

    def refused(field, message, status=422):
        return JsonResponse(
            {"errors": {field: [message]}, "requestKey": key}, status=status
        )

    if not request.POST.get("campaign"):
        return refused("campaign", "Select a campaign.")
    if not request.POST.get("battle"):
        return refused("battle", "Select a battle.")
    try:
        campaign = _recording_campaign_or_404(
            request, request.POST["campaign"], with_owner_badge=False
        )
    except Http404:
        return refused(
            "campaign",
            "This campaign is no longer available. Review the available campaigns.",
            409,
        )
    try:
        with campaign_operation(campaign, actor=request.user) as op:
            battle = battle_or_404(campaign, request.POST["battle"])
            outcome = battle_command(request, op, battle, "scenario")
    except Http404:
        return refused(
            "battle",
            "This battle is no longer available. Review the available battles.",
            409,
        )
    if outcome["status"] != 200:
        return JsonResponse({**outcome, "requestKey": key}, status=outcome["status"])
    replayed = outcome["replayed"]
    return JsonResponse(
        {
            "requestKey": key,
            "message": "This scenario was already connected."
            if replayed
            else "Scenario connected to the battle.",
            "battleUrl": reverse("n26-battle", args=[campaign.pk, battle.pk]),
            "battleTitle": battle.title,
        }
    )


@_campaign_form_login
@never_cache
@vary_on_headers("Accept")
def save_scenario_to_campaign(request):
    """Attach generated components to an existing battle or redisplay the dialog."""
    from n26.core.campaigns import campaign_operation
    from n26.core.operations import Refusal

    if request.method != "POST":
        raise Http404("Nothing to save")
    if _campaign_form_json(request) and request.POST.get("format") != "json":
        return _connect_command(request)
    form, errors = connection_form(request)
    if errors:
        return JsonResponse(
            {"errors": [error for group in errors.values() for error in group]},
            status=400,
        )
    if form.is_valid():
        campaign = form.cleaned_data["campaign"]
        rolls = form.cleaned_data["scenario_rolls"]
        try:
            with campaign_operation(campaign, actor=request.user) as act:
                attached = act.connect_scenario(
                    form.cleaned_data["battle"],
                    rolls,
                    revision=form.cleaned_data["revision"],
                )
        except Refusal as refused:
            form.add_error(None, refused.public_message)
        else:
            battle_url = reverse(
                "n26-battle", args=[campaign.pk, form.cleaned_data["battle"].pk]
            )
            if request.POST.get("format") == "json":
                return JsonResponse(
                    {
                        "url": battle_url,
                        "revision": attached.revision,
                        "rolls": attached.scenario_rolls,
                    }
                )
            messages.success(request, "Scenario connected to the battle.")
            return redirect(battle_url)
    if request.POST.get("format") == "json":
        return JsonResponse(
            {
                "errors": [
                    str(error) for errors in form.errors.values() for error in errors
                ]
            },
            status=400,
        )
    return _render_generator(request, dialog=SAVE, dialog_form=form, data=request.POST)


@_campaign_form_login
@never_cache
@vary_on_headers("Accept")
def record_scenario_battle(request):
    """Redirect a valid scenario to the selected campaign's battle creation form."""
    from n26.core.campaign_permissions import recording_campaigns
    from n26.core.forms import ScenarioCampaignForm

    if request.method != "POST":
        raise Http404("Nothing to record")
    form = ScenarioCampaignForm(
        request.POST,
        catalogue=request_catalogue(request),
        campaigns=recording_campaigns(request.user),
    )
    if form.is_valid():
        campaign = form.cleaned_data["campaign"]
        add_battle = reverse("n26-campaign-add-battle", args=[campaign.pk])
        target = f"{add_battle}?{urlencode(form.cleaned_data['scenario_rolls'])}"
        if _campaign_form_json(request):
            return JsonResponse({"nextUrl": target})
        return redirect(target)
    if _campaign_form_json(request):
        from n26.core.views.campaign_table_pages import form_errors

        return JsonResponse({"errors": form_errors(form)}, status=422)
    return _render_generator(
        request, dialog=RECORD, dialog_form=form, data=request.POST
    )


def _print(request, back_url):
    """Render a valid scenario with a return URL from the back_url(scenario) callback.

    Reject missing results.
    """
    from n26.core.scenarios import parse

    scenario, wrong = parse(request.GET, request_catalogue(request))
    if wrong or not scenario:
        raise Http404("No scenario to print")
    return render(
        request,
        "n26/print_scenario.html",
        {"scenario": scenario, "back_url": back_url(scenario)},
    )


@login_required
def print_scenario(request):
    """Print scenario components and deployment map with a return link to the generator."""
    from n26.core.scenarios import rolls_of

    return _print(
        request,
        lambda scenario: _url(
            reverse("n26-generate-scenario"), {**_picks(request), **rolls_of(scenario)}
        ),
    )


@login_required
def campaign_print_scenario(request, pk):
    """Print a campaign scenario for any reader allowed to view the campaign."""
    from n26.core.scenarios import rolls_of
    from n26.core.views.permissions import _any_campaign_or_404

    found = _any_campaign_or_404(request, pk, with_owner_badge=False)
    generator = reverse("n26-scenario-generator", args=[found.pk])

    def back_url(scenario):
        query = {**_picks(request), **rolls_of(scenario)}
        return f"{generator}?{urlencode(query)}#scenario"

    return _print(request, back_url)
