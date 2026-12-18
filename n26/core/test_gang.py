import pytest
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError

from n26.core.models import Gang
from n26.library.models import GangType

pytestmark = pytest.mark.django_db


def test_str_is_the_gangs_name(gang_type):
    gang = Gang.objects.create(name="The Bad Girls", gang_type=gang_type)
    assert str(gang) == "The Bad Girls"


def test_rating_and_credits_default_to_zero(gang_type):
    gang = Gang.objects.create(name="Skint", gang_type=gang_type)
    assert (gang.rating, gang.credits) == (0, 0)


def test_rejects_negative_credits(gang_type):
    gang = Gang(name="Skint", gang_type=gang_type, credits=-1)
    with pytest.raises(ValidationError, match="credits"):
        gang.full_clean()


def test_rating_may_be_below_zero(gang_type):
    """Allow a signed rating because the ledger may contain negative-priced
    equipment.
    """
    gang = Gang(name="Skint", gang_type=gang_type, rating=-1)
    gang.full_clean(exclude=["owner"])


def test_can_be_archived(gang_type):
    gang = Gang.objects.create(name="Retired", gang_type=gang_type)
    assert gang.archived is False
    gang.archive()
    assert gang.archived is True
    assert gang.archived_at is not None


def test_gang_type_is_protected_from_deletion(gang_type):
    Gang.objects.create(name="The Bad Girls", gang_type=gang_type)
    with pytest.raises(ProtectedError):
        gang_type.delete()


def test_a_gang_type_knows_its_gangs(gang_type):
    Gang.objects.create(name="The Bad Girls", gang_type=gang_type)
    Gang.objects.create(name="The Worse Girls", gang_type=gang_type)
    assert gang_type.gangs.count() == 2


def test_is_not_pack_scoped(gang_type):
    """Gangs are player data and have no content-pack foreign key."""
    assert not hasattr(Gang, "pack")


def test_gang_type_may_come_from_any_pack(homebrew):
    ironhead = GangType.objects.create(name="Ironhead Squats", pack=homebrew)
    gang = Gang.objects.create(name="Prospectors", gang_type=ironhead)
    assert gang.gang_type.pack == homebrew
