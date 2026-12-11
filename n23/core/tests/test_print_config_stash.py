"""Tests for print configuration."""

import pytest
from django.contrib.auth.models import User
from django.test import Client
from django.urls import reverse

from n23.content.models import ContentFighter, ContentHouse
from n23.core.forms.print_config import PrintConfigForm
from n23.core.models import List, ListFighter, PrintConfig


@pytest.fixture
def authenticated_client():
    """Create an authenticated client."""
    client = Client()
    user = User.objects.create_user(username="testuser", password="testpass")
    client.force_login(user)
    return client, user


@pytest.fixture
def test_list_with_stash(authenticated_client):
    """Create a test list with a stash fighter."""
    client, user = authenticated_client

    # Create house and list
    house = ContentHouse.objects.create(name="Test House")
    test_list = List.objects.create(
        name="Test List",
        owner=user,
        content_house=house,
    )

    # Create stash content fighter
    stash_fighter = ContentFighter.objects.create(
        house=house,
        is_stash=True,
        type="Stash",
        category="STASH",
        base_cost=0,
    )

    # Create stash list fighter
    stash_list_fighter = ListFighter.objects.create(
        name="Stash",
        content_fighter=stash_fighter,
        list=test_list,
        owner=user,
    )

    # Create a regular fighter
    regular_fighter = ContentFighter.objects.create(
        house=house,
        type="Fighter",
        category="GANGER",
        base_cost=50,
    )

    regular_list_fighter = ListFighter.objects.create(
        name="Regular Fighter",
        content_fighter=regular_fighter,
        list=test_list,
        owner=user,
    )

    return test_list, stash_list_fighter, regular_list_fighter


def _print_config(test_list, user, **kwargs):
    return PrintConfig.objects.create(
        name="Print", list=test_list, owner=user, **kwargs
    )


def _card(fighter):
    """This fighter's card element. The owner menu also says "Show Stash"."""
    return f'id="{fighter.id}"'


@pytest.mark.django_db
def test_print_sheet_includes_the_stash_card_only_when_asked(
    authenticated_client, test_list_with_stash
):
    """include_stash and a missing config show the stash card; False hides it."""
    client, user = authenticated_client
    test_list, stash_fighter, regular_fighter = test_list_with_stash
    url = reverse("core:list-print", kwargs={"id": test_list.id})
    stash_card = _card(stash_fighter)
    regular_card = _card(regular_fighter)

    shown = client.get(
        url, {"config_id": _print_config(test_list, user, include_stash=True).id}
    )
    assert shown.status_code == 200
    shown_body = shown.content.decode()
    assert stash_card in shown_body
    assert regular_card in shown_body

    hidden = client.get(
        url, {"config_id": _print_config(test_list, user, include_stash=False).id}
    )
    hidden_body = hidden.content.decode()
    assert stash_card not in hidden_body
    assert regular_card in hidden_body

    assert stash_card in client.get(url).content.decode()


@pytest.mark.django_db
def test_specific_fighters_requires_selection(test_list_with_stash):
    """Test that 'Specific fighters' mode requires at least one fighter selected."""
    test_list, stash_fighter, regular_fighter = test_list_with_stash

    form = PrintConfigForm(
        data={
            "name": "Test Config",
            "fighter_selection_mode": PrintConfig.SPECIFIC_FIGHTERS,
            "included_fighters": [],
            "blank_fighter_cards": 0,
            "blank_vehicle_cards": 0,
        },
        list_obj=test_list,
    )

    assert not form.is_valid()
    assert "included_fighters" in form.errors


@pytest.mark.django_db
def test_specific_fighters_valid_with_selection(test_list_with_stash):
    """Test that 'Specific fighters' mode is valid when fighters are selected."""
    test_list, stash_fighter, regular_fighter = test_list_with_stash

    form = PrintConfigForm(
        data={
            "name": "Test Config",
            "card_style": PrintConfig.WEB,
            "fighter_selection_mode": PrintConfig.SPECIFIC_FIGHTERS,
            "included_fighters": [regular_fighter.id],
            "blank_fighter_cards": 0,
            "blank_vehicle_cards": 0,
        },
        list_obj=test_list,
    )

    assert form.is_valid()
