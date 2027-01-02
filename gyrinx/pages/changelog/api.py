"""Authenticated changelog endpoints for the shared Pages editor."""

from datetime import date
from functools import partial, wraps

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import Http404, JsonResponse
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from gyrinx.pages.drafts.api import save_media
from gyrinx.pages.drafts.commands import checkpoints, draft_command, saved
from gyrinx.pages.revisions import Conflict
from gyrinx.site.models import ChangelogEntry, ChangelogEntryTag

from . import documents, services
from .models import ChangelogDraft


def _response(view):
    @never_cache
    @wraps(view)
    def respond(request, **ids):
        if not settings.CHANGELOG_EDITOR_ENABLED:
            raise Http404
        try:
            return view(request, services.Target(**ids))
        except ChangelogEntry.DoesNotExist, ChangelogDraft.DoesNotExist:
            raise Http404 from None
        except Conflict:
            return JsonResponse(
                {
                    "error": "The draft or published entry changed. Review the latest copy before continuing."
                },
                status=409,
            )
        except ValidationError as exc:
            return JsonResponse({"error": exc.messages[0]}, status=400)

    return respond


_command = partial(draft_command, _response)
_FIELDS = ("title", "blocks", "cover", "details")


@_command(*_FIELDS)
def save(request, target, version, data):
    return saved(services.save(target, request.user, version, data))


@_command()
def publish(request, target, version, data):
    entry = services.publish(target, request.user, version)
    messages.success(request, "Entry published.")
    return {"edit": reverse("changelog-edit", args=[entry.pk])}


@_command()
def discard(request, target, version, data):
    services.discard(target, request.user, version)
    messages.success(request, "Draft discarded. You can recover it for 30 days.")
    return {
        "edit": reverse("changelog-edit", args=[target.entry_id])
        if target.entry_id
        else reverse("changelog-list")
    }


@_command()
def review(request, target, version, data):
    services.review(target, request.user, version)
    return {"edit": reverse("changelog-edit", args=[target.entry_id])}


@_command("revision", "snapshot")
def restore(request, target, version, data):
    draft = services.restore(target, request.user, version, data)
    messages.success(request, "Version restored as a draft.")
    return saved(draft)


@require_GET
@_response
def history(request, target):
    entry, draft = target.open(request.user)
    rows = (
        entry.cms_revisions.order_by("-number").values(
            "number", "title", "author__username", "created"
        )
        if entry
        else []
    )
    return JsonResponse(
        {
            "published": [
                {
                    "number": row["number"],
                    "title": row["title"],
                    "created": row["created"].isoformat(),
                    "author": row["author__username"]
                    or ("Original entry" if row["number"] == 1 else "Unknown author"),
                }
                for row in rows
            ],
            "checkpoints": checkpoints(draft),
        }
    )


@_command(*_FIELDS, "revision", "snapshot", "dark")
def preview(request, target, version, data):
    entry, draft = target.open(request.user, start=version.draft == 0)
    services.verify(version, entry, draft, review=True)
    dark = data.pop("dark", False) is True
    if "revision" in data or "snapshot" in data:
        item = services.past(
            entry, draft, revision=data.get("revision"), snapshot=data.get("snapshot")
        )
    else:
        item = documents.edited(services.working_copy(entry, draft), **data)
    content = render_to_string("changelog_authoring/body.html", {"entry": item})
    tags = ChangelogEntryTag.objects.filter(pk__in=item.details["tags"]).order_by(
        "name"
    )
    return {
        "html": render_to_string(
            "changelog_authoring/preview.html",
            {
                "entry": item,
                "day": date.fromisoformat(item.details["date"])
                if item.details["date"]
                else None,
                "tags": [
                    {
                        "name": t.name,
                        "color": "ink" if t.colour == "default" else t.colour,
                    }
                    for t in tags
                ],
                "dark": dark,
                "content": content,
            },
        ),
        "body": content,
        "cover": item.cover,
    }


@require_POST
@csrf_protect
@_response
def upload(request, target):
    target.open(request.user, start=True)
    return save_media(request)


actions = {
    "save": save,
    "publish": publish,
    "discard": discard,
    "review": review,
    "preview": preview,
    "restore": restore,
    "history": history,
    "upload": upload,
}
