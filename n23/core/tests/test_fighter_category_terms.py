"""ListFighter category wording.

Without a ContentFighterCategoryTerms row, singular and injury wording stay
on the defaults, and the proximal demonstrative is "This fighter",
"The vehicle", or "The stash". A terms row replaces that wording for every
category it lists, including those two fallbacks.
"""

import pytest

from n23.content.models import ContentFighterCategoryTerms
from n23.models import FighterCategoryChoices


def _fighter(make_content_fighter, make_list_fighter, house, lst, category, **extra):
    content_fighter = make_content_fighter(
        type=category.label,
        category=category,
        house=house,
        base_cost=0,
        **extra,
    )
    return make_list_fighter(lst, category.label, content_fighter=content_fighter)


@pytest.mark.django_db
def test_fallback_wording_depends_on_stash_and_vehicle(
    content_house,
    make_content_fighter,
    make_list,
    make_list_fighter,
):
    lst = make_list("Terms list")
    ganger = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.GANGER,
    )
    vehicle = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.VEHICLE,
    )
    stash = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.STASH,
        is_stash=True,
    )

    assert ganger.term_singular == "Fighter"
    assert ganger.term_proximal_demonstrative == "This fighter"
    assert ganger.proximal_demonstrative == "This fighter"
    assert ganger.term_injury_singular == "Injury"
    assert ganger.term_injury_plural == "Injuries"
    assert ganger.term_recovery_singular == "Recovery"

    assert vehicle.term_singular == "Fighter"
    assert vehicle.term_proximal_demonstrative == "The vehicle"
    assert vehicle.term_injury_singular == "Injury"
    assert vehicle.term_injury_plural == "Injuries"

    assert stash.term_singular == "Fighter"
    assert stash.term_proximal_demonstrative == "The stash"
    assert stash.term_injury_singular == "Injury"
    assert stash.term_injury_plural == "Injuries"


@pytest.mark.django_db
def test_a_terms_row_replaces_the_vehicle_and_stash_fallbacks(
    content_house,
    make_content_fighter,
    make_list,
    make_list_fighter,
):
    ContentFighterCategoryTerms.objects.create(
        categories=[FighterCategoryChoices.VEHICLE],
        singular="Vehicle",
        proximal_demonstrative="The rig",
        injury_singular="Damage",
        injury_plural="Damage",
        recovery_singular="Repair",
    )
    ContentFighterCategoryTerms.objects.create(
        categories=[FighterCategoryChoices.STASH],
        singular="Stash",
        proximal_demonstrative="The locker",
        injury_singular="Wear",
        injury_plural="Wear",
        recovery_singular="Mend",
    )
    lst = make_list("Custom terms")
    vehicle = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.VEHICLE,
    )
    stash = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.STASH,
        is_stash=True,
    )

    assert vehicle.term_singular == "Vehicle"
    assert vehicle.term_proximal_demonstrative == "The rig"
    assert vehicle.term_injury_singular == "Damage"
    assert vehicle.term_injury_plural == "Damage"
    assert vehicle.term_recovery_singular == "Repair"
    assert stash.term_singular == "Stash"
    assert stash.term_proximal_demonstrative == "The locker"
    assert stash.term_injury_singular == "Wear"
    assert stash.term_injury_plural == "Wear"
    assert stash.term_recovery_singular == "Mend"


@pytest.mark.django_db
def test_one_terms_row_matches_every_category_it_lists(
    content_house,
    make_content_fighter,
    make_list,
    make_list_fighter,
):
    ContentFighterCategoryTerms.objects.create(
        categories=[
            FighterCategoryChoices.SPECIALIST,
            FighterCategoryChoices.CHAMPION,
        ],
        singular="Elite",
        proximal_demonstrative="This elite",
        injury_singular="Wound",
        injury_plural="Wounds",
    )
    lst = make_list("Shared terms")
    specialist = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.SPECIALIST,
    )
    champion = _fighter(
        make_content_fighter,
        make_list_fighter,
        content_house,
        lst,
        FighterCategoryChoices.CHAMPION,
    )

    assert specialist.term_singular == "Elite"
    assert specialist.term_proximal_demonstrative == "This elite"
    assert specialist.term_injury_singular == "Wound"
    assert specialist.term_injury_plural == "Wounds"
    assert champion.term_singular == "Elite"
    assert champion.term_proximal_demonstrative == "This elite"
