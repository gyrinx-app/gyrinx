from collections.abc import Callable
from dataclasses import asdict, dataclass
from urllib.parse import urlencode, urlsplit

from django.contrib.auth import get_user_model
from django.contrib.humanize.templatetags.humanize import naturaltime
from django.core.paginator import Paginator
from django.db.models import Case, Q, QuerySet, When
from django.db.models.functions import Lower
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.vary import vary_on_headers

from gyrinx.accounts.models import ProfilePin, UserProfile
from gyrinx.accounts.profile_settings import settings_props
from gyrinx.accounts.validators import social_link_href
from gyrinx.analytics.models import EventVerb, log_event
from gyrinx.analytics.nouns import PlatformNoun
from gyrinx.colours import GANG_COLOURS
from gyrinx.editions import EDITIONS, N23
from gyrinx.impersonation import can_impersonate_target, note_page_subject
from gyrinx.site.templatetags.badge_tags import badge_for, badge_image_url


@dataclass(frozen=True)
class ProfileSection:
    """Only records this viewer may see, before search and pagination."""

    title: str
    records: QuerySet
    row: Callable
    empty: str
    add_href: str = ""
    kind: str = ""
    search_fields: tuple[str, ...] = ()

    @property
    def key(self):
        return slugify(self.title)

    def matching(self, query, sort, pinned):
        records = self.records
        if query:
            condition = Q(name__icontains=query)
            for field in self.search_fields:
                condition |= Q(**{f"{field}__icontains": query})
            records = records.filter(condition)
        order = []
        if pinned:
            order.append(Case(When(pk__in=pinned, then=0), default=1))
        if self.kind == "gang" and sort != "name":
            order.append("-modified" if sort == "modified" else "-profile_wealth")
        return records.order_by(*order, Lower("name"), "pk")


@dataclass(frozen=True)
class ProfileAction:
    label: str
    href: str


@dataclass(frozen=True)
class ProfileSource:
    edition: str
    sections: Callable
    actions: Callable = lambda person, request: ()


_sources: dict[str, ProfileSource] = {}


def register_profile_source(source: ProfileSource):
    _sources[source.edition] = source


def profile_person(username):
    people = (
        get_user_model()
        .objects.filter(is_active=True)
        .select_related("profile")
        .prefetch_related("badge_grants")
    )
    exact = people.filter(username=username).first()
    if exact is not None:
        return exact
    matches = list(people.filter(username__iexact=username)[:2])
    if len(matches) == 1:
        return matches[0]
    raise Http404("No unambiguous active username matches.")


def profile_href(person, tab=None):
    href = reverse("user-profile", args=[person.username])
    if tab in EDITIONS:
        href += "?" + urlencode({"tab": tab})
    return href


def profile_redirect(request, person, default_tab=None):
    tab = request.GET.get("tab")
    return redirect(profile_href(person, tab if tab in EDITIONS else default_tab))


def social_contacts(profile):
    links = [
        {
            "text": urlsplit(v).hostname or v.removeprefix("mailto:"),
            "href": social_link_href(v),
        }
        for v in profile.social_links
        if v
    ]
    if profile.instagram_handle:
        links.append(
            {
                "text": "@" + profile.instagram_handle,
                "href": "https://www.instagram.com/" + profile.instagram_handle + "/",
            }
        )
    if profile.discord_handle or profile.discord_user_id:
        links.append(
            {
                "text": "Discord: @" + profile.discord_handle
                if profile.discord_handle
                else "Discord",
                "href": "https://discord.com/users/" + profile.discord_user_id
                if profile.discord_user_id
                else "",
            }
        )
    return links


