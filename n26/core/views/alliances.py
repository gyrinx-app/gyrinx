"""Alliance terms, delegation previews and the gang owner's decisions."""

from urllib.parse import urlencode
from uuid import uuid4

from django import forms
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.contrib.messages.storage.base import BaseStorage
from django.http import Http404, JsonResponse, QueryDict
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from n26 import flags
from n26.core import (
    alliance_injury,
    alliance_permission,
    alliance_settlement,
    alliances,
)
from n26.core.alliance_display import injury_name
from n26.core.fields import to_ulid
from n26.core.operations import FieldRefusal, Refusal
from n26.core.views.permissions import _any_gang_or_404, _own_gang_or_404
from n26.library.models import Dice

_SAVED = {
    "form": "Alliance formed.",
    "form_and_hire": "Alliance formed and delegation added.",
    "hire": "Delegation added.",
    "break": "Alliance ended.",
}


class _Permission(forms.Form):
    request_key = forms.UUIDField()
    revision = forms.CharField()


class _Settlement(_Permission):
    decision = forms.ChoiceField(choices=[("pay", "Pay"), ("release", "Release")])


class _Review(forms.Form):
    ally = forms.CharField()
    choices = forms.JSONField(required=False)
    members = forms.JSONField(required=False)

    def clean(self):
        data = super().clean() or {}
        posted = self.data
        if isinstance(posted, QueryDict) and any(
            len(posted.getlist(field)) != 1 for field in self.fields
        ):
            raise forms.ValidationError("Review the alliance again.")
        if not isinstance(data.get("choices"), dict) or not isinstance(
            data.get("members"), list
        ):
            raise forms.ValidationError("Check the alliance choices and delegation.")
        return data


class _Decision(_Review):
    request_key = forms.UUIDField()
    intent = forms.ChoiceField(choices=[(key, key) for key in _SAVED])
    revision = forms.CharField()


class _Roll(forms.Form):
    correction = forms.UUIDField(required=False)
    revision = forms.CharField()


class _Injury(_Roll):
    request_key = forms.UUIDField()
    face = forms.IntegerField(min_value=1, max_value=6)
    decision = forms.ChoiceField(
        required=False, choices=[("accept", "Accept"), ("decline", "Decline")]
    )


def _refused(exc):
    field = exc.field if isinstance(exc, FieldRefusal) else "__all__"
    response = {"errors": {field: [exc.public_message]}}
    if isinstance(exc, alliances.RejectedAlliance):
        response.update(terminal=True, requestKey=str(exc.request_key))
    return JsonResponse(
        response,
        status=409 if isinstance(exc, alliances.StaleAlliance) else 422,
    )


def _unauthorised():
    return JsonResponse({"error": "Sign in again to manage this alliance."}, status=401)


def _owned_alliance_gang(request, pk):
    if not flags.enabled(flags.ALLIANCES, request.user):
        raise Http404
    return _own_gang_or_404(request, pk)


def _alliance_tab(gang):
    return reverse("n26-gang", args=[gang.pk]) + "#alliance"


def _save_data(request, form):
    return {**form.cleaned_data, "recover": request.GET.get("recover") == "1"}


@never_cache
@require_GET
def page(request, pk):
    reviewing = request.GET.get("review") == "1"
    if not request.user.is_authenticated:
        return (
            _unauthorised() if reviewing else redirect_to_login(request.get_full_path())
        )
    gang = _owned_alliance_gang(request, pk)
    if reviewing:
        form = _Review(request.GET)
        if not form.is_valid():
            return JsonResponse({"errors": dict(form.errors)}, status=422)
        try:
            return JsonResponse(
                alliances.review(gang, request.user, **form.cleaned_data)
            )
        except Refusal as exc:
            return _refused(exc)

    props = {
        **alliances.page(gang, request.user),
        "gangName": gang.name,
        "gangHref": _alliance_tab(gang),
        "credits": None if gang.credits_unlimited else gang.credits,
        "rating": gang.rating,
        "href": reverse("n26-alliances", args=[gang.pk]),
        "commandHref": reverse("n26-alliances-command", args=[gang.pk]),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"alliances:{request.user.pk}:{gang.pk}",
        "signInHref": reverse("account_login")
        + "?"
        + urlencode({"next": request.get_full_path()}),
    }
    return render(
        request, "n26/alliances.html", {"gang": gang, "alliance_props": props}
    )


def _feedback(request, message, request_key):
    tag = f"alliance-{request_key}"
    storage = messages.get_messages(request)
    assert isinstance(storage, BaseStorage)
    queued = any(tag in (entry.extra_tags or "").split() for entry in storage)
    storage.used = False
    if not queued:
        messages.success(request, message, extra_tags=tag)


@never_cache
@require_POST
def command(request, pk):
    if not request.user.is_authenticated:
        return _unauthorised()
    gang = _owned_alliance_gang(request, pk)
    form = _Decision(request.POST)
    if not form.is_valid():
        return JsonResponse({"errors": dict(form.errors)}, status=422)
    try:
        receipt = alliances.submit(gang, request.user, **_save_data(request, form))
    except Refusal as exc:
        return _refused(exc)
    intent = form.cleaned_data["intent"]
    _feedback(request, _SAVED[intent], receipt.request_key)
    if intent == "form":
        destination = reverse("n26-alliances", args=[gang.pk])
    elif intent == "break":
        destination = _alliance_tab(gang)
    else:
        destination = reverse("n26-gang", args=[gang.pk])
    return JsonResponse(
        {
            "outcome": "saved",
            "requestKey": str(receipt.request_key),
            "destination": destination,
        }
    )


