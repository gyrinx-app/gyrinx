"""Smart-quote checks on EditListFighterStatsForm.

Curly quotes make the form invalid and name the stat. Straight quotes are
kept as typed. A curly quote in one stat does not mark the others.
"""

import pytest

from gyrinx.models import SMART_QUOTES
from n23.core.forms.list import EditListFighterStatsForm
from n23.core.models import List, ListFighter

STAT_FIELDS = (
    "movement",
    "weapon_skill",
    "ballistic_skill",
    "strength",
    "toughness",
    "wounds",
    "initiative",
    "attacks",
    "leadership",
    "cool",
    "willpower",
    "intelligence",
)


@pytest.fixture
def fighter_with_statline(user, content_fighter, content_house, make_statline):
    """A fighter whose template has a statline, so the stats form has fields.

    Overrides are rows keyed to a statline's stats (#1861 Track C2), so a
    template without one gives the form nothing to validate.
    """
    make_statline(content_fighter)
    # content_house, not `house`: content_fighter belongs to the former, and a
    # list in a different house would be an odd pairing to test against.
    lst = List.objects.create(name="Test List", owner=user, content_house=content_house)
    return ListFighter.objects.create(
        list=lst,
        content_fighter=content_fighter,
        name="Test Fighter",
    )


def field_for(fighter, field_name):
    """The stats form's field name for one stat, e.g. "stat_<uuid>"."""
    type_stat = fighter.content_fighter.custom_statline.statline_type.stats.get(
        stat__field_name=field_name
    )
    return f"stat_{type_stat.id}"


@pytest.mark.django_db
def test_edit_list_fighter_stats_form_rejects_various_smart_quotes(
    fighter_with_statline,
):
    """Every curly quote is rejected on Movement, and the error names the stat."""
    fighter = fighter_with_statline
    movement = field_for(fighter, "movement")

    for smart_quote in SMART_QUOTES.values():
        form = EditListFighterStatsForm(
            data={movement: f"6{smart_quote}"},
            fighter=fighter,
        )
        assert not form.is_valid()
        assert movement in form.errors
        message = form.errors[movement][0]
        assert "Smart quotes are not allowed" in message
        assert "Movement" in message
        assert movement not in form.cleaned_data


@pytest.mark.django_db
def test_edit_list_fighter_stats_form_accepts_simple_quotes(fighter_with_statline):
    """Straight quotes are valid and kept as typed."""
    fighter = fighter_with_statline
    movement = field_for(fighter, "movement")
    weapon_skill = field_for(fighter, "weapon_skill")

    form = EditListFighterStatsForm(
        data={
            movement: '6"',
            weapon_skill: "3'",
        },
        fighter=fighter,
    )
    # Validity, not merely the absence of a smart-quote error: a weaker check
    # passes when the form rejects the value for some other reason.
    assert form.is_valid(), form.errors
    assert form.cleaned_data[movement] == '6"'
    assert form.cleaned_data[weapon_skill] == "3'"


@pytest.mark.django_db
def test_edit_list_fighter_stats_form_checks_all_stat_fields(fighter_with_statline):
    """Every stat field is checked, not only Movement."""
    fighter = fighter_with_statline
    quote = SMART_QUOTES["LEFT_DOUBLE"]

    for stat in STAT_FIELDS:
        field_name = field_for(fighter, stat)
        form = EditListFighterStatsForm(
            data={field_name: f"{quote}test{SMART_QUOTES['RIGHT_DOUBLE']}"},
            fighter=fighter,
        )
        assert not form.is_valid()
        assert field_name in form.errors
        assert "Smart quotes are not allowed" in form.errors[field_name][0]
        assert field_name not in form.cleaned_data


@pytest.mark.django_db
def test_edit_list_fighter_stats_form_with_mixed_content(fighter_with_statline):
    """A curly quote marks only that stat. Straight quotes and plain values do not."""
    fighter = fighter_with_statline
    movement = field_for(fighter, "movement")
    weapon_skill = field_for(fighter, "weapon_skill")
    ballistic_skill = field_for(fighter, "ballistic_skill")
    strength = field_for(fighter, "strength")

    form = EditListFighterStatsForm(
        data={
            movement: '6"',
            weapon_skill: "3+",
            ballistic_skill: (
                f"{SMART_QUOTES['LEFT_DOUBLE']}4+{SMART_QUOTES['RIGHT_DOUBLE']}"
            ),
            strength: "3",
        },
        fighter=fighter,
    )
    assert not form.is_valid()
    assert ballistic_skill in form.errors
    assert movement not in form.errors
    assert weapon_skill not in form.errors
    assert strength not in form.errors
