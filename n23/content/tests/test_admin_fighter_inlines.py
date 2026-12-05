"""Tests for the ContentFighter admin change page inlines.

House overrides, equipment-list rows and default assignments used to be
commented out: each row rendered a ``<select>`` of every house, equipment
item or weapon profile. These tests pin the restored inlines to a query
count that does not grow with the number of rows or with the size of the
unlinked catalogue.
"""

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.test import Client, RequestFactory
from django.urls import reverse

from gyrinx.query import capture_queries
from n23.content.admin import (
    ContentFighterAdmin,
    ContentFighterEquipmentInline,
)
from n23.content.models import (
    ContentEquipmentCategory,
    ContentFighter,
    ContentFighterDefaultAssignment,
    ContentFighterEquipmentListItem,
    ContentFighterHouseOverride,
    ContentHouse,
)

User = get_user_model()


@pytest.fixture
def admin_user(db):
    return User.objects.create_superuser(
        username="admin", email="admin@test.com", password="testpass"
    )


@pytest.fixture
def gear_category(db):
    return ContentEquipmentCategory.objects.create(name="Inline Gear", group="Gear")


def _render_change_page(admin_user, fighter):
    request = RequestFactory().get(
        f"/admin/content/contentfighter/{fighter.pk}/change/"
    )
    request.user = admin_user
    admin = ContentFighterAdmin(ContentFighter, AdminSite())
    response = admin.change_view(request, str(fighter.pk))
    if hasattr(response, "render"):
        response.render()
    return response


def _add_house_override(fighter, name, cost):
    house = ContentHouse.objects.create(name=name)
    return ContentFighterHouseOverride.objects.create(
        fighter=fighter, house=house, cost=cost
    )


def _add_equipment_row(fighter, category, name):
    from n23.content.models import ContentEquipment, ContentWeaponProfile

    equipment = ContentEquipment.objects.create(name=name, category=category, cost="10")
    profile = ContentWeaponProfile.objects.create(
        equipment=equipment, name="Hotshot", cost=5
    )
    item = ContentFighterEquipmentListItem.objects.create(
        fighter=fighter, equipment=equipment, weapon_profile=profile, cost=10
    )
    return equipment, profile, item


def _add_default_assignment(fighter, category, name):
    from n23.content.models import (
        ContentEquipment,
        ContentWeaponAccessory,
        ContentWeaponProfile,
    )

    equipment = ContentEquipment.objects.create(name=name, category=category, cost="10")
    profile = ContentWeaponProfile.objects.create(
        equipment=equipment, name="Default Hotshot", cost=5
    )
    accessory = ContentWeaponAccessory.objects.create(name=f"{name} sight")
    assignment = ContentFighterDefaultAssignment.objects.create(
        fighter=fighter, equipment=equipment, cost=10
    )
    assignment.weapon_profiles_field.add(profile)
    assignment.weapon_accessories_field.add(accessory)
    return equipment, assignment


def _add_unlinked_catalogue(category, count, prefix):
    """Equipment, profiles, houses and accessories that no fighter row points at."""
    from n23.content.models import (
        ContentEquipment,
        ContentWeaponAccessory,
        ContentWeaponProfile,
    )

    created = []
    for i in range(count):
        equipment = ContentEquipment.objects.create(
            name=f"{prefix} gear {i}", category=category, cost="10"
        )
        ContentWeaponProfile.objects.create(
            equipment=equipment, name=f"{prefix} profile {i}", cost=5
        )
        ContentHouse.objects.create(name=f"{prefix} house {i}")
        ContentWeaponAccessory.objects.create(name=f"{prefix} accessory {i}")
        created.append(equipment)
    return created


def _fighter_with_rows(make_content_fighter, content_house, category, rows, type_name):
    fighter = make_content_fighter(
        type=type_name,
        category="GANGER",
        house=content_house,
        base_cost=50,
    )
    for i in range(rows):
        _add_house_override(fighter, f"{type_name} house {i}", 40 + i)
        _add_equipment_row(fighter, category, f"{type_name} stubber {i}")
        _add_default_assignment(fighter, category, f"{type_name} knife {i}")
    return fighter


def _stable_count(admin_user, fighter):
    _render_change_page(admin_user, fighter)
    _, info = capture_queries(lambda: _render_change_page(admin_user, fighter))
    return info


@pytest.mark.django_db
def test_change_page_query_count_does_not_scale_with_rows(
    admin_user, content_house, make_content_fighter, gear_category
):
    """More inline rows must not rebuild option lists or refetch each row."""
    _add_unlinked_catalogue(gear_category, 20, "Catalogue")
    small = _fighter_with_rows(
        make_content_fighter, content_house, gear_category, 2, "Few"
    )
    large = _fighter_with_rows(
        make_content_fighter, content_house, gear_category, 8, "Many"
    )

    small_info = _stable_count(admin_user, small)
    large_info = _stable_count(admin_user, large)

    assert large_info.count <= small_info.count + 2, (
        f"queries scale with rows: {small_info.count} at 2 rows, "
        f"{large_info.count} at 8 rows"
    )
    assert large_info.count < 60, f"too many queries: {large_info.count}"


