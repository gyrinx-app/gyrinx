"""Staff editing of existing pages. The public reader never loads editor data."""

import json
from copy import copy
from dataclasses import asdict
from functools import wraps

from django import forms
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from gyrinx.pages import revisions
from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.presentation import sanitise_flatpage_html
from gyrinx.pages.views import render_flatpage
from n23.core.views.upload import tinymce_upload


def _pages(request):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise Http404
    if not request.user.has_perm("flatpages.change_flatpage"):
        raise PermissionDenied
    return accessible_flatpages(site_id=settings.SITE_ID, user=request.user)


@never_cache
@require_GET
def index(request):
    pages = _pages(request).only("title", "url", "template_name").order_by("url")
    return render(request, "flatpages/index.html", {"pages": pages})


@never_cache
@require_GET
def edit(request, pk):
    page = get_object_or_404(_pages(request), pk=pk)
    try:
        document = revisions.load(page)
    except (ValidationError, revisions.Conflict) as exc:
        reason = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        return render(
            request, "flatpages/unavailable.html", {"page": page, "reason": reason}
        )
    endpoints = {
        key: reverse(f"flatpage-{key}", args=[pk])
        for key in ("preview", "save", "restore", "upload")
    }
    endpoints["list"] = reverse("flatpage-list")
    props = {
        **asdict(document),
        "url": page.get_absolute_url(),
        "endpoints": endpoints,
        "csrfToken": get_token(request),
    }
    return render(request, "flatpages/edit.html", {"editor": props})


def _command(view):
    @never_cache
    @require_POST
    @csrf_protect
    @wraps(view)
    def command(request, pk):
        page = get_object_or_404(_pages(request), pk=pk, template_name="")
        try:
            if request.content_type != "application/json":
                raise ValidationError("Send the page as JSON.")
            data = json.loads(request.body)
            if not isinstance(data, dict) or not isinstance(data.get("version"), str):
                raise ValidationError("Reload the page and try again.")
            return JsonResponse(view(request, page, data))
        except revisions.Conflict as exc:
            return JsonResponse({"error": str(exc)}, status=409)
        except ValidationError as exc:
            return JsonResponse({"error": exc.messages[0]}, status=400)
        except ValueError, RecursionError:
            return JsonResponse({"error": "Check the page format."}, status=400)

    return command


@_command
def preview(request, page, data):
    if "revision" in data:
        draft = revisions.preview_revision(page, number=data["revision"])
    else:
        draft = revisions.preview(
            page,
            version=data["version"],
            title=data.get("title"),
            blocks=data.get("blocks"),
        )
    reader = copy(request)
    reader.method = "GET"
    reader.path = reader.path_info = page.get_absolute_url()
    response = render_flatpage(reader, draft, site_id=settings.SITE_ID)
    return {
        "html": response.content.decode(),
        "body": sanitise_flatpage_html(draft.content),
    }


@_command
def save(request, page, data):
    return asdict(
        revisions.save(
            page,
            version=data["version"],
            title=data.get("title"),
            blocks=data.get("blocks"),
            user=request.user,
        )
    )


@_command
def restore(request, page, data):
    return asdict(
        revisions.restore(
            page,
            version=data["version"],
            number=data.get("revision"),
            user=request.user,
        )
    )


@never_cache
@require_POST
@csrf_protect
def upload(request, pk):
    get_object_or_404(_pages(request), pk=pk, template_name="")
    try:
        image = forms.ImageField().clean(request.FILES.get("file"))
    except ValidationError:
        return JsonResponse({"error": "Choose an image file."}, status=400)
    if image.image.format not in {"JPEG", "PNG", "GIF", "WEBP"}:
        return JsonResponse(
            {"error": "Choose a JPEG, PNG, GIF or WebP image."}, status=400
        )
    return tinymce_upload(request)
