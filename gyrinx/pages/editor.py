"""Staff reads for Pages. Draft commands live in drafts.api."""

from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.auth.models import Group
from django.contrib.flatpages.models import FlatPage
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Exists, Max, OuterRef
from django.http import Http404
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from gyrinx.pages import revisions
from gyrinx.pages.access import accessible_flatpages
from gyrinx.pages.drafts import api
from gyrinx.pages.drafts import services as drafts
from gyrinx.pages.drafts.models import DRAFT_RETENTION, FlatPageDraft
from gyrinx.pages.models import FlatPageVisibility


def _check_access(request):
    if not settings.FLATPAGE_EDITOR_ENABLED:
        raise Http404
    if not drafts.can_edit(request.user):
        raise PermissionDenied


def _directory(request):
    """Fetch only the metadata for every accessible page and its shared draft."""
    publisher = drafts.can_publish(request.user, new=False)
    pages = accessible_flatpages(site_id=settings.SITE_ID, user=request.user)
    if not publisher:
        pages = pages.filter(template_name="")
    rows = (
        pages.order_by("url")
        .values(
            "pk",
            "url",
            "title",
            "registration_required",
            "template_name",
            "draft__site_id",
            "draft__active",
            "draft__title",
            "draft__modified",
            "draft__updated_by__username",
        )
        .annotate(
            restricted=Exists(
                FlatPageVisibility.objects.filter(page_id=OuterRef("pk"))
            ),
            edited=Max("document__revisions__created"),
        )
    )
    result = []
    for row in rows:
        custom = bool(row["template_name"])
        editing = (
            row["draft__active"]
            and row["draft__site_id"] == settings.SITE_ID
            and not custom
        )
        last_edit = row["draft__modified"] if editing else row["edited"]
        result.append(
            {
                "label": row["title"],
                "description": row["url"],
                "href": reverse("flatpage-edit", args=[row["pk"]]),
                "settings": reverse("admin:flatpages_flatpage_change", args=[row["pk"]])
                if publisher
                else None,
                "access": "Groups"
                if row["restricted"]
                else "Signed in"
                if row["registration_required"]
                else "Public",
                "edited": last_edit.isoformat() if last_edit else None,
                "custom": custom,
                **(
                    {
                        "draft": "changed",
                        "draftTitle": row["draft__title"],
                        "savedBy": row["draft__updated_by__username"],
                    }
                    if editing
                    else {}
                ),
            }
        )
    return result


def _unpublished(user, *, include_discarded=False):
    rows = drafts.unpublished(user)
    if include_discarded:
        rows = rows.exclude(active=False, modified__lt=timezone.now() - DRAFT_RETENTION)
    else:
        rows = rows.filter(active=True)
    return [
        {
            "label": row["title"].strip() or "Untitled page",
            "description": row["path"],
            "href": reverse("flatpage-draft-edit", args=[row["pk"]]),
            "draft": "new" if row["active"] else "discarded",
            "savedBy": row["updated_by__username"],
            "edited": row["modified"].isoformat(),
        }
        for row in rows.order_by("-modified").values(
            "pk", "title", "path", "active", "modified", "updated_by__username"
        )
    ]


@never_cache
@require_GET
def index(request):
    _check_access(request)
    return render(
        request,
        "flatpages/index.html",
        {
            "directory": {
                "pages": _directory(request)
                + _unpublished(request.user, include_discarded=True),
                "create": reverse("flatpage-new")
                if drafts.can_start(request.user)
                else None,
            }
        },
    )


def _endpoints(target):
    if target.page_id is not None:
        edit = reverse("flatpage-edit", args=[target.page_id])
        ids = {"page_id": target.page_id}
    else:
        edit = reverse("flatpage-draft-edit", args=[target.draft_id])
        ids = {"draft_id": target.draft_id}
    return {
        "edit": edit,
        "list": reverse("flatpage-list"),
        **{
            action: reverse(f"flatpage-draft-{action}", kwargs=ids)
            for action in api.actions
        },
    }


def _recovery_scope(user):
    return f"page-draft:{settings.SITE_ID}:{user.pk}"


