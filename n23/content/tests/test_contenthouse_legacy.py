import pytest

from n23.content.forms import CopySelectedToHouseForm
from n23.content.models import ContentHouse


@pytest.mark.django_db
def test_contenthouse_legacy_defaults_to_false():
    """Test that ContentHouse legacy field defaults to False."""
    house = ContentHouse(name="Test House")
    assert house.legacy is False


@pytest.mark.django_db
def test_copy_form_lists_current_houses_before_legacy_houses():
    """CopySelectedToHouseForm lists current houses, then legacy ones.

    Alpha sorts before Zulu, so dropping the group sort would list the
    legacy house first.
    """
    older = ContentHouse.objects.create(name="Alpha", legacy=True)
    current = ContentHouse.objects.create(name="Zulu")
    groups = list(CopySelectedToHouseForm().fields["to_houses"].widget.choices)

    assert [label for label, _options in groups] == ["House", "Legacy House"]
    assert {pk for pk, _label in groups[0][1]} == {current.pk}
    assert {pk for pk, _label in groups[1][1]} == {older.pk}