@pytest.mark.django_db
def test_change_page_query_count_does_not_scale_with_unlinked_options(
    admin_user, content_house, make_content_fighter, gear_category
):
    """A larger catalogue of houses, gear and profiles must not add queries."""
    fighter = _fighter_with_rows(
        make_content_fighter, content_house, gear_category, 4, "Pinned"
    )
    _add_unlinked_catalogue(gear_category, 5, "Smallcat")
    before = _stable_count(admin_user, fighter)

    unlinked = _add_unlinked_catalogue(gear_category, 30, "Bigcat")
    after = _stable_count(admin_user, fighter)

    assert after.count <= before.count + 2, (
        f"queries scale with unlinked options: {before.count} with a small "
        f"catalogue, {after.count} after adding 30 more of each"
    )

    response = _render_change_page(admin_user, fighter)
    assert response.status_code == 200
    html = response.content.decode()
    linked = ContentFighterEquipmentListItem.objects.get(
        fighter=fighter, equipment__name="Pinned stubber 0"
    )
    assert f'value="{linked.equipment_id}"' in html
    assert "Pinned stubber 0" in html
    assert f'value="{unlinked[0].pk}"' not in html
    assert "Bigcat gear 0" not in html
    assert 'name="house_overrides-0-house"' in html
    assert 'name="contentfighterequipmentlistitem_set-0-equipment"' in html
    assert 'name="default_assignments-0-equipment"' in html
    assert 'data-field-name="weapon_profile"' in html
    assert 'data-field-name="weapon_profiles_field"' in html
    assert 'data-field-name="weapon_accessories_field"' in html
    assert "admin-autocomplete" in html
    assert 'data-equipment-id="' in html
    assert "content/admin/fighter_profile_autocomplete.js" in html


@pytest.mark.django_db
def test_equipment_inline_saves_a_cost_change(
    admin_user, content_house, make_content_fighter, gear_category
):
    """Autocomplete widgets must still submit the row's existing foreign keys."""
    fighter = _fighter_with_rows(
        make_content_fighter, content_house, gear_category, 1, "Saver"
    )
    item = ContentFighterEquipmentListItem.objects.get(fighter=fighter)

    request = RequestFactory().post("/")
    request.user = admin_user
    inline = ContentFighterEquipmentInline(ContentFighter, AdminSite())
    formset_class = inline.get_formset(request, fighter)
    blank = formset_class(instance=fighter, queryset=inline.get_queryset(request))
    prefix = blank.prefix
    data = {
        f"{prefix}-{key}": str(value)
        for key, value in blank.management_form.initial.items()
    }
    data[f"{prefix}-0-id"] = str(item.pk)
    data[f"{prefix}-0-equipment"] = str(item.equipment_id)
    data[f"{prefix}-0-weapon_profile"] = str(item.weapon_profile_id)
    data[f"{prefix}-0-cost"] = "25"
    bound = formset_class(
        data=data, instance=fighter, queryset=inline.get_queryset(request)
    )

    assert bound.is_valid(), bound.errors
    bound.save()
    item.refresh_from_db()
    assert item.cost == 25


@pytest.mark.django_db
def test_inline_autocomplete_finds_equipment_and_profiles(
    admin_user, content_house, make_content_fighter, gear_category
):
    """The search behind the inline widgets resolves both targets."""
    fighter = _fighter_with_rows(
        make_content_fighter, content_house, gear_category, 1, "Search"
    )
    item = ContentFighterEquipmentListItem.objects.select_related(
        "equipment", "weapon_profile"
    ).get(fighter=fighter)
    client = Client()
    client.force_login(admin_user)

    def search(model_name, field_name, term, **extra):
        response = client.get(
            reverse("admin:autocomplete"),
            {
                "app_label": "content",
                "model_name": model_name,
                "field_name": field_name,
                "term": term,
                **extra,
            },
        )
        assert response.status_code == 200, response.content
        return {row["id"] for row in response.json()["results"]}

    assert str(item.equipment_id) in search(
        "contentfighterequipmentlistitem", "equipment", "Search stubber"
    )
    assert str(item.weapon_profile_id) in search(
        "contentfighterequipmentlistitem",
        "weapon_profile",
        "Search stubber",
        equipment=str(item.equipment_id),
    )


