"""Shared HTTP handling for a gang or model created by a named form."""

from dataclasses import dataclass
from functools import wraps
from hashlib import sha256
from uuid import UUID, uuid4

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.messages.storage.base import BaseStorage
from django.core.signing import BadSignature, Signer
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods
from django.views.decorators.vary import vary_on_headers

from n26.core.creation import Created, DifferentSubmission, PreviousResultGone, submit


def _json(request):
    return (
        request.resolver_match.url_name.endswith("-command")
        or request.get_preferred_type(["text/html", "application/json"])
        == "application/json"
    )


def creation_page(view):
    html = login_required(view)

    @never_cache
    @vary_on_headers("Accept")
    @require_http_methods(["GET", "POST"])
    @wraps(view)
    def authenticated(request, *args, **kwargs):
        if not request.user.is_authenticated and _json(request):
            return JsonResponse(
                {"error": "Sign in again to save this change."}, status=401
            )
        return html(request, *args, **kwargs)

    return authenticated


@dataclass
class Submission:
    props: dict
    created: Created | None = None
    applied: bool = False
    response: HttpResponse | None = None


def _message_tag(key):
    return f"creation-{sha256(key.encode()).hexdigest()[:24]}"


def _recovery_tag(request):
    _, _, scope = _scope(request)
    try:
        return Signer(salt=f"{scope}:recover").unsign(request.GET.get("recover", ""))
    except BadSignature:
        return None


def render_creation(request, template, context):
    # A browser can receive the success cookie but lose the JSON body. On
    # recovery, leave the confirmation to the retry and show unrelated alerts.
    if request.method == "GET" and (tag := _recovery_tag(request)):
        context["messages"] = [
            m
            for m in messages.get_messages(request)
            if tag not in (m.extra_tags or "").split()
        ]
    return render(request, template, context)


def _success(request, key, target, message, *, warning=False):
    tag = _message_tag(key)
    storage = messages.get_messages(request)
    assert isinstance(storage, BaseStorage)
    queued = any(tag in (m.extra_tags or "").split() for m in storage)
    storage.used = False
    if not queued:
        notify = messages.warning if warning else messages.success
        notify(request, message, extra_tags=tag)
    if _json(request):
        return JsonResponse({"outcome": "saved", "requestKey": key, "nextUrl": target})
    return redirect(target)


def complete(request, submission, target, message):
    return _success(
        request,
        submission.props["requestKey"],
        target,
        message if submission.applied else "Your earlier save was confirmed.",
    )


def _scope(request):
    page = request.resolver_match.url_name.removesuffix("-command")
    path = reverse(page, kwargs=request.resolver_match.kwargs)
    return page, path, f"n26-creation:{request.user.pk}:{path}"


def require_recovery(request):
    """Only a reader who saw this form can check it after its source disappears."""
    _, _, scope = _scope(request)
    signer = Signer(salt=scope)
    if request.method == "GET":
        if _recovery_tag(request):
            return
    else:
        try:
            signer.unsign_object(request.POST.get("request_key", ""))
            return
        except BadSignature:
            pass
    raise Http404


def attempt(request, form, create, *, quote=None, unavailable=False):
    """Bind each issued key to the player, page and any price the player saw."""
    page, path, scope = _scope(request)
    signer = Signer(salt=scope)
    token = request.POST.get("request_key", "")
    submission = Submission(
        {
            "requestKey": token,
            "recoveryKey": scope,
            "recoveryHref": "",
            "commandHref": reverse(
                f"{page}-command", kwargs=request.resolver_match.kwargs
            ),
            "unavailable": unavailable,
        }
    )

    def offer(key):
        price = quote() if quote else None
        issued = signer.sign_object([str(key), price])
        recovery = Signer(salt=f"{scope}:recover").sign(_message_tag(issued))
        href = reverse(
            page, kwargs=request.resolver_match.kwargs, query={"recover": recovery}
        )
        submission.props.update(requestKey=issued, quote=price, recoveryHref=href)

    if request.method == "GET":
        if not unavailable:
            offer(uuid4())
        return submission
    try:
        key, reviewed = signer.unsign_object(token)
        receipt, submission.created, submission.applied = submit(
            actor=request.user,
            key=UUID(key),
            task=path,
            form=form,
            create=lambda: create(reviewed),
        )
    except BadSignature, DifferentSubmission:
        problem = "This form is out of date. Reload it to review your choices."
        submission.props["requestKey"] = ""
        if _json(request):
            submission.response = JsonResponse(
                {
                    "outcome": "reload",
                    "requestKey": token,
                    "errors": {"__all__": [problem]},
                },
                status=409,
            )
        else:
            form.add_error(None, problem)
    except PreviousResultGone:
        submission.response = _success(
            request,
            token,
            reverse("n26-gangs"),
            "Your earlier save completed. It is no longer available.",
            warning=True,
        )
    else:
        if receipt.errors:
            offer(receipt.pk.to_uuid())
            if _json(request):
                submission.response = JsonResponse(
                    {
                        "outcome": "rejected",
                        "requestKey": token,
                        "nextKey": submission.props["requestKey"],
                        "quote": submission.props["quote"],
                        "unavailable": unavailable,
                        "errors": receipt.errors,
                        "recoveryHref": submission.props["recoveryHref"],
                    },
                    status=422,
                )
            elif not submission.applied:
                # Redraw the first refusal even if today's library would accept the input.
                form.errors.clear()
                for field, lines in receipt.errors.items():
                    for line in lines:
                        form.add_error(None if field == "__all__" else field, line)
    return submission