@never_cache
@require_http_methods(["GET", "POST"])
def permission(request, pk):
    if not request.user.is_authenticated:
        if request.method == "POST":
            return _unauthorised()
        return redirect_to_login(request.get_full_path())
    gang = _any_gang_or_404(request, pk)
    try:
        facts = alliance_permission.preview(gang, request.user)
    except Refusal:
        raise Http404("No permission to manage this alliance") from None
    destination = reverse("n26-gang", args=[gang.pk])
    if request.method == "POST":
        form = _Permission(request.POST)
        if not form.is_valid():
            return JsonResponse({"errors": dict(form.errors)}, status=422)
        try:
            receipt = alliance_permission.grant(
                gang, request.user, **_save_data(request, form)
            )
        except Refusal as exc:
            return _refused(exc)
        _feedback(
            request, "Permission granted for one new alliance.", receipt.request_key
        )
        return JsonResponse(
            {
                "outcome": "saved",
                "requestKey": str(receipt.request_key),
                "destination": destination,
            }
        )
    props = {
        **facts,
        "mode": "permission",
        "gangName": gang.name,
        "gangHref": _alliance_tab(gang),
        "href": reverse("n26-alliance-permission", args=[gang.pk]),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"alliance-permission:{request.user.pk}:{gang.pk}",
    }
    return render(
        request, "n26/alliances.html", {"gang": gang, "alliance_props": props}
    )


@never_cache
@require_http_methods(["GET", "POST"])
def settle(request, pk):
    if not request.user.is_authenticated:
        if request.method == "POST":
            return _unauthorised()
        return redirect_to_login(request.get_full_path())
    gang = _owned_alliance_gang(request, pk)
    destination = _alliance_tab(gang)
    if request.method == "POST":
        form = _Settlement(request.POST)
        if not form.is_valid():
            return JsonResponse({"errors": dict(form.errors)}, status=422)
        try:
            receipt = alliance_settlement.settle(
                gang, request.user, **_save_data(request, form)
            )
        except Refusal as exc:
            return _refused(exc)
        _feedback(request, "Awakening settled.", receipt.request_key)
        return JsonResponse(
            {
                "outcome": "saved",
                "requestKey": str(receipt.request_key),
                "destination": destination,
            }
        )
    facts = None
    if request.GET.get("recover") == "1":
        try:
            key = forms.UUIDField().clean(request.GET.get("request_key"))
        except forms.ValidationError:
            return redirect(destination)
        facts = alliance_settlement.recovery(gang, request.user, key)
    if not facts:
        try:
            facts = alliance_settlement.preview(gang, request.user)
        except Refusal:
            return redirect(destination)
    props = {
        **facts,
        "mode": "settle",
        "gangName": gang.name,
        "gangHref": destination,
        "href": reverse("n26-alliance-settle", args=[gang.pk]),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"alliance-settle:{request.user.pk}:{gang.pk}:{facts['agreementId']}",
    }
    return render(
        request, "n26/alliances.html", {"gang": gang, "alliance_props": props}
    )


@never_cache
@require_http_methods(["GET", "POST"])
def injury(request, pk, member_id):
    if not request.user.is_authenticated:
        if request.method == "POST":
            return _unauthorised()
        return redirect_to_login(request.get_full_path())
    gang = _owned_alliance_gang(request, pk)
    try:
        member_id = to_ulid(member_id)
    except ValueError:
        raise Http404("No such delegate") from None
    href = reverse("n26-alliance-injury", args=[gang.pk, member_id])
    if request.method == "POST":
        intent = request.POST.get("intent")
        if intent not in {"roll", "save"}:
            return _refused(Refusal("Choose whether to roll or record the injury."))
        form = (_Roll if intent == "roll" else _Injury)(request.POST)
        if not form.is_valid():
            return JsonResponse({"errors": dict(form.errors)}, status=422)
        try:
            if intent == "roll":
                facts = alliance_injury.preview(
                    gang,
                    request.user,
                    member_id,
                    correction=form.cleaned_data["correction"],
                )
                if (
                    not facts["canRecord"]
                    or facts["revision"] != form.cleaned_data["revision"]
                ):
                    raise alliances.StaleAlliance(
                        "Review this fighter’s current status before rolling."
                    )
                return JsonResponse({"outcome": "rolled", "face": Dice.roll(Dice.D6)})
            receipt = alliance_injury.apply(
                gang, request.user, member_id, **_save_data(request, form)
            )
        except Refusal as exc:
            return _refused(exc)
        return JsonResponse(
            {
                "outcome": "saved",
                "requestKey": str(receipt.request_key),
                "destination": href,
            }
        )

    try:
        correction = forms.UUIDField(required=False).clean(request.GET.get("correct"))
        facts = alliance_injury.preview(
            gang, request.user, member_id, correction=correction
        )
    except forms.ValidationError:
        raise Http404("Invalid correction") from None
    except Refusal as exc:
        if request.GET.get("correct"):
            messages.warning(request, exc.public_message)
            return redirect(href)
        raise Http404("No such delegate") from None
    props = {
        **facts,
        "gangName": gang.name,
        "gangHref": _alliance_tab(gang),
        "name": injury_name(gang, member_id, facts["name"]),
        "allianceHref": reverse("n26-alliances", args=[gang.pk]),
        "href": href,
        "correction": str(correction or ""),
        "csrfToken": get_token(request),
        "requestKey": str(uuid4()),
        "recoveryKey": f"alliance-injury:{request.user.pk}:{gang.pk}:{member_id}",
    }
    return render(request, "n26/alliances.html", {"gang": gang, "injury_props": props})
