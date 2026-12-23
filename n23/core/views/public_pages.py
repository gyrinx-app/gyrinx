"""Share the expensive content of public N23 pages across signed-out visits."""

import json
import logging
import os
from datetime import timedelta

from django.contrib.auth.models import AnonymousUser
from django.contrib.postgres.expressions import ArraySubquery
from django.core import signing
from django.db import DatabaseError, connection, transaction
from django.db.models import Exists, OuterRef, QuerySet, Subquery
from django.db.models.functions import JSONObject
from django.http import Http404, HttpRequest
from django.template.loader import render_to_string
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.utils.safestring import mark_safe
from django.views import generic

from gyrinx.models import is_valid_uuid
from gyrinx.pages.models import PublicPageSnapshot
from gyrinx.tracker import track
from n23.core.models import Campaign, List, ListFighter
from n23.core.models.action import ListAction
from n23.core.models.battle import Battle
from n23.core.models.campaign import CampaignAction
from n23.core.models.invitation import CampaignInvitation
from n23.core.models.pack import CustomContentPack

logger = logging.getLogger(__name__)

# Edits invalidate the body sooner. Bound the age of other display data, such
# as badges and rules text, that doesn't change the owning record.
MAX_AGE = timedelta(hours=1)
RETENTION = timedelta(days=1)
REFRESH_LIMIT = 5


def _pack_versions(**relation):
    return ArraySubquery(
        CustomContentPack.objects.filter(**relation)
        .order_by("pk")
        .values(stamp=JSONObject(id="pk", modified="modified", listed="listed"))
    )


def public_lists():
    return List.objects.filter(
        public=True,
        archived=False,
        dirty=False,
        status__in=(List.LIST_BUILDING, List.CAMPAIGN_MODE),
    ).annotate(
        dependencies=JSONObject(
            rating="rating_current",
            stash="stash_current",
            credits="credits_current",
            house="content_house__name",
            campaign="campaign__modified",
            campaign_public="campaign__public",
            original="original_list__modified",
            active_clones=Exists(
                List.objects.filter(
                    original_list_id=OuterRef("pk"),
                    status=List.CAMPAIGN_MODE,
                    campaign__status=Campaign.IN_PROGRESS,
                )
            ),
            packs=_pack_versions(subscribed_lists=OuterRef("pk")),
            action=Subquery(
                ListAction.objects.filter(list_id=OuterRef("pk"))
                .order_by("-created", "-pk")
                .values("pk")[:1]
            ),
            fighters=ArraySubquery(
                ListFighter.objects.filter(list_id=OuterRef("pk"), archived=False)
                .order_by("pk")
                .values(stamp=JSONObject(id="pk", modified="modified"))
            ),
        )
    )


def public_campaigns():
    members = List.objects.filter(campaigns=OuterRef("pk"))
    invited = CampaignInvitation.objects.filter(
        campaign_id=OuterRef("pk"), status=CampaignInvitation.PENDING
    )
    return (
        Campaign.objects.filter(public=True, archived=False)
        .exclude(lists__status=List.CLONING_IN_PROGRESS)
        .annotate(
            # Membership changes and gang edits don't necessarily save the campaign.
            dependencies=JSONObject(
                packs=_pack_versions(campaigns=OuterRef("pk")),
                invitations=ArraySubquery(
                    invited.order_by("pk").values(
                        stamp=JSONObject(
                            id="pk",
                            gang="list_id",
                            modified="list__modified",
                            public="list__public",
                        )
                    )
                ),
                members=ArraySubquery(
                    members.order_by("pk").values(
                        stamp=JSONObject(
                            id="pk",
                            modified="modified",
                            name="name",
                            public="public",
                            archived="archived",
                            owner="owner__username",
                            rating="rating_current",
                            stash="stash_current",
                            credits="credits_current",
                        )
                    )
                ),
                actions=ArraySubquery(
                    CampaignAction.objects.filter(campaign_id=OuterRef("pk"))
                    .order_by("-created", "-pk")
                    .values(stamp=JSONObject(id="pk", modified="modified"))[:5]
                ),
                battles=ArraySubquery(
                    Battle.objects.filter(campaign_id=OuterRef("pk"), archived=False)
                    .order_by("-date", "-created")
                    .values(stamp=JSONObject(id="pk", modified="modified"))[:5]
                ),
            )
        )
    )


def anonymous_request(path):
    """No session, headers, query parameters or visitor cookies enter a snapshot."""
    request = HttpRequest()
    request.path = request.path_info = path
    request.method = "GET"
    request.user = AnonymousUser()
    return request


def _salt(view_name, obj):
    return json.dumps(
        [
            "n23-public",
            os.environ.get("K_REVISION"),
            view_name,
            str(obj.pk),
            obj.modified.isoformat(),
            obj.name,
            obj.status,
            obj.owner_id,
            obj.owner.username if obj.owner else None,
            obj.dependencies,
        ],
        sort_keys=True,
    )


def _read(obj, salt):
    if not obj.saved_body:
        return None
    try:
        body = signing.loads(obj.saved_body, salt=salt, max_age=MAX_AGE)
    except signing.BadSignature:
        # An edit, a deployment or invalid data requires a fresh render.
        return None
    # The signature binds the autoescaped HTML to this exact page and revision.
    return mark_safe(body)  # nosec B703 B308


