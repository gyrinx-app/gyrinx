"""Staff library and editor bootstrap. Draft actions resolve access again."""

from uuid import UUID, uuid4

from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import Http404
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from gyrinx.pages.revisions import display_blocks
from gyrinx.site.models import ChangelogEntry, ChangelogEntryTag

from . import api, documents, services
from .models import ChangelogDraft


def _check_access(request):
    if not settings.CHANGELOG_EDITOR_ENABLED:
        raise Http404
    if not services.can_edit(request.user):
        raise PermissionDenied


def _tags():
    return list(ChangelogEntryTag.objects.order_by("name").values("id", "name"))


def library(user, tags, *, switcher=False):
    names = {str(row["id"]): row["name"] for row in tags}
    rows = ChangelogEntry.objects.all()
    if switcher or not services.can_publish(user, new=False):
        rows = rows.filter(archived=False)
    result = []
    copy_allowed = not switcher and services.can_start(user)
    admin_allowed = not switcher and services.can_publish(user, new=False)
    for row in (
        rows.select_related("cms_draft")
        .only(
            "id",
            "archived",
            "date",
            "title",
            "cms_draft__id",
            "cms_draft__active",
            "cms_draft__title",
            "cms_draft__details",
        )
        .prefetch_related("tags")
    ):
        draft = getattr(row, "cms_draft", None)
        if draft and (not draft.active or row.archived):
            draft = None
        result.append(
            {
                "title": (draft.title.strip() or row.title) if draft else row.title,
                "date": (draft.details["date"] or None)
                if draft
                else row.date.isoformat(),
                "tags": [names[t] for t in draft.details["tags"] if t in names]
                if draft
                else sorted(t.name for t in row.tags.all()),
                "href": reverse(
                    "admin:gyrinxsite_changelogentry_change"
                    if row.archived
                    else "changelog-edit",
                    args=[row.pk],
                ),
                "copy": reverse("changelog-new", query={"copy": row.pk})
                if copy_allowed and not row.archived
                else None,
                "admin": reverse(
                    "admin:gyrinxsite_changelogentry_change", args=[row.pk]
                )
                if admin_allowed
                else None,
                "status": "archived"
                if row.archived
                else "changes"
                if draft
                else "published",
                "live": None
                if row.archived
                else reverse("changelog-entry", args=[row.pk]),
            }
        )
    for draft in (
        services.unpublished(user)
        .only("id", "title", "details", "active")
        .order_by("-modified")
    ):
        if switcher and not draft.active:
            continue
        result.append(
            {
                "title": draft.title.strip() or "Untitled entry",
                "date": draft.details["date"] or None,
                "tags": [names[t] for t in draft.details["tags"] if t in names],
                "href": reverse("changelog-draft-edit", args=[draft.pk]),
                "status": "draft" if draft.active else "discarded",
                "live": None,
                "copy": None,
                "admin": None,
            }
        )
    return sorted(result, key=lambda row: row["date"] or "", reverse=True)


@never_cache
@require_GET
def index(request):
    _check_access(request)
    return render(
        request,
        "changelog_authoring/index.html",
        {
            "library": {
                "csrfToken": get_token(request),
                "items": library(request.user, _tags()),
                "create": reverse("changelog-new")
                if services.can_start(request.user)
                else None,
            }
        },
    )


def new(request):
    if "copy" in request.GET:
        return copy(request)
    return edit(request)


@never_cache
@require_POST
@csrf_protect
def copy(request):
    _check_access(request)
    try:
        entry_id = UUID(request.GET["copy"])
        draft = services.copy_published(request.user, entry_id)
    except ValueError, ChangelogEntry.DoesNotExist:
        raise Http404 from None
    except ValidationError as exc:
        return render(
            request,
            "changelog_authoring/unavailable.html",
            {"reason": exc.messages[0]},
            status=409,
        )
    return redirect("changelog-draft-edit", draft_id=draft.pk)


def _endpoints(target):
    if target.entry_id:
        edit = reverse("changelog-edit", args=[target.entry_id])
        ids = {"entry_id": target.entry_id}
    else:
        edit = reverse("changelog-draft-edit", args=[target.draft_id])
        ids = {"draft_id": target.draft_id}
    return {
        "edit": edit,
        "list": reverse("changelog-list"),
        **{
            action: reverse(f"changelog-draft-{action}", kwargs=ids)
            for action in api.actions
        },
    }


def _scope(user):
    return f"changelog-draft:{user.pk}"


def _signer(user):
    return signing.Signer(salt=_scope(user))


def _editor(request, target, entry, draft):
    user = request.user
    current = services.working_copy(entry, draft)
    version = documents.live_version(entry)
    tags = _tags()
    props = {
        "title": current.title,
        "blocks": display_blocks(current),
        "cover": current.cover,
        "details": current.details,
        "changelog": {
            "tags": tags,
            "colours": [
                {"value": value, "label": label}
                for value, label in ChangelogEntryTag.Colour.choices
            ],
        },
        "version": version,
        "draftVersion": draft.version,
        "savedAt": draft.modified.isoformat() if draft.active else None,
        "savedBy": draft.updated_by.get_username()
        if draft.active and draft.updated_by_id
        else None,
        "needsReview": draft.active and draft.base_version != version,
        "discarded": not entry and bool(draft.version) and not draft.active,
        "canPublish": services.can_publish(user, new=not entry),
        "url": reverse("changelog-entry", args=[entry.pk]) if entry else "",
        "liveTitle": entry.title if entry else "",
        "creating": not entry,
        "pages": [
            {
                "href": row["href"],
                "label": row["title"],
                "description": row["date"] or "",
                **(
                    {"draft": "new" if row["status"] == "draft" else "changed"}
                    if row["status"] != "published"
                    else {}
                ),
            }
            for row in library(user, tags, switcher=True)
        ],
        "endpoints": _endpoints(target),
        "csrfToken": get_token(request),
        "recoveryKey": f"{_scope(user)}:entry:{entry.pk}"
        if entry
        else f"{_scope(user)}:new:{draft.pk}",
    }
    if entry and draft.published_version is not None:
        props["previousRecoveryKey"] = f"{_scope(user)}:new:{draft.pk}"
    if not entry and not draft.version:
        props["resume"] = reverse(
            "changelog-new", query={"resume": _signer(user).sign(str(draft.pk))}
        )
    return render(request, "changelog_authoring/edit.html", {"editor": props})


@never_cache
@require_GET
def edit(request, pk=None, draft_id=None):
    _check_access(request)
    start = pk is None and draft_id is None
    if start and "resume" in request.GET:
        try:
            draft_id = UUID(_signer(request.user).unsign(request.GET["resume"]))
        except signing.BadSignature, ValueError:
            raise Http404 from None
        if ChangelogDraft.objects.filter(pk=draft_id).exists():
            return redirect("changelog-draft-edit", draft_id=draft_id)
    elif start:
        draft_id = uuid4()
    target = services.Target(entry_id=pk, draft_id=draft_id)
    try:
        entry, draft = target.open(request.user, start=start)
        return _editor(request, target, entry, draft)
    except ChangelogDraft.DoesNotExist:
        entry = ChangelogEntry.live().filter(cms_draft__pk=draft_id).first()
        if entry:
            return redirect("changelog-edit", pk=entry.pk)
        raise Http404 from None
    except ChangelogEntry.DoesNotExist:
        raise Http404 from None
    except ValidationError as exc:
        return render(
            request,
            "changelog_authoring/unavailable.html",
            {"reason": exc.messages[0]},
            status=409,
        )