def _in_pack(obj, owner):
    from django.contrib.contenttypes.models import ContentType

    from n23.core.models import CustomContentPack, CustomContentPackItem

    pack = CustomContentPack.objects.create(
        name=f"Pack {obj.pk}", owner=owner, listed=True
    )
    CustomContentPackItem.objects.create(
        pack=pack,
        content_type=ContentType.objects.get_for_model(obj),
        object_id=obj.pk,
        owner=owner,
    )
    return obj


def _resubmit(inline, fighter, request):
    """POST the inline's current rows back unchanged."""
    formset_class = inline.get_formset(request, fighter)
    blank = formset_class(instance=fighter, queryset=inline.get_queryset(request))
    prefix = blank.prefix
    data = {
        f"{prefix}-{key}": str(value)
        for key, value in blank.management_form.initial.items()
    }
    for form in blank.initial_forms:
        for name in form.fields:
            value = form[name].value()
            key = form.add_prefix(name)
            if isinstance(value, (list, tuple)):
                data[key] = [str(item) for item in value]
            elif value is None:
                data[key] = ""
            else:
                data[key] = str(value)
    return formset_class(
        data=data, instance=fighter, queryset=inline.get_queryset(request)
    )


@pytest.mark.django_db
def test_profile_autocomplete_matches_the_form_restrictions(
    admin_user, content_house, make_content_fighter, gear_category
):
    """The search offers the same profiles the form will accept."""
    from n23.content.admin import ContentWeaponProfileAdmin
    from n23.content.models import ContentEquipment, ContentWeaponProfile

    fighter = make_content_fighter(
        type="Filter Ganger",
        category="GANGER",
        house=content_house,
        base_cost=50,
    )
    equipment = ContentEquipment.objects.create(
        name="Filter Stubber", category=gear_category, cost="10"
    )
    other = ContentEquipment.objects.create(
        name="Filter Knife", category=gear_category, cost="10"
    )
    paid = ContentWeaponProfile.objects.create(
        equipment=equipment, name="Filter Hotshot", cost=5
    )
    free = ContentWeaponProfile.objects.create(
        equipment=equipment, name="Filter Standard", cost=0
    )
    other_paid = ContentWeaponProfile.objects.create(
        equipment=other, name="Filter Hotshot", cost=5
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=fighter, equipment=equipment, weapon_profile=paid, cost=10
    )
    client = Client()
    client.force_login(admin_user)
    response = client.get(
        reverse("admin:autocomplete"),
        {
            "app_label": "content",
            "model_name": "contentfighterequipmentlistitem",
            "field_name": "weapon_profile",
            "term": "Filter",
            "equipment": str(equipment.pk),
        },
    )
    assert response.status_code == 200, response.content
    found = {row["id"] for row in response.json()["results"]}
    assert str(paid.pk) in found
    assert str(free.pk) not in found
    assert str(other_paid.pk) not in found

    request = RequestFactory().get("/admin/content/contentweaponprofile/")
    request.user = admin_user
    admin = ContentWeaponProfileAdmin(ContentWeaponProfile, AdminSite())
    listed, _ = admin.get_search_results(
        request, ContentWeaponProfile.objects.all_content(), "Filter"
    )
    listed_ids = set(listed.values_list("pk", flat=True))
    assert paid.pk in listed_ids
    assert free.pk in listed_ids

    expansion = client.get(
        reverse("admin:autocomplete"),
        {
            "app_label": "content",
            "model_name": "contentequipmentlistexpansionitem",
            "field_name": "weapon_profile",
            "term": "Filter",
        },
    )
    assert expansion.status_code == 200, expansion.content
    expansion_ids = {row["id"] for row in expansion.json()["results"]}
    assert str(paid.pk) in expansion_ids
    assert str(free.pk) in expansion_ids


@pytest.mark.django_db
def test_posted_equipment_accepts_its_own_profile(
    admin_user, content_house, make_content_fighter, gear_category
):
    """Changing the row's equipment accepts a profile of the new equipment."""
    from n23.content.models import ContentEquipment, ContentWeaponProfile

    fighter = make_content_fighter(
        type="Swap Ganger",
        category="GANGER",
        house=content_house,
        base_cost=50,
    )
    original = ContentEquipment.objects.create(
        name="Swap Stubber", category=gear_category, cost="10"
    )
    original_profile = ContentWeaponProfile.objects.create(
        equipment=original, name="Swap Hotshot", cost=5
    )
    replacement = ContentEquipment.objects.create(
        name="Swap Knife", category=gear_category, cost="8"
    )
    replacement_profile = ContentWeaponProfile.objects.create(
        equipment=replacement, name="Swap Edge", cost=5
    )
    item = ContentFighterEquipmentListItem.objects.create(
        fighter=fighter, equipment=original, weapon_profile=original_profile, cost=10
    )
    request = RequestFactory().post("/")
    request.user = admin_user
    inline = ContentFighterEquipmentInline(ContentFighter, AdminSite())
    bound = _resubmit(inline, fighter, request)
    prefix = bound.prefix
    data = bound.data.copy()
    data[f"{prefix}-0-equipment"] = str(replacement.pk)
    data[f"{prefix}-0-weapon_profile"] = str(replacement_profile.pk)
    swapped = inline.get_formset(request, fighter)(
        data=data, instance=fighter, queryset=inline.get_queryset(request)
    )
    assert swapped.is_valid(), swapped.errors
    swapped.save()
    item.refresh_from_db()
    assert item.equipment_id == replacement.pk
    assert item.weapon_profile_id == replacement_profile.pk


