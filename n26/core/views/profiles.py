"""Public account destinations and a route into the existing invitation flow."""

from django import forms
from django.contrib import messages
from django.contrib.auth.models import User
from django.db.models import OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.models import Campaign, CampaignParticipant
from n26.core.operations import Refusal
from n26.core.views.campaign_commands import problem
from n26.core.views.permissions import _campaign_form_json, _campaign_form_login
from n26.core.views.player_commands import InvitationMessageForm, send_invitation
from n26.profiles import profile_person, profile_redirect


def user_profile_by_id(request, pk):
    person = get_object_or_404(User, pk=pk, is_active=True)
    return profile_redirect(request, person, "n26")


@_campaign_form_login
def invite_user_by_id(request, pk):
    person = get_object_or_404(User, pk=pk, is_active=True)
    return invite_user(request, person.username)


def _owned_campaigns(user, person):
    state = CampaignParticipant.objects.filter(
        campaign=OuterRef("pk"), user=person
    ).values("state")[:1]
    return (
        Campaign.objects.filter(owner=user, archived=False)
        .annotate(invitation_state=Subquery(state))
        .order_by("name", "pk")
    )


def user_profile(request, username):
    """Old N26 public account addresses open the shared profile."""
    return profile_redirect(request, profile_person(username), "n26")


class InviteCampaignForm(InvitationMessageForm):
    campaign = forms.ModelChoiceField(
        queryset=Campaign.objects.none(),
        label="Campaign",
        error_messages={
            "required": "Choose a campaign.",
            "invalid_choice": "Select one of your available campaigns.",
        },
    )

    def __init__(self, campaigns, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campaign = self.fields["campaign"]
        assert isinstance(campaign, forms.ModelChoiceField)
        campaign.queryset = campaigns


@never_cache
@vary_on_headers("Accept")
@require_http_methods(["GET", "POST"])
@_campaign_form_login
def invite_user(request, username):
    """Send a campaign invitation and its optional message from one form."""
    from n26.core.views.campaigns import _campaign_form_errors

    json = _campaign_form_json(request)
    person = profile_person(username)
    if json and (
        request.POST.get("user") != str(person.pk) or person.pk == request.user.pk
    ):
        return problem(Refusal("Check the account before sending an invitation."))
    if person.pk == request.user.pk:
        return profile_redirect(request, person, "n26")
    campaigns = _owned_campaigns(request.user, person)
    eligible = campaigns.filter(
        Q(invitation_state__isnull=True)
        | Q(invitation_state=CampaignParticipant.State.DECLINED)
    )
    # A confirmed invitation is no longer an eligible choice on retry.
    # The locked command checks availability after recognising a replay.
    form = InviteCampaignForm(
        campaigns if json else eligible,
        request.POST if request.method == "POST" else None,
    )
    if request.method == "POST" and form.is_valid():
        campaign = form.cleaned_data["campaign"]
        try:
            send_invitation(request, campaign, person, form.cleaned_data["message"])
        except Refusal as refused:
            if json:
                return problem(refused, field="campaign")
            form.add_error(None, refused.public_message)
        else:
            messages.success(request, f"Invited {person.username}.")
            if json:
                return JsonResponse(
                    {
                        "nextUrl": reverse("n26-campaign", args=[campaign.pk]),
                        "requestKey": request.POST["request_key"],
                    }
                )
            return redirect("n26-campaign", pk=campaign.pk)
    if json:
        return _campaign_form_errors(form, inline=True)
    options = [
        {
            "value": str(campaign.pk),
            "label": campaign.name,
            "selected": str(campaign.pk) == str(form["campaign"].value() or ""),
        }
        for campaign in eligible
    ]
    existing = [
        {
            "value": str(campaign.pk),
            "name": campaign.name,
            "href": reverse("n26-campaign", args=[campaign.pk]),
            "status": "Invitation pending"
            if campaign.invitation_state == CampaignParticipant.State.INVITED
            else "Already playing",
        }
        for campaign in campaigns
        if campaign.invitation_state
        in {CampaignParticipant.State.INVITED, CampaignParticipant.State.ACCEPTED}
    ]
    from n26.core.invite_pages import invite_page

    return render(
        request,
        "n26/invite_user.html",
        {
            "person": person,
            "form": form,
            "options": options,
            "existing": existing,
            "invite_user": invite_page(request, person, form, options, existing),
        },
    )