class PublicDetailView(generic.DetailView):
    """Always render the layout for the current visitor, including on a hit."""

    view_name: str
    rendering_public = False
    warming = False

    public_queryset: QuerySet

    def get_live(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def can_share(self, context):
        return self.object.public and not self.object.archived

    def get(self, request, *args, **kwargs):
        pk = kwargs["id"]
        if (
            request.user.is_anonymous
            and not getattr(request, "is_impersonating", False)
            and request.method in ("GET", "HEAD")
            and not request.META.get("QUERY_STRING")
            and "Authorization" not in request.headers
            and not request.headers.get("HX-Request")
            and is_valid_uuid(str(pk))
            and request.path == reverse(self.view_name, args=[pk])
        ):
            try:
                context = self.public_context(pk)
            except DatabaseError:
                logger.exception("Anonymous %s cache unavailable", self.view_name)
            else:
                if context is not None:
                    self.object = context["object"]
                    response = self.render_to_response(context)
                    # Only the inner HTML is shared. Session state, messages and
                    # theme are still part of the HTTP response.
                    patch_cache_control(response, private=True, no_cache=True)
                    return response
        return self.get_live(request, *args, **kwargs)

    @classmethod
    def _snapshots(cls, pk):
        return PublicPageSnapshot.objects.filter(
            view_name=cls.view_name,
            object_id=pk,
            modified__gte=timezone.now() - MAX_AGE,
        )

    @classmethod
    def _lookup(cls, pk):
        # Eligibility, revision and body all come from one database snapshot.
        return (
            cls.public_queryset.filter(pk=pk)
            .select_related("owner")
            .annotate(saved_body=Subquery(cls._snapshots(pk).values("signed_html")))
            .first()
        )

    @classmethod
    def public_context(cls, pk, *, warming=False):
        obj = cls._lookup(pk)
        if obj is None:
            return None
        salt = _salt(cls.view_name, obj)
        body = _read(obj, salt)
        if body is None:
            # On a concurrent miss only one worker renders. Take a per-page
            # advisory lock, never a lock on a player's gang or campaign.
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_xact_lock(hashtext(%s), hashtext(%s))",
                        [f"public-page:{cls.view_name}", str(pk)],
                    )
                # Check the unique cache key first. Only a competing fill
                # needs a second read of the page and its relationships.
                saved = cls._snapshots(pk).values_list("signed_html", flat=True).first()
                if saved and saved != obj.saved_body:
                    obj = cls._lookup(pk)
                    if obj is None:
                        return None
                    salt = _salt(cls.view_name, obj)
                    body = _read(obj, salt)
                if body is None:
                    # These bodies use date-only fields and relative times.
                    # Keep visitor-local clock times in the per-request layout.
                    with timezone.override(None):
                        return cls._build(obj, salt, warming)
        track("public_page_cache", view=cls.view_name, result="hit")
        return {"object": obj, cls.context_object_name: obj, "public_body": body}

    @classmethod
    def _build(cls, obj, salt, warming):
        pk = str(obj.pk)
        guest = anonymous_request(reverse(cls.view_name, args=[pk]))
        view = cls(rendering_public=True, warming=warming)
        view.setup(guest, id=pk)
        try:
            response = view.get_live(guest, id=pk)
        except Http404:
            # Removed, archived or marked dirty while the page was loading.
            return None
        if not isinstance(response, TemplateResponse) or response.status_code != 200:
            return None
        context = response.context_data
        if not view.can_share(context):
            return None
        body = render_to_string(f"{view.template_name}#detail", context, request=guest)
        if guest.META.get("CSRF_COOKIE_NEEDS_UPDATE") or "csrfmiddlewaretoken" in body:
            return None

        PublicPageSnapshot.objects.bulk_create(
            [
                PublicPageSnapshot(
                    view_name=cls.view_name,
                    object_id=obj.pk,
                    signed_html=signing.dumps(str(body), salt=salt, compress=True),
                )
            ],
            unique_fields=["view_name", "object_id"],
            update_conflicts=True,
            update_fields=["signed_html", "modified"],
        )
        track(
            "public_page_cache",
            view=cls.view_name,
            result="refresh" if warming else "fill",
        )
        context["public_body"] = body
        return context


def refresh_snapshots(view):
    """Refresh recently requested public pages after edits settle."""
    now = timezone.now()
    pages = PublicPageSnapshot.objects.filter(view_name=view.view_name)
    public = view.public_queryset.filter(pk=OuterRef("object_id"))
    # Expire the original fill too, so background work alone can't renew a
    # page indefinitely. A guest can start another day of refreshes.
    obsolete = (
        pages.exclude(Exists(public), created__gte=now - RETENTION)
        .order_by("modified")
        .values("pk")[:100]
    )
    pages.filter(pk__in=obsolete).delete()

    # Give edits two minutes to settle before selecting a page for refresh.
    changed = public.filter(
        modified__gt=OuterRef("modified"), modified__lt=now - timedelta(minutes=2)
    )
    recent = (
        pages.filter(Exists(changed), created__gte=now - RETENTION)
        .order_by("-modified")
        .values_list("pk", "object_id", "modified")[:REFRESH_LIMIT]
    )
    for row_id, pk, modified in recent:
        try:
            if view.public_context(pk, warming=True) is not None:
                continue
        except DatabaseError:
            raise
        except Exception:
            # One malformed card must not prevent the rest of the batch
            # or the next view's cleanup from running.
            logger.exception("Failed to refresh public %s %s", view.view_name, pk)
        # A skipped page can rejoin after a live visit. Never remove an
        # entry replaced by a concurrent request.
        pages.filter(pk=row_id, modified=modified).delete()
