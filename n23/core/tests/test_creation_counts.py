import pytest

from gyrinx.accounts.creation_counts import creation_counts, import_historical_creations
from gyrinx.accounts.models import CreationFact
from n23.core.handlers.fighter.hire_clone import (
    FighterCloneParams,
    handle_fighter_clone,
    handle_fighter_hire,
)
from n23.core.handlers.list.operations import handle_list_clone, handle_list_creation
from n23.core.models.list import List, ListFighter


@pytest.mark.django_db
def test_only_original_lists_and_explicit_fighter_creations_count(
    user, content_house, content_fighter
):
    gang = List(name="Dust", owner=user, content_house=content_house)
    handle_list_creation(user=user, lst=gang, create_stash=True)
    fighter = ListFighter(
        list=gang, name="Vex", owner=user, content_fighter=content_fighter
    )
    handle_fighter_hire(user=user, lst=gang, fighter=fighter)
    handle_fighter_clone(
        user=user,
        source_fighter=fighter,
        clone_params=FighterCloneParams(
            name="Ash", content_fighter=content_fighter, target_list=gang
        ),
    )
    handle_list_clone(user=user, original_list=gang, name="Second")
    expected = {"gangs_n23": 1, "fighters_n23": 2, "gangs_n26": 0, "fighters_n26": 0}
    assert creation_counts()[user.pk] == expected
    CreationFact.objects.all().delete()
    import_historical_creations()
    import_historical_creations()
    assert creation_counts()[user.pk] == expected
    fighter.delete()
    assert creation_counts()[user.pk] == expected