def _editor(request, target, page, draft):
    current = drafts.working_copy(page, draft)
    version = revisions.page_version(page, None if draft.active else current.number)
    endpoints = _endpoints(target)
    pages = [row for row in _directory(request) if not row["custom"]] + _unpublished(
        request.user
    )
    pages.sort(
        key=lambda row: (row["href"] == endpoints["edit"], row["edited"] or ""),
        reverse=True,
    )
    saved_at = draft.modified.isoformat() if draft.active else None
    # The directory already includes the author. Ignore a newer save made
    # between reading the draft and loading the page switcher.
    saved_by = next(
        (
            row.get("savedBy")
            for row in pages
            if row["href"] == endpoints["edit"] and row["edited"] == saved_at
        ),
        None,
    )
    props = {
        "title": current.title,
        "blocks": revisions.display_blocks(current),
        "version": version,
        "draftVersion": draft.version,
        "savedAt": saved_at,
        "savedBy": saved_by,
        "needsReview": draft.active and draft.base_version != version,
        "discarded": not page.pk and bool(draft.version) and not draft.active,
        "canPublish": drafts.can_publish(request.user, new=not page.pk),
        "url": page.get_absolute_url() if page.pk else "",
        "liveTitle": page.title,
        "creating": not page.pk,
        "pages": [
            {
                key: row[key]
                for key in (
                    "href",
                    "label",
                    "description",
                    "access",
                    "draft",
                    "draftTitle",
                )
                if key in row
            }
            for row in pages
        ],
        "endpoints": endpoints,
        "csrfToken": get_token(request),
        "recoveryKey": f"{_recovery_scope(request.user)}:{page.pk or draft.pk}",
    }
    if not page.pk:
        if not draft.version:
            signer = signing.Signer(salt=_recovery_scope(request.user))
            props["resume"] = reverse(
                "flatpage-new", query={"resume": signer.sign(str(draft.pk))}
            )
        can_select_groups = request.user.has_perm("pages.add_flatpagevisibility")
        props["proposal"] = {
            "path": draft.path,
            "audience": draft.audience,
            "groups": draft.group_ids if can_select_groups else [],
        }
        if can_select_groups:
            props["groups"] = list(
                Group.objects.annotate(
                    member=Exists(request.user.groups.filter(pk=OuterRef("pk")))
                )
                .order_by("name")
                .values("id", "name", "member")
            )
    return render(request, "flatpages/edit.html", {"editor": props})


@never_cache
@require_GET
def edit(request, pk=None, draft_id=None):
    _check_access(request)
    start = pk is None and draft_id is None
    if start:
        # Before the first save there is no record to reopen. An interrupted
        # request must retry the original UUID, even if it committed already.
        if "resume" in request.GET:
            signer = signing.Signer(salt=_recovery_scope(request.user))
            try:
                draft_id = UUID(signer.unsign(request.GET["resume"]))
            except signing.BadSignature, ValueError:
                raise Http404 from None
            if FlatPageDraft.objects.filter(pk=draft_id).exists():
                parent = request.GET.get("parent")
                return redirect(
                    reverse(
                        "flatpage-draft-edit",
                        args=[draft_id],
                        query={"parent": parent} if parent else None,
                    )
                )
        else:
            draft_id = uuid4()
    target = drafts.Target(page_id=pk, draft_id=draft_id)
    try:
        page, draft = target.open(request.user, start=start)
        return _editor(request, target, page, draft)
    except FlatPageDraft.DoesNotExist:
        # A link shared for review can outlive the first publication. Only
        # follow it to a page the viewer is still allowed to open.
        page = (
            accessible_flatpages(site_id=settings.SITE_ID, user=request.user)
            .filter(draft__pk=draft_id, draft__site_id=settings.SITE_ID)
            .first()
        )
        if page:
            return redirect("flatpage-edit", pk=page.pk)
        raise Http404 from None
    except FlatPage.DoesNotExist:
        raise Http404 from None
    except (ValidationError, revisions.Conflict) as exc:
        if not pk:
            raise Http404 from exc
        reason = exc.messages[0] if isinstance(exc, ValidationError) else str(exc)
        return render(
            request,
            "flatpages/unavailable.html",
            {
                "page": accessible_flatpages(
                    site_id=settings.SITE_ID, user=request.user
                ).get(pk=pk),
                "reason": reason,
                "canUseAdmin": drafts.can_publish(request.user, new=False),
            },
        )