@pytest.mark.django_db
def test_posted_equipment_accepts_its_default_profiles(
    admin_user, content_house, make_content_fighter, gear_category
):
    """A default assignment can move to equipment whose profiles match the post.

    Model.clean reads the profiles already stored on the row, which Django has
    not replaced yet. The form has to judge the submitted profiles instead.
    """
    from n23.content.admin import ContentFighterDefaultAssignmentInline
    from n23.content.models import ContentEquipment, ContentWeaponProfile

    fighter = make_content_fighter(
        type="Default Swap Ganger",
        category="GANGER",
        house=content_house,
        base_cost=50,
    )
    original = ContentEquipment.objects.create(
        name="Default Swap Stubber", category=gear_category, cost="10"
    )
    original_profile = ContentWeaponProfile.objects.create(
        equipment=original, name="Default Swap Hotshot", cost=5
    )
    replacement = ContentEquipment.objects.create(
        name="Default Swap Knife", category=gear_category, cost="8"
    )
    replacement_profile = ContentWeaponProfile.objects.create(
        equipment=replacement, name="Default Swap Edge", cost=5
    )
    assignment = ContentFighterDefaultAssignment.objects.create(
        fighter=fighter, equipment=original, cost=10
    )
    assignment.weapon_profiles_field.add(original_profile)
    request = RequestFactory().post("/")
    request.user = admin_user
    inline = ContentFighterDefaultAssignmentInline(ContentFighter, AdminSite())
    bound = _resubmit(inline, fighter, request)
    prefix = bound.prefix
    data = bound.data.copy()
    data[f"{prefix}-0-equipment"] = str(replacement.pk)
    data[f"{prefix}-0-weapon_profiles_field"] = [str(replacement_profile.pk)]
    swapped = inline.get_formset(request, fighter)(
        data=data, instance=fighter, queryset=inline.get_queryset(request)
    )
    assert swapped.is_valid(), swapped.errors
    swapped.save()
    assignment.refresh_from_db()
    assert assignment.equipment_id == replacement.pk
    assert set(assignment.weapon_profiles_field.values_list("pk", flat=True)) == {
        replacement_profile.pk
    }


@pytest.mark.django_db
def test_unchanged_pack_rows_save(
    admin_user, content_house, make_content_fighter, gear_category
):
    """A row that points at pack content can be saved without changing it."""
    from n23.content.admin import (
        ContentFighterDefaultAssignmentInline,
        ContentFighterHouseOverrideInline,
    )
    from n23.content.models import (
        ContentEquipment,
        ContentHouse,
        ContentWeaponAccessory,
        ContentWeaponProfile,
    )

    fighter = make_content_fighter(
        type="Pack Row Ganger",
        category="GANGER",
        house=content_house,
        base_cost=50,
    )
    equipment = _in_pack(
        ContentEquipment.objects.create(
            name="Pack Stubber", category=gear_category, cost="10"
        ),
        admin_user,
    )
    profile = _in_pack(
        ContentWeaponProfile.objects.create(
            equipment=equipment, name="Pack Hotshot", cost=5
        ),
        admin_user,
    )
    ContentFighterEquipmentListItem.objects.create(
        fighter=fighter, equipment=equipment, weapon_profile=profile, cost=10
    )
    house = _in_pack(ContentHouse.objects.create(name="Pack House"), admin_user)
    ContentFighterHouseOverride.objects.create(fighter=fighter, house=house, cost=40)
    accessory = _in_pack(
        ContentWeaponAccessory.objects.create(name="Pack sight", cost=5),
        admin_user,
    )
    assignment = ContentFighterDefaultAssignment.objects.create(
        fighter=fighter, equipment=equipment, cost=10
    )
    assignment.weapon_profiles_field.add(profile)
    assignment.weapon_accessories_field.add(accessory)

    request = RequestFactory().post("/")
    request.user = admin_user
    site = AdminSite()
    for inline_cls in (
        ContentFighterEquipmentInline,
        ContentFighterHouseOverrideInline,
        ContentFighterDefaultAssignmentInline,
    ):
        inline = inline_cls(ContentFighter, site)
        bound = _resubmit(inline, fighter, request)
        assert bound.is_valid(), bound.errors
        bound.save()
