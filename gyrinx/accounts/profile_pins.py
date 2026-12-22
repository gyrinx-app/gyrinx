"""Owner-only pin commands for the shared account page."""

from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponseForbidden
from django.shortcuts import redirect
from django.views.decorators.http import require_POST

from gyrinx.accounts.models import ProfilePin, UserProfile
from gyrinx.accounts.public_profiles import _sources, profile_href, profile_person


class ProfilePinForm(forms.Form):
    edition = forms.ChoiceField(choices=[("n23", "N23"), ("n26", "N26")])
    record_key = forms.CharField(max_length=64)
    pinned = forms.ChoiceField(choices=[("true", "Pin"), ("false", "Unpin")])


@require_POST
def profile_pin(request, username):
    person = profile_person(username)
    if not request.user.is_authenticated or request.user.pk != person.pk:
        return HttpResponseForbidden(
            "You cannot change these pins. Only the account owner can."
        )
    form = ProfilePinForm(request.POST)
    if not form.is_valid():
        messages.error(
            request, "That pin could not be saved. Reload your profile and try again."
        )
        return redirect(profile_href(person))
    edition = form.cleaned_data["edition"]
    key = form.cleaned_data["record_key"]
    desired = form.cleaned_data["pinned"] == "true"
    with transaction.atomic():
        UserProfile.objects.get_or_create(user=person)
        profile = UserProfile.objects.select_for_update().get(user=person)
        kind, _, pk = key.partition(":")
        try:
            section = next(
                (
                    s
                    for s in _sources[edition].sections(person, request)
                    if kind
                    and s.kind == kind
                    and str(
                        s.records.filter(pk=pk).values_list("pk", flat=True).first()
                    )
                    == pk
                ),
                None,
            )
        except ValidationError, ValueError, OverflowError:
            section = None
        if section is None:
            raise Http404("That gang or campaign is not available on your profile.")
        if desired:
            ProfilePin.objects.get_or_create(
                profile=profile, edition=edition, record_key=key
            )
        else:
            ProfilePin.objects.filter(
                profile=profile, edition=edition, record_key=key
            ).delete()
    messages.success(
        request, "Pinned to your profile." if desired else "Unpinned from your profile."
    )

    query = {"tab": edition, "category": section.key}
    if request.GET.get("sort") in ("name", "modified", "wealth"):
        query["sort"] = request.GET["sort"]
    if request.GET.get("q"):
        query["q"] = request.GET["q"][:200]
    return redirect(profile_href(person) + "?" + urlencode(query))
