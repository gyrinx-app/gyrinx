"""Save a generated scenario to a campaign log."""

from functools import wraps
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.urls import reverse

from n26.core.forms import SaveScenarioForm, ScenarioGeneratorForm
from n26.core.save_scenario_page import post_save_scenario, save_scenario_props
from n26.core.scenarios import parse, rolls_of
from n26.core.views.permissions import _recording_campaign_or_404
from n26.library.scenario_tables import request_catalogue


def _json_command(request):
    return (
        request.method == "POST"
        and request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def _save_login(view):
    html_login = login_required(view)

    @wraps(view)
    def authenticated(request, *args, **kwargs):
        if not request.user.is_authenticated and _json_command(request):
            return JsonResponse(
                {"error": "Sign in again to save this change."}, status=401
            )
        return html_login(request, *args, **kwargs)

    return authenticated


@_save_login
def save_scenario(request, pk):
    """Save a named scenario to the log for an arbitrator or accepted player.

    Carry scenario components in hidden fields and preserve them on errors.
    A JSON post returns the generator address; a form post redirects there.
    """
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
    json_command = _json_command(request)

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
            "save_scenario": save_scenario_props(
                request,
                found,
                form,
                scenario,
                wrong=bool(wrong),
                action_url=action_url,
                cancel_url=cancel_url,
            ),
        },
    )
