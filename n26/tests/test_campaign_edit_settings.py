"""Campaign settings tabs, their owner boundary and addition return paths."""

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.library.authoring import add_built_in, create_counter
from n26.tests.sandbox.actions import found_campaign
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def campaign(client, campaign_type):
    add_built_in(campaign_type, create_counter("Reputation"), amount=2)
    owner = User.objects.create_user("settings-arbitrator")
    found = found_campaign("Dust Falls", campaign_type, owner=owner)
    with campaign_operation(found, actor=owner) as act:
        act.add_counter("Meat", opening=3)
        act.add_label("Faction", ["Law Abiding", "Outlaw"])
    client.force_login(owner)
    return found


def settings_url(campaign):
    return reverse("n26-edit-campaign", args=[campaign.pk]) + "?tab=counters-and-labels"


def test_general_settings_and_definitions_have_separate_url_tabs(client, campaign):
    edit = reverse("n26-edit-campaign", args=[campaign.pk])
    general = client.get(edit)
    assert general.context["tab"] == "general"
    assert island_props(general, "campaign-form")["summary"]["name"] == "summary"
    assert settings_url(campaign) in general.content.decode()
    definitions = client.get(settings_url(campaign))
    assert definitions.status_code == 200
    assert definitions.context["tab"] == "counters-and-labels"
    assert definitions.context["form"] is None
    assert {
        item["name"]: item["opening"] for item in definitions.context["counters"]
    } == {"Reputation": 2, "Meat": 3}
    assert [label["name"] for label in definitions.context["labels"]] == ["Faction"]
    page = island_props(definitions, "campaign-form")
    assert page["tab"] == "counters-and-labels" and page["panel"]["kind"] == "settings"
    assert {tab["id"] for tab in page["tabs"]} == {
        "general",
        "counters-and-labels",
        "asset-types",
    }

    # Direct links know where to load the editor only when General is opened.
    def scripts(response):
        return {
            tag["src"]
            for tag in BeautifulSoup(response.content, "html.parser").select(
                "script[src]"
            )
        }

    editor = set(page["editorScripts"])
    assert editor and editor <= scripts(general)
    assert editor.isdisjoint(scripts(definitions))
    assert "Save campaign" not in definitions.content.decode()
    assert client.get(edit + "?tab=unknown").context["tab"] == "general"


def test_the_dropdown_opens_management_and_does_not_offer_additions_on_the_header(
    client, campaign
):
    html = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
    assert settings_url(campaign) in html
    for route in ("n26-campaign-add-counter", "n26-campaign-add-label"):
        assert reverse(route, args=[campaign.pk]) not in html


@pytest.mark.parametrize(
    "route, payload",
    [
        ("n26-campaign-add-counter", {"name": "Victories", "opening": "0"}),
        ("n26-campaign-add-label", {"name": "Objective", "options": "Wealth\nPower"}),
    ],
)
def test_add_and_cancel_return_to_the_management_tab(client, campaign, route, payload):
    at = reverse(route, args=[campaign.pk])
    assert client.get(at).context["back"] == settings_url(campaign)
    response = client.post(at, payload)
    assert response.status_code == 302
    assert response.url == settings_url(campaign)
    assert payload["name"] in client.get(response.url).content.decode()


def test_general_save_and_validation_still_use_the_general_tab(client, campaign):
    edit = reverse("n26-edit-campaign", args=[campaign.pk])
    response = client.post(edit, {"name": "", "budget": "1000", "summary": ""})
    assert response.status_code == 200
    assert response.context["tab"] == "general"
    assert response.context["form"].errors["name"]
    response = client.post(
        edit,
        {"name": "New Dust Falls", "budget": "0", "summary": "<p>Campaign notes</p>"},
    )
    assert response.status_code == 302
    campaign.refresh_from_db()
    assert campaign.name == "New Dust Falls"
    assert campaign.budget == 0
    assert "Campaign notes" in campaign.summary


def test_another_account_cannot_read_the_settings_tab(client, campaign):
    client.force_login(User.objects.create_user("settings-reader"))
    assert client.get(settings_url(campaign)).status_code == 404


