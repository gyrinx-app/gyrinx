"""The wire contract shared by editors using the Pages draft client."""

import json
from functools import wraps

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_POST

from gyrinx.pages.drafts.services import Version, history


def draft_command(response, *fields):
    def decorate(view):
        @require_POST
        @csrf_protect
        @response
        @wraps(view)
        def command(request, target):
            if request.content_type != "application/json":
                raise ValidationError("Send the document as JSON.")
            try:
                data = json.loads(request.body)
            except (ValueError, RecursionError) as exc:
                raise ValidationError("Check the document format.") from exc
            if not isinstance(data, dict):
                raise ValidationError("Reload the page and try again.")
            version = Version(data.pop("version", None), data.pop("draftVersion", None))
            if data.keys() - set(fields):
                raise ValidationError("Reload the page and try again.")
            return JsonResponse(view(request, target, version, data))

        return command

    return decorate


def saved(draft):
    return {
        "draftVersion": draft.version,
        "savedAt": draft.modified.isoformat(),
        "savedBy": draft.updated_by.get_username()
        if draft.updated_by_id
        else "Deleted user",
    }


def checkpoints(draft):
    return [
        {
            "number": row["version"],
            "created": row["saved_at"].isoformat(),
            "author": row["author__username"] or "Deleted user",
            "title": row["title"],
        }
        for row in history(draft).values(
            "version", "saved_at", "title", "author__username"
        )
    ]
