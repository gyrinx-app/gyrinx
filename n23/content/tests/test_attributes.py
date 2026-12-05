"""ContentAttributeValue names are unique per attribute and listed in name order."""

import pytest
from django.db import IntegrityError

from n23.content.models import ContentAttribute, ContentAttributeValue


@pytest.mark.django_db
def test_values_are_listed_per_attribute_in_name_order():
    alignment = ContentAttribute.objects.create(name="Alignment")
    alliance = ContentAttribute.objects.create(name="Alliance")

    # Created out of name order. The same name on two attributes is two values.
    ContentAttributeValue.objects.create(attribute=alignment, name="Outlaw")
    ContentAttributeValue.objects.create(attribute=alignment, name="Law Abiding")
    ContentAttributeValue.objects.create(attribute=alliance, name="Guild")
    ContentAttributeValue.objects.create(attribute=alliance, name="Outlaw")

    assert list(alignment.values.values_list("name", flat=True)) == [
        "Law Abiding",
        "Outlaw",
    ]
    assert list(alliance.values.values_list("name", flat=True)) == [
        "Guild",
        "Outlaw",
    ]


@pytest.mark.django_db
def test_duplicate_value_name_on_one_attribute_is_rejected():
    attribute = ContentAttribute.objects.create(name="Alignment")
    ContentAttributeValue.objects.create(attribute=attribute, name="Law Abiding")

    with pytest.raises(IntegrityError):
        ContentAttributeValue.objects.create(attribute=attribute, name="Law Abiding")