def test_more_counter_and_label_definitions_do_not_grow_page_queries(client, campaign):
    at = settings_url(campaign)
    client.get(at)
    with CaptureQueriesContext(connection) as small:
        assert client.get(at).status_code == 200
    with campaign_operation(campaign, actor=campaign.owner) as act:
        for number in range(6):
            act.add_counter(f"Counter {number}")
            act.add_label(f"Label {number}", ["One", "Two"])
    client.get(at)
    with CaptureQueriesContext(connection) as large:
        response = client.get(at)
        assert response.status_code == 200
    assert len(response.context["counters"]) == 8
    assert len(response.context["labels"]) == 7
    assert len(large) <= len(small)


JSON = {"HTTP_ACCEPT": "application/json"}


def test_additions_return_the_current_settings_once(client, campaign, endpoint_result):
    page = island_props(client.get(settings_url(campaign)), "campaign-form")["panel"]
    assert page["labels"][0]["options"] == ["Law Abiding", "Outlaw"]
    assert "archive_href" not in next(
        row for row in page["counters"] if row["name"] == "Reputation"
    )
    for kind, fields in [
        ("counter", {"name": "Supply", "opening": "4"}),
        ("label", {"name": "Patron", "options": "Guild\nCouncil"}),
    ]:
        form = page[kind]
        url = form["action"] + "?settings=1"
        data = {"request_key": form["requestKey"], **fields}
        for _ in range(2):
            response = endpoint_result(client.post(url, data, **JSON))
            assert response["requestKey"] == data["request_key"]
            page = response["settings"]
            assert page[kind]["requestKey"] != data["request_key"]
            (item,) = [
                item for item in page[kind + "s"] if item["name"] == fields["name"]
            ]
            assert item["archive_href"]
            if kind == "label":
                assert item["options"] == ["Guild", "Council"]
            else:
                assert item["opening"] == 4
        assert (
            campaign.events.filter(
                batch=data["request_key"], actor=campaign.owner
            ).count()
            == 1
        )
        assert (
            client.post(url, {**data, "name": "Different"}, **JSON).status_code == 409
        )
        if kind == "counter":
            reused = {**data, "name": "Another", "options": "First\nSecond"}
            assert (
                client.post(page["label"]["action"], reused, **JSON).status_code == 409
            )


def test_label_creation_preserves_the_standalone_destination(
    client, campaign, endpoint_result
):
    url = reverse("n26-campaign-add-label", args=[campaign.pk])
    page = island_props(client.get(url), "campaign-addition")
    data = {
        "request_key": page["requestKey"],
        "name": "District",
        "options": "Docks\nCanal",
    }
    response = endpoint_result(client.post(url, data, **JSON))
    assert response["nextUrl"] == settings_url(campaign)


def test_label_errors_belong_to_the_invalid_input(client, campaign):
    page = client.get(settings_url(campaign), **JSON)
    assert "Accept" in page["Vary"]
    assert "no-store" in page["Cache-Control"]
    form = page.json()["label"]
    data = {"request_key": form["requestKey"], "name": "faction", "options": "One\nTwo"}
    url = form["action"] + "?settings=1"
    for field, fields in [
        ("name", {}),
        ("options", {"name": "Location", "options": "Docks\ndocks"}),
    ]:
        error = client.post(url, {**data, **fields}, **JSON)
        assert error.status_code == 422
        assert list(error.json()["errors"]) == [field]
    assert not campaign.events.filter(batch=data["request_key"]).exists()
    client.force_login(User.objects.create_user("other-arbitrator"))
    assert client.post(url, {**data, "name": "New"}, **JSON).status_code == 404
    client.logout()
    assert client.post(url, data, **JSON).status_code == 401


def test_creation_shows_the_first_counter_or_label_on_an_empty_campaign(
    client, campaign_type
):
    owner = User.objects.create_user("fresh-arbitrator")
    campaign = found_campaign("Rust Lake", campaign_type, owner=owner)
    client.force_login(owner)
    form = client.get(settings_url(campaign), **JSON).json()["label"]
    result = client.post(
        form["action"] + "?settings=1",
        {"request_key": form["requestKey"], "name": "Ward", "options": "North\nSouth"},
        **JSON,
    )
    assert result.status_code == 200
    assert result.json()["settings"]["labels"][0]["name"] == "Ward"
