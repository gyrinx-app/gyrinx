"""Signed-out detail pages reuse only the public body of a canonical request."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Barrier
from unittest.mock import patch

import pytest
from django.db import DatabaseError, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from gyrinx.pages.models import PublicPageSnapshot
from n23.content.models import (
    ContentEquipmentCategory,
    ContentEquipmentCategoryFighterRestriction,
    ContentFighterEquipmentCategoryLimit,
    ContentFighterEquipmentListItem,
    ContentWeaponTrait,
)
from n23.core.models import List
from n23.core.models.battle import Battle
from n23.core.models.campaign import (
    Campaign,
    CampaignAction,
    CampaignListResource,
    CampaignResourceType,
)
from n23.core.models.invitation import CampaignInvitation
from n23.core.models.list import ListFighterEquipmentAssignment
from n23.core.models.pack import CustomContentPack
from n23.core.tasks import refresh_public_pages
from n23.core.views import public_pages
from n23.core.views.campaign.views import CampaignDetailView
from n23.core.views.list.views import ListDetailView
from n23.core.views.public_pages import MAX_AGE, RETENTION
from n23.models import FighterCategoryChoices

pytestmark = pytest.mark.django_db


@pytest.fixture(params=["list", "campaign"])
def page(request, make_list, make_list_fighter, make_campaign):
    gang = make_list("Ash hounds")
    make_list_fighter(
        gang, "Pip", notes="Public card notes", private_notes="Owner only notes"
    )
    if request.param == "list":
        obj = gang
    else:
        obj = make_campaign("Dome seven")
        obj.lists.add(gang)
    return obj, reverse(f"core:{request.param}", args=[obj.pk])


def test_repeated_visit_reuses_full_content_with_a_fresh_shell(page):
    obj, url = page
    first = Client().get(url)
    assert first.status_code == 200
    visitor = Client()
    visitor.cookies["theme_active"] = "dark"
    with CaptureQueriesContext(connection) as queries:
        second = visitor.get(url)
    assert second.status_code == 200
    assert b'data-bs-theme="dark"' in second.content
    for response in (first, second):
        assert obj.name.encode() in response.content
        assert b"Ash hounds" in response.content
        assert b"Owner only notes" not in response.content
        assert b"csrfmiddlewaretoken" not in response.content
        if isinstance(obj, List):
            assert b"Pip" in response.content
            assert b"Public card notes" in response.content
            assert b'<tr class="table-nowrap">' in response.content
    assert len(queries) <= 5
    assert all(q["sql"].lstrip().startswith("SELECT") for q in queries.captured_queries)
    assert "Cookie" in second.get("Vary", "")
    assert "public" not in second.get("Cache-Control", "")
    assert PublicPageSnapshot.objects.count() == 1


def assert_bypassed(queries):
    table = PublicPageSnapshot._meta.db_table
    assert all(table not in q["sql"] for q in queries.captured_queries)


@pytest.mark.parametrize("owner", [True, False])
def test_signed_in_requests_never_read_or_populate_the_cache(page, make_user, owner):
    obj, url = page
    reader = Client()
    reader.force_login(obj.owner if owner else make_user("other", "pass"))

    def visit():
        with CaptureQueriesContext(connection) as queries:
            response = reader.get(url)
        assert response.status_code == 200
        assert_bypassed(queries)
        assert b"csrfmiddlewaretoken" in response.content
        if isinstance(obj, List):
            assert (b"Owner only notes" in response.content) == owner
            assert all(
                f.card_data is None for f in response.context["fighters_with_groups"]
            )
        else:
            assert response.context["is_admin"] == owner

    visit()
    assert not PublicPageSnapshot.objects.exists()
    guest = Client().get(url)
    assert PublicPageSnapshot.objects.count() == 1
    visit()
    assert Client().get(url).content == guest.content
    assert b"Owner only notes" not in guest.content


def test_canonical_body_matches_live_detail_and_query_variants_bypass(page):
    obj, url = page
    visitor = Client()
    with CaptureQueriesContext(connection) as queries:
        live = visitor.get(url, HTTP_HX_REQUEST="true")
        visitor.get(url, HTTP_AUTHORIZATION="Bearer ignored")
        if isinstance(obj, List):
            fighter = obj.listfighter_set.get()
            override = f"set_{fighter.id}=default"
            assert override.encode() in visitor.get(f"{url}?{override}").content
        else:
            visitor.get(f"{url}?group=0&sort=name")
    assert_bypassed(queries)
    assert not PublicPageSnapshot.objects.exists()
    assert Client().get(url).content.split() == live.content.split()
    assert Client().get(url).content.split() == live.content.split()


def test_guest_timezone_cookie_and_geoip_share_the_same_body(page, user):
    obj, url = page
    if isinstance(obj, Campaign):
        CampaignAction.objects.create(
            campaign=obj, user=user, owner=user, description="Captured the bridge"
        )
        Battle.objects.create(
            campaign=obj, owner=user, mission="Hold the line", date=date(2026, 1, 2)
        )
    first = Client()
    first.cookies["gyrinx_tz"] = "Pacific/Auckland"
    live = first.get(url, HTTP_HX_REQUEST="true")
    if isinstance(obj, Campaign):
        assert b"Jan 02, 2026" in live.content and b"ago" in live.content
    assert first.get(url).content.split() == live.content.split()
    assert PublicPageSnapshot.objects.count() == 1
    second = Client()
    other = second.get(
        url, HTTP_X_TIMEZONE="America/Los_Angeles", HTTP_HX_REQUEST="true"
    )
    with CaptureQueriesContext(connection) as queries:
        warm = second.get(url, HTTP_X_TIMEZONE="America/Los_Angeles")
    assert warm.content.split() == other.content.split()
    assert len(queries) <= 5


def test_guest_cache_tracks_campaign_clone_status(make_list, campaign):
    original = make_list("Original")
    make_list(
        "Clone", original_list=original, campaign=campaign, status=List.CAMPAIGN_MODE
    )
    url = reverse("core:list", args=[original.pk])
    assert b"Active in Campaigns" in Client().get(url).content
    Campaign.objects.filter(pk=campaign.pk).update(status=Campaign.POST_CAMPAIGN)
    assert b"Active in Campaigns" not in Client().get(url).content


def test_warmer_skips_missing_resources_and_guest_sees_repaired_amount(
    campaign, make_list, user
):
    gang = make_list("The watch")
    campaign.lists.add(gang)
    resource_type = CampaignResourceType.objects.create(
        campaign=campaign, name="Rations", default_amount=357, owner=user
    )
    resources = CampaignListResource.objects.filter(
        campaign=campaign, resource_type=resource_type, list=gang
    )
    resources.delete()
    assert CampaignDetailView.public_context(campaign.pk, warming=True) is None
    assert not resources.exists()
    assert not PublicPageSnapshot.objects.exists()
    url = reverse("core:campaign", args=[campaign.pk])
    repaired = Client().get(url)
    assert resources.get().amount == 357
    assert repaired.context["resource_lookup"][gang.pk][resource_type.pk].amount == 357
    assert b"357" in Client().get(url).content


def test_broken_render_does_not_prevent_other_refreshes_or_cleanup(
    make_list, make_campaign, caplog
):
    broken = make_list("Broken")
    ready = make_list("Ready")
    obsolete = make_campaign("Obsolete")
    for obj, route in ((broken, "list"), (ready, "list"), (obsolete, "campaign")):
        Client().get(reverse(f"core:{route}", args=[obj.pk]))
    before = timezone.now() - timedelta(minutes=10)
    PublicPageSnapshot.objects.update(modified=before)
    Campaign.objects.filter(pk=obsolete.pk).update(archived=True)
    List.objects.filter(pk__in=[broken.pk, ready.pk]).update(
        modified=before + timedelta(minutes=1)
    )
    build = ListDetailView._build

    def render(obj, *args):
        if obj.pk == broken.pk:
            raise ValueError("Broken card")
        return build(obj, *args)

    with patch.object(ListDetailView, "_build", side_effect=DatabaseError):
        with pytest.raises(DatabaseError):
            refresh_public_pages.func()
    with patch.object(ListDetailView, "_build", side_effect=render):
        refresh_public_pages.func()
    assert "Broken card" in caplog.text
    assert PublicPageSnapshot.objects.get(object_id=ready.pk).modified > before
    assert not PublicPageSnapshot.objects.filter(object_id=obsolete.pk).exists()
    assert not PublicPageSnapshot.objects.filter(object_id=broken.pk).exists()


@pytest.mark.parametrize("flag", ["public", "archived"])
def test_withdrawn_pages_never_reuse_or_replace_a_public_body(page, flag):
    obj, url = page
    Client().get(url)
    before = PublicPageSnapshot.objects.get()
    # These flags affect listing, while direct links still have a live view.
    type(obj).objects.filter(pk=obj.pk).update(
        name="Current name", **{flag: flag == "archived"}
    )
    response = Client().get(url)
    assert response.status_code == 200
    assert b"Current name" in response.content
    assert PublicPageSnapshot.objects.get().signed_html == before.signed_html


def test_cannot_replay_a_different_page_or_tampered_body(page, make_list):
    obj, url = page
    other = make_list("Wrong page")
    Client().get(reverse("core:list", args=[other.pk]))
    source = PublicPageSnapshot.objects.get()
    Client().get(url)
    dest = PublicPageSnapshot.objects.filter(object_id=obj.pk)
    for wrong in (source.signed_html, "<em>Wrong page</em>"):
        dest.update(signed_html=wrong)
        response = Client().get(url)
        assert obj.name.encode() in response.content
        assert b"Wrong page" not in response.content
        assert dest.get().signed_html != wrong


def test_expired_or_previous_deployment_body_is_refreshed(page, monkeypatch):
    _, url = page
    Client().get(url)
    old = timezone.now() - MAX_AGE - timedelta(seconds=1)
    PublicPageSnapshot.objects.update(modified=old)
    Client().get(url)
    refreshed = PublicPageSnapshot.objects.get()
    assert refreshed.modified > old
    monkeypatch.setenv("K_REVISION", "new-revision")
    Client().get(url)
    assert PublicPageSnapshot.objects.get().signed_html != refreshed.signed_html


def test_fighter_edits_and_more_members_do_not_increase_warm_queries(
    page, make_list, make_list_fighter
):
    obj, url = page
    Client().get(url)
    with CaptureQueriesContext(connection) as before:
        Client().get(url)
    if isinstance(obj, List):
        fighter = obj.listfighter_set.get()
        fighter.notes = "Revised tactics"
        fighter.save()
        for n in range(5):
            make_list_fighter(obj, f"New member {n}")
    else:
        obj.lists.remove(obj.lists.get())
        for n in range(5):
            obj.lists.add(make_list(f"New member {n}"))
    rebuilt = Client().get(url)
    with CaptureQueriesContext(connection) as after:
        warm = Client().get(url)
    for response in (rebuilt, warm):
        assert b"New member 4" in response.content
        if isinstance(obj, List):
            assert b"Revised tactics" in response.content
            assert b"Public card notes" not in response.content
        else:
            assert b"Ash hounds" not in response.content
    assert len(before) == len(after) <= 5


def test_no_snapshot_for_dirty_gang_or_cloning_member(make_list, make_campaign):
    gang = make_list("New gang")
    List.objects.filter(pk=gang.pk).update(dirty=True)
    url = reverse("core:list", args=[gang.pk])
    assert Client().get(url).status_code == 200
    assert not PublicPageSnapshot.objects.exists()
    campaign = make_campaign("Campaign starting")
    campaign.lists.add(gang)
    List.objects.filter(pk=gang.pk).update(
        status=List.CLONING_IN_PROGRESS, campaign=campaign
    )
    assert Client().get(url).status_code == 302
    assert (
        Client()
        .get(reverse("core:campaign", args=[campaign.pk]))
        .context["has_cloning_lists"]
    )
    assert not PublicPageSnapshot.objects.exists()


def test_refresh_only_after_an_edit_settles_and_only_for_visited_pages(page, make_list):
    obj, url = page
    make_list("No guest visits")
    Client().get(url)
    cached = PublicPageSnapshot.objects.get()
    edited = timezone.now() - timedelta(minutes=5)
    PublicPageSnapshot.objects.update(modified=edited - timedelta(minutes=1))
    rows = type(obj).objects.filter(pk=obj.pk)
    rows.update(name="New title", modified=timezone.now())
    refresh_public_pages.func()
    assert PublicPageSnapshot.objects.get().signed_html == cached.signed_html
    rows.update(modified=edited)
    refresh_public_pages.func()
    updated = PublicPageSnapshot.objects.get()
    assert updated.signed_html != cached.signed_html
    refresh_public_pages.func()
    assert PublicPageSnapshot.objects.get().modified == updated.modified
    with CaptureQueriesContext(connection) as queries:
        response = Client().get(url)
    assert len(queries) <= 5
    assert b"New title" in response.content


def test_refresh_prunes_old_and_withdrawn_bodies(page):
    obj, url = page
    Client().get(url)
    PublicPageSnapshot.objects.update(created=timezone.now() - RETENTION)
    refresh_public_pages.func()
    assert not PublicPageSnapshot.objects.exists()
    Client().get(url)
    type(obj).objects.filter(pk=obj.pk).update(public=False)
    refresh_public_pages.func()
    assert not PublicPageSnapshot.objects.exists()


def test_refresh_bounded_and_skips_dirty_gangs(monkeypatch, make_list):
    monkeypatch.setattr(public_pages, "REFRESH_LIMIT", 1)
    dirty = make_list("Pending costs")
    for obj in (dirty, make_list("First"), make_list("Second")):
        Client().get(reverse("core:list", args=[obj.pk]))
    before = timezone.now() - timedelta(minutes=10)
    PublicPageSnapshot.objects.update(modified=before)
    List.objects.filter(pk=dirty.pk).update(dirty=True)
    List.objects.update(modified=before + timedelta(minutes=1))
    refresh_public_pages.func()
    assert PublicPageSnapshot.objects.filter(modified__gt=before).count() == 1
    assert PublicPageSnapshot.objects.filter(modified=before).count() == 1
    dirty.refresh_from_db()
    assert dirty.dirty


def test_cache_failure_leaves_live_page_available(page):
    obj, url = page
    with patch.object(
        PublicPageSnapshot.objects, "bulk_create", side_effect=DatabaseError
    ):
        response = Client().get(url)
    assert response.status_code == 200
    assert obj.name.encode() in response.content
    assert not PublicPageSnapshot.objects.exists()


def test_campaign_hides_withdrawn_pack_link_and_invitation(
    make_list, make_campaign, user
):
    campaign = make_campaign("The glassworks")
    pack = CustomContentPack.objects.create(
        name="Special rules", listed=True, owner=user
    )
    campaign.packs.add(pack)
    invitation = CampaignInvitation.objects.create(
        campaign=campaign, list=make_list("Pending crew"), owner=user
    )
    url = reverse("core:campaign", args=[campaign.pk])
    link = reverse("core:pack", args=[pack.pk]).encode()
    before = Client().get(url)
    assert link in before.content
    assert b"Pending crew" in before.content
    CustomContentPack.objects.filter(pk=pack.pk).update(listed=False)
    assert link not in Client().get(url).content
    invitation.delete()
    assert b"Pending crew" not in Client().get(url).content


@pytest.mark.parametrize("view", ["core:list", "core:list-about", "core:list-notes"])
def test_first_visit_batches_weapon_traits_and_categories(
    view, make_list, make_list_fighter, make_equipment, make_weapon_profile
):
    gang = make_list("Iron workers")
    trait = ContentWeaponTrait.objects.create(name="Searing")
    for index in range(5):
        fighter = make_list_fighter(gang, f"Crew {index}")
        gun = make_equipment(f"Lasgun {index}", cost="20", category="Basic Weapons")
        make_weapon_profile(gun, name="", cost=0).traits.add(trait)
        armour = make_equipment(f"Vest {index}", cost="10", category="Armour")
        for gear in (gun, armour):
            ListFighterEquipmentAssignment.objects.create(
                list_fighter=fighter, content_equipment=gear
            )
    url = reverse(view, args=[gang.pk])
    with CaptureQueriesContext(connection) as queries:
        cold = Client().get(url)
    assert cold.status_code == 200
    if view != "core:list":
        assert_bypassed(queries)
    assert cold.content.count(b"Searing") >= 5
    assert cold.content.count(b"Vest") >= 5
    # One category query for house restrictions and one for the assigned gear.
    for table, limit in (
        ("content_contentweapontrait", 1),
        ("content_contentequipmentcategory", 2),
    ):
        matching = [
            q["sql"] for q in queries.captured_queries if f'FROM "{table}"' in q["sql"]
        ]
        assert 1 <= len(matching) <= limit, matching
    with patch("n23.core.views.list.views._prepare_public_cards"):
        unbatched = Client().get(url, HTTP_HX_REQUEST="true")
    assert cold.content.split() == unbatched.content.split()


@pytest.fixture
def restricted_harness(make_equipment, content_fighter):
    category = ContentEquipmentCategory.objects.create(
        name="Harnesses", group="Gear", visible_only_if_in_equipment_list=True
    )
    ContentEquipmentCategoryFighterRestriction.objects.create(
        equipment_category=category, fighter_category=content_fighter.category
    )
    harness = make_equipment("Harness", cost="5", category=category)
    ContentFighterEquipmentListItem.objects.create(
        fighter=content_fighter, equipment=harness
    )
    ContentFighterEquipmentCategoryLimit.objects.create(
        fighter=content_fighter, equipment_category=category, limit=2
    )
    return harness


def test_first_visit_shares_stat_and_gear_queries_across_fighters(
    make_list, make_list_fighter, make_equipment, content_fighter, restricted_harness
):
    house_gear = make_equipment("Scanner", cost="10", category="Survey gear")
    house_gear.category.restricted_to.add(content_fighter.house)
    house_gear.category.visible_only_if_in_equipment_list = True
    house_gear.category.save()
    ContentFighterEquipmentListItem.objects.create(
        fighter=content_fighter, equipment=house_gear
    )
    vest = make_equipment("Mesh vest", cost="15", category="Armour")

    def first_visit(size):
        gang = make_list(f"Crew of {size}")
        for index in range(size):
            fighter = make_list_fighter(gang, f"Digger {index}")
            ListFighterEquipmentAssignment.objects.create(
                list_fighter=fighter, content_equipment=vest
            )
        url = gang.get_absolute_url()
        with CaptureQueriesContext(connection) as queries:
            cold = Client().get(url)
        counts = {
            table: sum(f'FROM "{table}"' in q["sql"] for q in queries)
            for table in (
                "content_contentstat",
                "content_contentfighter",
                "content_contentequipmentcategory",
                "content_contentequipmentcategoryfighterrestriction",
                "content_contentfighterequipmentlistitem",
                "content_contentfighterequipmentcategorylimit",
                "core_listattributeassignment",
            )
        }
        assert PublicPageSnapshot.objects.filter(object_id=gang.pk).exists()
        for text in (
            b"Mesh vest",
            b"Survey gear",
            restricted_harness.category.name.encode(),
            b"(0/2)",
        ):
            assert cold.content.count(text) >= size
        assert (
            cold.content.split()
            == Client().get(url, HTTP_HX_REQUEST="true").content.split()
        )
        return counts

    one = first_visit(1)
    assert one["core_listattributeassignment"] == 1
    assert one["content_contentstat"] == 1
    assert one["content_contentfighter"] == 0
    assert first_visit(6) == one


@pytest.mark.parametrize(
    "profile", ["legacy_content_fighter", "promoted_content_fighter"]
)
def test_public_cards_keep_each_fighters_equipment_lists_separate(
    profile,
    make_list,
    make_list_fighter,
    make_content_fighter,
    content_fighter,
    make_equipment,
    restricted_harness,
):
    gang = make_list("Survey crew")
    specialist = make_content_fighter(
        "Engineer", FighterCategoryChoices.SPECIALIST, gang.content_house, 90
    )
    make_list_fighter(gang, "Digger")
    make_list_fighter(gang, "Surveyor", **{profile: specialist})
    for label, source in (("Drills", content_fighter), ("Lenses", specialist)):
        category = ContentEquipmentCategory.objects.create(
            name=label, group="Gear", visible_only_if_in_equipment_list=True
        )
        category.restricted_to.add(gang.content_house)
        ContentFighterEquipmentListItem.objects.create(
            fighter=source,
            equipment=make_equipment(f"Spare {label}", category=category, cost="5"),
        )
    url = gang.get_absolute_url()
    cold = Client().get(url)
    assert PublicPageSnapshot.objects.filter(
        view_name="core:list", object_id=gang.pk
    ).exists()
    assert cold.content.count(b"Drills") == 2
    assert cold.content.count(b"Lenses") == 1
    assert cold.content.count(restricted_harness.category.name.encode()) == 1
    assert cold.content.count(b"(0/2)") == 1
    assert (
        cold.content.split()
        == Client().get(url, HTTP_HX_REQUEST="true").content.split()
    )


@pytest.mark.django_db(transaction=True)
def test_concurrent_misses_only_render_once(make_list):
    gang = make_list("Crossing paths")
    url = reverse("core:list", args=[gang.pk])
    first_read = Barrier(2, timeout=10)
    lookup = ListDetailView._lookup

    def simultaneous_miss(pk):
        obj = lookup(pk)
        if not connection.in_atomic_block:
            first_read.wait()
        return obj

    def visit():
        try:
            return Client().get(url).content
        finally:
            connection.close()

    with (
        patch.object(ListDetailView, "_lookup", side_effect=simultaneous_miss),
        patch.object(ListDetailView, "_build", wraps=ListDetailView._build) as build,
        ThreadPoolExecutor(max_workers=2) as workers,
    ):
        requests = [workers.submit(visit) for _ in range(2)]
        results = [request.result(timeout=20) for request in requests]
    assert results[0] == results[1]
    assert b"Crossing paths" in results[0]
    assert build.call_count == 1
    assert PublicPageSnapshot.objects.count() == 1
