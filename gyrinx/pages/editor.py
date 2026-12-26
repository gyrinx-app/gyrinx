"""Staff editing of pages. The public reader never loads editor data."""

import json
from dataclasses import asdict
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import Group
from django.contrib.flatpages.models import FlatPage
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Exists, Max, OuterRef
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from gyrinx.pages import revisions
from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.models import FlatPageVisibility
from gyrinx.pages.presentation import (
    build_flatpage_presentation,
    sanitise_flatpage_html,
)
from n23.core.models.upload import UPLOAD_MAX_BYTES
from n23.core.views.upload import save_upload


def _pages(request):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise Http404
    if not request.user.has_perm("flatpages.change_flatpage"):
        raise PermissionDenied
    return accessible_flatpages(site_id=settings.SITE_ID, user=request.user)


def _target(request, pk):
    pages = _pages(request)
    if pk is not None:
        return get_object_or_404(pages, pk=pk)
    if not request.user.has_perm("flatpages.add_flatpage"):
        raise PermissionDenied
    return FlatPage(url="/", title="", content="")


def _directory(request):
    pages = (
        _pages(request)
        .annotate(
            restricted=Exists(
                FlatPageVisibility.objects.filter(page_id=OuterRef("pk"))
            ),
            edited=Max("document__revisions__created"),
        )
        .order_by("url")
        .values(
            "pk",
            "url",
            "title",
            "registration_required",
            "restricted",
            "edited",
            "template_name",
        )
    )
    return [
        {
            "label": row["title"],
            "description": row["url"],
            "href": reverse("flatpage-edit", args=[row["pk"]]),
            "settings": reverse("admin:flatpages_flatpage_change", args=[row["pk"]]),
            "access": "Groups"
            if row["restricted"]
            else "Signed in"
            if row["registration_required"]
            else "Public",
            "edited": row["edited"].isoformat() if row["edited"] else None,
            "custom": bool(row["template_name"]),
        }
        for row in pages
    ]


@never_cache
@require_GET
def index(request):
    return render(
        request,
        "flatpages/index.html",
        {
            "directory": {
                "pages": _directory(request),
                "create": reverse("flatpage-new")
                if request.user.has_perm("flatpages.add_flatpage")
                else None,
            }
        },
    )


@never_cache
@require_GET
def edit(request, pk=None):
    page = _target(request, pk)
    try:
        document = revisions.load(page)
    except (ValidationError, revisions.Conflict) as exc:
        reason = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        return render(
            request, "flatpages/unavailable.html", {"page": page, "reason": reason}
        )
    if pk is None:
        endpoints = {
            key: reverse(f"flatpage-new-{key}") for key in ("preview", "save", "upload")
        }
        endpoints["edit"] = reverse("flatpage-new")
    else:
        endpoints = {
            key: reverse(f"flatpage-{key}", args=[pk])
            for key in ("edit", "preview", "save", "restore", "upload")
        }
    endpoints["list"] = reverse("flatpage-list")
    props = {
        **asdict(document),
        "url": page.get_absolute_url() if pk else "",
        "creating": pk is None,
        "pages": sorted(
            _directory(request),
            key=lambda row: (row["href"] == endpoints["edit"], row["edited"] or ""),
            reverse=True,
        ),
        "endpoints": endpoints,
        "csrfToken": get_token(request),
    }
    if pk is None and request.user.has_perm("pages.add_flatpagevisibility"):
        props["groups"] = list(
            Group.objects.annotate(
                member=Exists(request.user.groups.filter(pk=OuterRef("pk")))
            )
            .order_by("name")
            .values("id", "name", "member")
        )
    return render(request, "flatpages/edit.html", {"editor": props})


def _command(view):
    @never_cache
    @require_POST
    @csrf_protect
    @wraps(view)
    def command(request, pk=None):
        page = _target(request, pk)
        if page.template_name:
            raise Http404
        try:
            if request.content_type != "application/json":
                raise ValidationError("Send the page as JSON.")
            data = json.loads(request.body)
            if not isinstance(data, dict) or not isinstance(data.get("version"), str):
                raise ValidationError("Reload the page and try again.")
            return JsonResponse(view(request, page, data))
        except revisions.Conflict:
            return JsonResponse(
                {
                    "error": "The page or its audience changed. Copy your edits before reloading."
                },
                status=409,
            )
        except ValidationError as exc:
            return JsonResponse({"error": exc.messages[0]}, status=400)
        except ValueError, RecursionError:
            return JsonResponse({"error": "Check the page format."}, status=400)

    return command


@_command
def preview(request, page, data):
    if page.pk and "revision" in data:
        draft = revisions.preview_revision(page, number=data["revision"])
    else:
        draft = revisions.preview(
            page,
            version=data["version"],
            title=data.get("title"),
            blocks=data.get("blocks"),
        )
    presentation = build_flatpage_presentation(
        page=draft, site_id=settings.SITE_ID, user=request.user
    )
    return {
        "html": render_to_string(
            "flatpages/preview.html",
            {
                "flatpage": draft,
                "presentation": presentation,
                "dark": data.get("dark") is True,
            },
        ),
        "body": sanitise_flatpage_html(draft.content),
    }


@_command
def save(request, page, data):
    if not page.pk:
        created = revisions.create(
            page,
            user=request.user,
            path=data.get("path"),
            audience=data.get("audience"),
            group_ids=data.get("groups", []),
            title=data.get("title"),
            blocks=data.get("blocks"),
        )
        if (
            data.get("audience") == "groups"
            and not _pages(request).filter(pk=created.pk).exists()
        ):
            messages.success(
                request,
                "Page published. Only members of the selected groups can open it.",
            )
            return {"edit": reverse("flatpage-list")}
        return {"edit": reverse("flatpage-edit", args=[created.pk])}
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
def upload(request, pk=None):
    if _target(request, pk).template_name:
        raise Http404
    file = request.FILES.get("file")
    if file and file.size > UPLOAD_MAX_BYTES:
        return JsonResponse({"error": "Choose a file up to 10 MB."}, status=400)
    download = request.POST.get("kind") == "download"
    if download and file and file.content_type == "application/pdf":
        return save_upload(request, allow_pdf=True)
    try:
        image = forms.ImageField().clean(file)
    except ValidationError:
        message = (
            "Choose a PDF, JPEG, PNG, GIF or WebP file."
            if download
            else "Choose an image file."
        )
        return JsonResponse({"error": message}, status=400)
    if image.image.format not in {"JPEG", "PNG", "GIF", "WEBP"}:
        return JsonResponse(
            {"error": "Choose a JPEG, PNG, GIF or WebP image."}, status=400
        )
    return save_upload(request)