def profile_listing(request, person, tab, own):
    groups = {
        edition: source.sections(person, request)
        for edition, source in _sources.items()
    }
    counts = {
        (ed, section.key): section.records.count()
        for ed, sections in groups.items()
        for section in sections
    }
    sections = groups[tab]
    category = request.GET.get("category", "")
    if tab == "n23" and category in ("public-gangs", "unlisted"):
        category = "lists"
    active = next((s for s in sections if s.key == category), None)
    if active is None:
        active = next((s for s in sections if counts[tab, s.key]), sections[0])
    query = request.GET.get("q", "").strip()[:200].replace("\x00", "")
    sort = request.GET.get("sort", "name")
    if active.kind != "gang" or sort not in ("name", "modified", "wealth"):
        sort = "name"
    prefix = active.kind + ":"
    pinned = (
        {
            key.removeprefix(prefix)
            for key in ProfilePin.objects.filter(
                profile__user=person, edition=tab, record_key__startswith=prefix
            ).values_list("record_key", flat=True)
        }
        if active.kind
        else set()
    )
    page = Paginator(active.matching(query, sort, pinned), 7).get_page(
        request.GET.get("page")
    )
    rows = []
    for item in page:
        row = active.row(item)
        rows.append(
            {
                **row,
                "id": str(item.pk),
                "name": item.name,
                "pinned": str(item.pk) in pinned,
                "pinKey": prefix + str(item.pk) if own and active.kind else "",
            }
        )
    state = {"tab": tab, "category": active.key, "sort": sort, "q": query}
    base = profile_href(person)

    def href(**changes):
        return base + "?" + urlencode({**state, **changes})

    return {
        "base": base,
        "state": state,
        "groups": [
            {
                "edition": ed.upper(),
                "items": [
                    {
                        "label": s.title,
                        "count": counts[ed, s.key],
                        "current": ed == tab and s.key == active.key,
                        "href": base + "?" + urlencode({"tab": ed, "category": s.key}),
                    }
                    for s in groups[ed]
                ],
            }
            for ed in ("n23", "n26")
        ],
        "title": active.title,
        "empty": active.empty,
        "newHref": active.add_href,
        "gang": active.kind == "gang",
        "total": counts[tab, active.key],
        "matches": page.paginator.count,
        "rows": rows,
        "sorts": [
            {"label": label, "href": href(sort=value), "current": sort == value}
            for value, label in (
                ("name", "Name"),
                ("modified", "Last modified"),
                ("wealth", "Wealth"),
            )
        ],
        "pages": {
            "previous": href(page=page.previous_page_number())
            if page.has_previous()
            else "",
            "next": href(page=page.next_page_number()) if page.has_next() else "",
            "label": f"Page {page.number} of {page.paginator.num_pages}",
            "numbers": [
                {"elided": True}
                if n == page.paginator.ELLIPSIS
                else {
                    "elided": False,
                    "label": n,
                    "href": href(page=n),
                    "current": n == page.number,
                }
                for n in page.paginator.get_elided_page_range(
                    page.number, on_each_side=1, on_ends=1
                )
            ],
        }
        if page.paginator.num_pages > 1
        else None,
        "pinUrl": reverse("profile-pin", args=[person.username])
        + "?"
        + urlencode(state)
        if own
        else "",
    }


@vary_on_headers("Accept")
def user_profile(request, username):
    person = profile_person(username)
    tab = request.GET.get("tab")
    if tab not in EDITIONS:
        tab = getattr(request, "edition", N23)
    own = request.user.is_authenticated and request.user.pk == person.pk
    if request.headers.get("Accept") == "application/json":
        return JsonResponse(profile_listing(request, person, tab, own))
    actions = tuple(
        action
        for source in _sources.values()
        for action in source.actions(person, request)
    )
    note_page_subject(request, person)
    may_impersonate = not getattr(
        request, "is_impersonating", False
    ) and can_impersonate_target(request.user, person)
    if request.user.is_authenticated:
        log_event(
            user=request.user,
            noun=PlatformNoun.USER,
            verb=EventVerb.VIEW,
            object=person,
            request=request,
            viewed_user_id=str(person.pk),
            viewed_username=person.username,
            profile_tab=tab,
        )

    try:
        profile = person.profile
    except UserProfile.DoesNotExist:
        profile = UserProfile(user=person)
    badge = badge_for(person)
    props = {
        "name": person.username,
        "joined": naturaltime(person.date_joined),
        "staff": person.is_staff,
        "badge": badge_image_url(badge),
        "badgeLabel": badge.description if badge else "",
        "bio": profile.bio,
        "location": profile.location,
        "picture": profile.picture.url if profile.picture else "",
        "contacts": social_contacts(profile),
        "settings": settings_props(request, person, profile),
        "shareUrl": profile_href(person, tab),
        "actions": [asdict(a) for a in actions],
        "impersonate": reverse("core:impersonate-start", args=[person.pk])
        if may_impersonate
        else "",
        "next": request.get_full_path(),
        "csrfToken": get_token(request) if own or may_impersonate else "",
        "listing": profile_listing(request, person, tab, own),
    }
    return render(
        request,
        "platform/user_profile.html",
        {
            "person": person,
            "profile": props,
            "profile_colour": profile.colour if profile.colour in GANG_COLOURS else "",
        },
    )


def user_profile_compat(request, slug_or_id):
    return user_profile(request, slug_or_id)
