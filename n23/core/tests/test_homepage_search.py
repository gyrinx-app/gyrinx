"""Dashboard list search returns the signed-in user's building lists."""

import pytest
from django.urls import reverse


def _home(client, **params):
    client.cookies["edition"] = "n23"
    response = client.get(reverse("core:index"), params)
    assert response.status_code == 200
    return response


@pytest.mark.django_db
def test_homepage_search_filters_building_lists(client, user, make_list):
    shadow = make_list("Shadow Runners")
    make_list("Night Stalkers")
    client.force_login(user)

    matched = _home(client, q="Shad")
    assert matched.context["has_any_lists"] is True
    assert matched.context["search_query"] == "Shad"
    assert list(matched.context["lists"]) == [shadow]

    missed = _home(client, q="NonExistentGang")
    assert list(missed.context["lists"]) == []
    assert missed.context["has_any_lists"] is True
    assert missed.context["search_query"] == "NonExistentGang"


@pytest.mark.django_db
def test_homepage_without_building_lists_reports_none(client, user):
    client.force_login(user)

    response = _home(client)

    assert response.context["has_any_lists"] is False
    assert response.context["search_query"] is None
    assert list(response.context["lists"]) == []
