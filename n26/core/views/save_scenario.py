from urllib.parse import urlencode

from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_headers

from n26.core.forms import SaveScenarioForm, ScenarioGeneratorForm
from n26.core.save_scenario_page import post_save_scenario, save_scenario_props
from n26.core.scenarios import parse, rolls_of
from n26.core.views.permissions import (
    _campaign_form_json,
    _campaign_form_login,
    _recording_campaign_or_404,
)
from n26.library.scenario_tables import request_catalogue


@_campaign_form_login
@never_cache
@vary_on_headers("Accept")
def save_scenario(request, pk):
    found = _recording_campaign_or_404(
        request, pk, with_owner_badge=request.method == "GET"
    )
    data = request.POST if request.method == "POST" else request.GET
    scenario, wrong = parse(data, request_catalogue(request))
    if wrong:
        scenario = []
    generator = reverse("n26-scenario-generator", args=[found.pk])
    picks_form = ScenarioGeneratorForm(
        request.GET, catalogue=request_catalogue(request)
    )
    picks = picks_form.chosen_picks() if picks_form.is_valid() else {}
    action_url = reverse("n26-save-scenario", args=[found.pk])
    if picks:
        action_url += f"?{urlencode(picks)}"
    json_command = _campaign_form_json(request)

    if request.method == "POST":
        form = SaveScenarioForm(request.POST, catalogue=request_catalogue(request))
        outcome = post_save_scenario(
            request,
            found,
            form,
            picks=picks,
            generator=generator,
            json_command=json_command,
        )
        if outcome is not None:
            return outcome
    else:
        form = SaveScenarioForm(
            initial=rolls_of(scenario), catalogue=request_catalogue(request)
        )

    if request.method == "POST":
        from n26.core.render import load_owner_badges

        load_owner_badges(found.owner)
    cancel_url = f"{generator}?{urlencode({**picks, **rolls_of(scenario)})}#scenario"
    props = save_scenario_props(
        request,
        found,
        form,
        scenario,
        wrong=bool(wrong),
        action_url=action_url,
        cancel_url=cancel_url,
    )
    if (
        request.method == "GET"
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    ):
        return JsonResponse(props)
    return render(
        request,
        "n26/save_scenario.html",
        {
            "campaign": found,
            "form": form,
            "scenario": scenario,
            "scenario_wrong": bool(wrong),
            "action_url": action_url,
            "cancel_url": cancel_url,
            "save_scenario": props,
        },
    )
