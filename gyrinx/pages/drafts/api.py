"""Staff commands for shared page drafts. All URLs use the admin access gate."""

import json
from functools import wraps

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.flatpages.models import FlatPage
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.template.loader import render_to_string
from django.urls import path, reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from gyrinx.pages import revisions
from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.drafts import services as drafts
from gyrinx.pages.drafts.models import FlatPageDraft
from gyrinx.pages.presentation import (
    build_flatpage_presentation,
    sanitise_flatpage_html,
)
from n23.core.models.upload import UPLOAD_MAX_BYTES
from n23.core.views.upload import save_upload


def _target(**ids):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise Http404
    return drafts.Target(**ids)


def _response(view):
    @never_cache
    @wraps(view)
    def respond(request, **ids):
        try:
            return view(request, _target(**ids))
        except FlatPage.DoesNotExist, FlatPageDraft.DoesNotExist:
            raise Http404 from None
        except revisions.Conflict:
            return JsonResponse(
                {
                    "error": "The draft or live page changed. Review the latest copy before continuing."
                },
                status=409,
            )
        except ValidationError as exc:
            return JsonResponse({"error": exc.messages[0]}, status=400)

    return respond


def _command(*fields):
    """Require both versions. Publish never accepts a replacement document."""

    def decorate(view):
        @require_POST
        @csrf_protect
        @_response
        @wraps(view)
        def command(request, target):
            if request.content_type != "application/json":
                raise ValidationError("Send the page as JSON.")
            try:
                data = json.loads(request.body)
            except (ValueError, RecursionError) as exc:
                raise ValidationError("Check the page format.") from exc
            if not isinstance(data, dict):
                raise ValidationError("Reload the page and try again.")
            version = drafts.Version(
                data.pop("version", None), data.pop("draftVersion", None)
            )
            if data.keys() - set(fields):
                raise ValidationError("Reload the page and try again.")
            return JsonResponse(view(request, target, version, data))

        return command

    return decorate


def _saved(draft):
    return {
        "draftVersion": draft.version,
        "savedAt": draft.modified.isoformat(),
        "savedBy": draft.updated_by.get_username()
        if draft.updated_by_id
        else "Deleted user",
    }


@_command("title", "blocks", "proposal")
def save(request, target, version, data):
    proposal = None
    if "proposal" in data:
        values = data["proposal"]
        if not isinstance(values, dict) or values.keys() - {
            "path",
            "audience",
            "groups",
        }:
            raise ValidationError("Check the page settings.")
        proposal = drafts.Proposal(**values)
    draft = drafts.save(
        target,
        user=request.user,
        version=version,
        title=data.get("title"),
        blocks=data.get("blocks"),
        proposal=proposal,
    )
    return _saved(draft)


@_command()
def publish(request, target, version, data):
    page = drafts.publish(target, user=request.user, version=version)
    if (
        not accessible_flatpages(site_id=settings.SITE_ID, user=request.user)
        .filter(pk=page.pk)
        .exists()
    ):
        messages.success(
            request, "Page published. Only members of the selected groups can open it."
        )
        return {"edit": reverse("flatpage-list")}
    messages.success(request, "Page published.")
    return {"edit": reverse("flatpage-edit", args=[page.pk])}


@_command()
def discard(request, target, version, data):
    drafts.discard(target, user=request.user, version=version)
    messages.success(
        request, "Draft discarded. You can recover it from version history for 30 days."
    )
    return {
        "edit": reverse("flatpage-edit", args=[target.page_id])
        if target.page_id
        else reverse("flatpage-list")
    }


@_command()
def review(request, target, version, data):
    drafts.accept_live_change(target, user=request.user, version=version)
    return {"edit": reverse("flatpage-edit", args=[target.page_id])}


@_command("revision", "snapshot")
def restore(request, target, version, data):
    draft = drafts.restore(target, user=request.user, version=version, **data)
    messages.success(request, "Version restored as a draft.")
    return _saved(draft)


@require_GET
@_response
def history(request, target):
    page, draft = target.open(request.user)
    snapshots = drafts.history(draft).values(
        "version", "saved_at", "title", "author__username"
    )
    return JsonResponse(
        {
            "published": revisions.published_history(page) if page.pk else [],
            "checkpoints": [
                {
                    "number": row["version"],
                    "created": row["saved_at"].isoformat(),
                    "author": row["author__username"] or "Deleted user",
                    "title": row["title"],
                }
                for row in snapshots
            ],
        }
    )


@_command("title", "blocks", "revision", "snapshot", "dark")
def preview(request, target, version, data):
    page, draft = target.open(request.user, start=version.draft == 0)
    version.check(page, draft, review=True)
    if "revision" in data or "snapshot" in data:
        candidate = drafts.past(
            page, draft, revision=data.get("revision"), snapshot=data.get("snapshot")
        )
    else:
        candidate = revisions.edit_revision(
            drafts.working_copy(page, draft),
            data.get("title"),
            data.get("blocks"),
            allow_untitled=True,
        )
    revisions.apply_revision(page, candidate)
    return render_preview(request, page, dark=data.get("dark") is True)


@require_POST
@csrf_protect
@_response
def upload(request, target):
    target.open(request.user, start=True)
    return save_media(request)


# These paths must never match an older worker's direct publication URLs.
actions = {
    "save": save,
    "publish": publish,
    "restore": restore,
    "discard": discard,
    "review": review,
    "history": history,
    "preview": preview,
    "upload": upload,
}
patterns = [
    path(f"{prefix}/{action}/", view, name=f"flatpage-draft-{action}")
    for prefix in ("<int:page_id>/draft", "drafts/<uuid:draft_id>")
    for action, view in actions.items()
]


def render_preview(request, draft, *, dark):
    presentation = build_flatpage_presentation(
        page=draft, site_id=settings.SITE_ID, user=request.user
    )
    return {
        "html": render_to_string(
            "flatpages/preview.html",
            {
                "flatpage": draft,
                "presentation": presentation,
                "dark": dark,
            },
        ),
        "body": sanitise_flatpage_html(draft.content),
    }


def save_media(request):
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
