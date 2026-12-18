"""NewListForm checkbox values, and a gang name that is only spaces.

List.public defaults to True. The new-list view treats a missing show_stash
key as True (`create_stash=cleaned_data.get("show_stash", True)`). A browser
omits an unchecked box, so both fields have to come back False. A checked box
posts "on".

Required fields on an empty post, which houses the form offers, creating the
list, and narrative escaping are covered by other tests.
"""

import pytest

from n23.content.models import ContentHouse
from n23.core.forms.list import NewListForm


@pytest.mark.django_db
def test_omitted_checkboxes_are_off_and_a_checked_box_is_on():
    house = ContentHouse.objects.create(name="House", generic=False)
    data = {"name": "Gang", "content_house": house.id}

    omitted = NewListForm(data=data)
    assert omitted.is_valid()
    assert omitted.cleaned_data["public"] is False
    assert omitted.cleaned_data["show_stash"] is False

    checked = NewListForm(data={**data, "public": "on", "show_stash": "on"})
    assert checked.is_valid()
    assert checked.cleaned_data["public"] is True
    assert checked.cleaned_data["show_stash"] is True


@pytest.mark.django_db
def test_whitespace_only_name_is_rejected():
    house = ContentHouse.objects.create(name="House", generic=False)
    form = NewListForm(data={"name": "   ", "content_house": house.id})
    assert not form.is_valid()
    assert "name" in form.errors
