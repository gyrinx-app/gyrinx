"""Paper orientation on the print config.

Phones lay print out at their screen width and ignore the orientation picked
in the print dialog, so the sheet is sized before the dialog opens. These
tests cover the saved value, the form write, and the query-parameter
fallback on the web sheet, the classic sheet, and the lore-and-notes sheet.
"""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from n23.core.models import PrintConfig


def _print_url(list_obj, config=None):
    url = reverse("core:list-print", kwargs={"id": list_obj.id})
    if config is not None:
        url += f"?config_id={config.id}"
    return url


def _config(list_obj, owner, **kwargs):
    return PrintConfig.objects.create(
        list=list_obj, owner=owner, name="Print", **kwargs
    )


def _web_orientation(response):
    sheet = BeautifulSoup(response.content, "html.parser").select_one("#content")
    assert sheet is not None
    return sheet["data-orientation"]


def _classic_landscape(response):
    sheet = BeautifulSoup(response.content, "html.parser").select_one(".print-sheet")
    assert sheet is not None
    return "print-sheet--landscape" in sheet.get("class", [])


@pytest.mark.django_db
def test_orientation_defaults_to_portrait(user, make_list):
    config = _config(make_list("Gang"), user)
    assert config.orientation == PrintConfig.PORTRAIT


@pytest.mark.django_db
def test_web_print_without_config_is_portrait(client, user, make_list):
    lst = make_list("Gang")
    client.force_login(user)

    assert _web_orientation(client.get(_print_url(lst))) == PrintConfig.PORTRAIT


@pytest.mark.django_db
def test_classic_print_portrait_by_default(client, user, make_list):
    lst = make_list("Gang")
    config = _config(lst, user, card_style=PrintConfig.CLASSIC)
    client.force_login(user)

    assert not _classic_landscape(client.get(_print_url(lst, config)))


@pytest.mark.django_db
def test_classic_print_landscape(client, user, make_list):
    lst = make_list("Gang")
    config = _config(
        lst,
        user,
        card_style=PrintConfig.CLASSIC,
        orientation=PrintConfig.LANDSCAPE,
    )
    client.force_login(user)

    assert _classic_landscape(client.get(_print_url(lst, config)))


@pytest.mark.django_db
def test_form_saves_orientation(client, user, make_list):
    lst = make_list("Gang")
    client.force_login(user)

    resp = client.post(
        reverse("core:print-config-create", kwargs={"list_id": lst.id}),
        {
            "name": "Landscape",
            "card_style": PrintConfig.WEB,
            "orientation": PrintConfig.LANDSCAPE,
            "fighter_selection_mode": PrintConfig.ALL_FIGHTERS,
            "blank_fighter_cards": 0,
            "blank_vehicle_cards": 0,
        },
    )
    assert resp.status_code == 302
    config = PrintConfig.objects.get(list=lst, name="Landscape")
    assert config.orientation == PrintConfig.LANDSCAPE


@pytest.mark.django_db
def test_form_without_orientation_saves_portrait(client, user, make_list):
    lst = make_list("Gang")
    client.force_login(user)

    resp = client.post(
        reverse("core:print-config-create", kwargs={"list_id": lst.id}),
        {
            "name": "Plain",
            "card_style": PrintConfig.WEB,
            "fighter_selection_mode": PrintConfig.ALL_FIGHTERS,
            "blank_fighter_cards": 0,
            "blank_vehicle_cards": 0,
        },
    )
    assert resp.status_code == 302
    config = PrintConfig.objects.get(list=lst, name="Plain")
    assert config.orientation == PrintConfig.PORTRAIT


@pytest.mark.django_db
def test_orientation_param_prints_landscape_without_config(client, user, make_list):
    """A crew print has no config, so the address can ask for landscape."""
    lst = make_list("Gang")
    client.force_login(user)

    response = client.get(_print_url(lst) + "?orientation=landscape")
    assert _web_orientation(response) == PrintConfig.LANDSCAPE


@pytest.mark.django_db
def test_orientation_param_overrides_the_config(client, user, make_list):
    lst = make_list("Gang")
    config = _config(lst, user, orientation=PrintConfig.LANDSCAPE)
    client.force_login(user)

    response = client.get(_print_url(lst, config) + "&orientation=portrait")
    assert _web_orientation(response) == PrintConfig.PORTRAIT


@pytest.mark.django_db
def test_unknown_orientation_param_falls_back_to_the_config(client, user, make_list):
    lst = make_list("Gang")
    config = _config(lst, user, orientation=PrintConfig.LANDSCAPE)
    client.force_login(user)

    response = client.get(_print_url(lst, config) + "&orientation=sideways")
    assert _web_orientation(response) == PrintConfig.LANDSCAPE


@pytest.mark.django_db
def test_classic_lore_notes_print_takes_the_orientation_param(client, user, make_list):
    lst = make_list("Gang")
    client.force_login(user)
    url = reverse("core:list-print-lore-notes", kwargs={"id": lst.id})

    response = client.get(url + "?style=classic&orientation=landscape")
    assert _classic_landscape(response)


@pytest.mark.django_db
def test_form_shows_orientation(client, user, make_list):
    lst = make_list("Gang")
    client.force_login(user)
    body = client.get(
        reverse("core:print-config-create", kwargs={"list_id": lst.id})
    ).content

    radios = BeautifulSoup(body, "html.parser").select('input[name="orientation"]')
    assert {radio.get("value") for radio in radios} == {
        PrintConfig.PORTRAIT,
        PrintConfig.LANDSCAPE,
    }
