"""Smart-quote checks on content admin forms.

Curly quotes make the form invalid and stay out of cleaned_data. Straight
quotes are kept as typed. Posted non-strings are coerced by CharField.
A non-string already in cleaned_data is returned unchanged.
"""

import pytest

from gyrinx.models import SMART_QUOTES
from n23.content.admin import ContentStatlineStatForm, ContentWeaponProfileAdminForm

WEAPON_STAT_FIELDS = (
    "range_short",
    "range_long",
    "accuracy_short",
    "accuracy_long",
    "strength",
    "armour_piercing",
    "damage",
    "ammo",
)


def _weapon_form(equipment, **overrides):
    data = {
        "equipment": equipment.id,
        "name": "Test Weapon",
        "cost": "100",
        "traits": [],
        **{field: "1" for field in WEAPON_STAT_FIELDS},
    }
    data.update(overrides)
    return ContentWeaponProfileAdminForm(data=data)


def _assert_smart_quote_rejected(form, field):
    assert not form.is_valid(), (field, form.data.get(field))
    assert "Smart quotes are not allowed" in str(form.errors[field])
    assert field not in form.cleaned_data


def _movement_stat(content_fighter, make_statline):
    return make_statline(content_fighter).stats.get(
        statline_type_stat__stat__field_name="movement"
    )


def _statline_form(stat, value):
    return ContentStatlineStatForm(
        data={
            "statline": stat.statline_id,
            "statline_type_stat": stat.statline_type_stat_id,
            "value": value,
        },
        instance=stat,
    )


@pytest.mark.django_db
def test_content_weapon_profile_admin_form_rejects_smart_quotes(make_equipment):
    equipment = make_equipment("Test Equipment", category="Test Category")
    for quote in SMART_QUOTES.values():
        _assert_smart_quote_rejected(
            _weapon_form(equipment, range_short=f"12{quote}"), "range_short"
        )
    for field in WEAPON_STAT_FIELDS:
        _assert_smart_quote_rejected(
            _weapon_form(equipment, **{field: f"1{SMART_QUOTES['LEFT_DOUBLE']}"}),
            field,
        )


@pytest.mark.django_db
def test_content_weapon_profile_admin_form_keeps_straight_quotes(make_equipment):
    equipment = make_equipment("Test Equipment", category="Test Category")
    form = _weapon_form(equipment, range_short='12"', accuracy_short="3'")

    assert form.is_valid(), form.errors
    assert form.cleaned_data["range_short"] == '12"'
    assert form.cleaned_data["accuracy_short"] == "3'"


@pytest.mark.django_db
def test_content_weapon_profile_admin_form_leaves_non_strings_unchanged(
    make_equipment,
):
    equipment = make_equipment("Test Equipment", category="Test Category")
    posted = _weapon_form(equipment, range_short=None, range_long=24)
    assert posted.is_valid(), posted.errors
    assert posted.cleaned_data["range_short"] == ""
    assert posted.cleaned_data["range_long"] == "24"

    # CharField has already coerced the values above. The guard itself
    # returns a non-string only when cleaned_data holds one.
    form = ContentWeaponProfileAdminForm()
    form.cleaned_data = {"range_short": None, "range_long": 24}
    assert form.clean() == {"range_short": None, "range_long": 24}


@pytest.mark.django_db
def test_content_statline_stat_form_rejects_smart_quotes(
    content_fighter, make_statline
):
    stat = _movement_stat(content_fighter, make_statline)
    for quote in SMART_QUOTES.values():
        _assert_smart_quote_rejected(_statline_form(stat, f"6{quote}"), "value")


@pytest.mark.django_db
def test_content_statline_stat_form_keeps_straight_quotes(
    content_fighter, make_statline
):
    stat = _movement_stat(content_fighter, make_statline)
    for value in ('6"', "6'"):
        form = _statline_form(stat, value)
        assert form.is_valid(), (value, form.errors)
        assert form.cleaned_data["value"] == value


@pytest.mark.django_db
def test_content_statline_stat_form_leaves_non_strings_unchanged(
    content_fighter, make_statline
):
    stat = _movement_stat(content_fighter, make_statline)
    missing = _statline_form(stat, None)
    assert not missing.is_valid()
    assert missing.errors["value"] == ["This field is required."]
    assert "value" not in missing.cleaned_data

    number = _statline_form(stat, 42)
    assert number.is_valid(), number.errors
    assert number.cleaned_data["value"] == "42"

    form = ContentStatlineStatForm()
    form.cleaned_data = {"value": None}
    assert form.clean_value() is None
    form.cleaned_data = {"value": 42}
    assert form.clean_value() == 42
