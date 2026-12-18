import pytest

from n23.content.models import ContentHouse
from n23.core.forms.list import NewListForm


@pytest.mark.django_db
def test_newlistform_only_includes_non_generic_houses():
    """NewListForm offers non-generic houses, including legacy ones."""
    initial_non_generic_count = ContentHouse.objects.filter(generic=False).count()

    regular_house = ContentHouse.objects.create(
        name="Van Saar", generic=False, legacy=False
    )
    legacy_house = ContentHouse.objects.create(
        name="Ash Waste Nomads", generic=False, legacy=True
    )
    generic_house = ContentHouse.objects.create(
        name="Slave Ogryns", generic=True, legacy=False
    )
    generic_legacy_house = ContentHouse.objects.create(
        name="Old Generic", generic=True, legacy=True
    )

    house_queryset = NewListForm().fields["content_house"].queryset

    assert regular_house in house_queryset
    assert legacy_house in house_queryset
    assert generic_house not in house_queryset
    assert generic_legacy_house not in house_queryset
    assert house_queryset.filter(generic=True).count() == 0
    assert house_queryset.count() == initial_non_generic_count + 2
