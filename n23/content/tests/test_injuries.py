import pytest
from django.db import IntegrityError

from n23.content.models import (
    ContentInjury,
    ContentInjuryDefaultOutcome,
    ContentInjuryGroup,
)


@pytest.mark.django_db
def test_injury_unique_name():
    """Injury names are unique, so two catalogue rows cannot share one."""
    ContentInjury.objects.create(
        name="Critical Injury",
        phase=ContentInjuryDefaultOutcome.ACTIVE,
    )

    with pytest.raises(IntegrityError):
        ContentInjury.objects.create(
            name="Critical Injury",
            phase=ContentInjuryDefaultOutcome.RECOVERY,
        )


@pytest.mark.django_db
def test_injury_ordering():
    """Injuries list by group name, then injury name. A missing group sorts last."""
    group_a = ContentInjuryGroup.objects.create(name="Group A")
    group_b = ContentInjuryGroup.objects.create(name="Group B")

    injury3 = ContentInjury.objects.create(
        name="Zebra Injury",
        phase=ContentInjuryDefaultOutcome.RECOVERY,
        injury_group=group_a,
    )
    injury1 = ContentInjury.objects.create(
        name="Alpha Injury",
        phase=ContentInjuryDefaultOutcome.RECOVERY,
        injury_group=group_a,
    )
    injury2 = ContentInjury.objects.create(
        name="Beta Injury",
        phase=ContentInjuryDefaultOutcome.ACTIVE,
        injury_group=group_b,
    )
    injury4 = ContentInjury.objects.create(
        name="Gamma Injury",
        phase=ContentInjuryDefaultOutcome.RECOVERY,
        injury_group=None,
    )

    injuries = list(ContentInjury.objects.all())

    assert injuries == [injury1, injury3, injury2, injury4]


@pytest.mark.django_db
def test_injury_blank_description():
    """A catalogue injury may omit its description."""
    injury = ContentInjury.objects.create(
        name="Mystery Injury",
        description="",
        phase=ContentInjuryDefaultOutcome.ACTIVE,
    )

    assert injury.description == ""
    injury.full_clean()
