"""Setup, general settings and archive commands from the campaign pages."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import Campaign, CampaignEvent, TableCommandReceipt
from n26.library.authoring import add_built_in, create_campaign_type, create_counter
from n26.library.models import ContentPack
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def owner(client):
    user = User.objects.create_user("league-owner")
    client.force_login(user)
    return user


@pytest.fixture
def league(owner, campaign_type):
    return found_campaign("Ash Gate", campaign_type, owner=owner, budget=1000)


def new_campaign(campaign_type):
    return {
        "name": "The Canal",
        "campaign_type": str(campaign_type.pk),
        "summary": "<p>Under the bridge</p>",
        "budget": "0",
        "request_key": str(uuid4()),
    }


def fields(form, **changes):
    return {
        "name": form["name"]["value"],
        "budget": form["budget"]["value"],
        "status": form["status"]["value"],
        "summary": form["summary"]["initialValue"],
        "starting_from_pool": "on" if form["startingFromPool"]["checked"] else "",
        "request_key": form["requestKey"],
        "revision": form["revision"],
        **changes,
    }


def test_setup_creates_one_campaign_pack_and_opening_event(
    client, owner, campaign_type, endpoint_result
):
    url = reverse("n26-create-campaign")
    response = client.get(url, **JSON)
    assert "no-store" in response.headers["Cache-Control"]
    assert "Accept" in response.headers["Vary"]
    page = response.json()
    assert str(campaign_type.pk) in {
        card["pk"] for card in page["campaignType"]["options"]
    }
    data = {**new_campaign(campaign_type), "request_key": page["requestKey"]}
    invalid = client.post(
        url, {**data, "name": "", "budget": "-4", "campaign_type": ""}, **JSON
    )
    assert invalid.status_code == 422
    assert invalid.json()["requestKey"] == page["requestKey"]
    assert invalid.json()["terminal"] is True
    missing_type = client.post(url, {**data, "campaign_type": str(uuid4())}, **JSON)
    assert missing_type.status_code == 422
    assert missing_type.json()["terminal"] is False
    assert set(invalid.json()["errors"]) == {"budget", "name", "campaign_type"}
    assert not Campaign.objects.filter(owner=owner).exists()
    with patch("n26.core.views.campaign_settings.record") as analytics:
        saved = endpoint_result(client.post(url, data, **JSON))
        assert endpoint_result(client.post(url, data, **JSON)) == saved
        analytics.assert_called_once()
    campaign = Campaign.objects.get(owner=owner)
    assert saved == {
        "nextUrl": reverse("n26-campaign", args=[campaign.pk]),
        "requestKey": page["requestKey"],
    }
    assert campaign.budget == 0 and campaign.additions.pack == campaign.pack
    assert campaign.events.get().kind == CampaignEvent.Kind.CREATED
    assert ContentPack.objects.filter(owner=owner).count() == 1
    assert client.post(url, {**data, "name": "Another"}, **JSON).status_code == 409
    assert Campaign.objects.filter(owner=owner).count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_setup_cannot_create_a_second_private_pack(owner, campaign_type):
    data = new_campaign(campaign_type)
    url = reverse("n26-create-campaign")
    ready = Barrier(2, timeout=20)

    def submit():
        close_old_connections()
        try:
            browser = Client()
            browser.force_login(User.objects.get(pk=owner.pk))
            ready.wait()
            response = browser.post(url, data, **JSON)
            assert response.status_code == 200
            return response.json()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as workers:
        left, right = [workers.submit(submit) for _ in range(2)]
        assert left.result(timeout=60) == right.result(timeout=60)
    assert Campaign.objects.get(owner=owner).events.count() == 1
    assert ContentPack.objects.filter(owner=owner).count() == 1


def test_oversized_budgets_are_field_errors_before_any_write(
    client, league, campaign_type
):
    create = reverse("n26-create-campaign")
    edit = reverse("n26-edit-campaign", args=[league.pk])
    form = client.get(edit, **JSON).json()
    for url, data in [
        (create, new_campaign(campaign_type)),
        (edit, fields(form, name="Not saved")),
    ]:
        response = client.post(url, {**data, "budget": "2147483648"}, **JSON)
        assert response.status_code == 422
        assert set(response.json()["errors"]) == {"budget"}
    assert Campaign.objects.filter(owner=league.owner).get() == league
    league.refresh_from_db()
    assert league.name == "Ash Gate" and league.budget == 1000
    assert not league.table_command_receipts.exists()


def test_general_returns_the_current_settings_once(client, league, endpoint_result):
    url = reverse("n26-edit-campaign", args=[league.pk])
    form = client.get(url, **JSON).json()
    data = fields(
        form,
        name="  North Gate ",
        budget="",
        starting_from_pool="on",
        summary="<p>Meet here</p>",
    )
    invalid = client.post(
        url,
        {**data, "name": "", "budget": "-2", "summary": '<img src="blob:upload">'},
        **JSON,
    )
    assert invalid.json()["requestKey"] == form["requestKey"]
    assert invalid.json()["terminal"] is True
    assert invalid.status_code == 422 and set(invalid.json()["errors"]) == {
        "budget",
        "name",
        "summary",
    }
    assert league.events.count() == 1
    with patch("n26.core.views.campaign_settings.record") as analytics:
        result = endpoint_result(client.post(url, data, **JSON))
        updated = result["form"]
        assert result["requestKey"] == form["requestKey"] != updated["requestKey"]
        assert updated["revision"] != form["revision"]
        assert updated["name"]["value"] == "North Gate"
        assert updated["budget"]["value"] == ""
        assert updated["startingFromPool"]["checked"]
        assert "Meet here" in updated["summary"]["initialValue"]
        assert client.post(url, {**data, "budget": "300"}, **JSON).status_code == 409
        assert (
            endpoint_result(
                client.post(
                    url, fields(updated, budget="0", starting_from_pool=""), **JSON
                )
            )["form"]["budget"]["value"]
            == "0"
        )
        before = league.events.count()
        retry = endpoint_result(client.post(url, data, **JSON))
        assert (
            retry["form"]["budget"]["value"] == "0"
            and not retry["form"]["startingFromPool"]["checked"]
        )
        assert analytics.call_count == 2 and league.events.count() == before
        assert (
            TableCommandReceipt.objects.filter(
                campaign=league, command="campaign-edit"
            ).count()
            == 2
        )


def test_stale_budget_needs_review_but_new_labels_do_not(client, league):
    url = reverse("n26-edit-campaign", args=[league.pk])
    first = client.get(url, **JSON).json()
    second = client.get(url, **JSON).json()
    with campaign_operation(league, actor=league.owner) as op:
        op.add_label("Side", ["East", "West"])
    assert (
        client.post(
            url, fields(first, budget="750", summary="<p>Details</p>"), **JSON
        ).status_code
        == 200
    )
    response = client.post(url, fields(second, name="Lost draft"), **JSON)
    assert response.status_code == 409
    conflict = response.json()
    assert (
        conflict["code"] == "revision_conflict"
        and conflict["requestKey"] == second["requestKey"]
    )
    assert conflict["current"]["budget"]["value"] == "750" and conflict["summary"]
    assert conflict["current"]["revision"] != second["revision"]
    league.refresh_from_db()
    assert league.name == "Ash Gate" and league.budget == 750
    assert (
        client.post(
            url, fields(conflict["current"], name="Retained draft"), **JSON
        ).status_code
        == 200
    )
    league.refresh_from_db()
    assert league.name == "Retained draft" and league.budget == 750


def test_archive_checks_the_preview_and_recovers_an_archived_campaign(
    client, league, gang_type, endpoint_result
):
    url = reverse("n26-archive-campaign", args=[league.pk])
    original = client.get(url, **JSON).json()["command"]
    gang = found_gang("The Welders", gang_type, owner=league.owner)
    join_campaign(gang, league)
    stale = client.post(
        url,
        {"request_key": original["requestKey"], "revision": original["revision"]},
        **JSON,
    )
    assert stale.status_code == 409 and league.memberships.get().playing
    page = client.get(url, **JSON).json()
    assert "One gang" in page["lead"]
    request = {
        "request_key": page["command"]["requestKey"],
        "revision": page["command"]["revision"],
    }
    with patch("n26.core.views.campaign_settings.record") as analytics:
        result = endpoint_result(client.post(url, request, **JSON))
        assert result == {
            "requestKey": request["request_key"],
            "nextUrl": reverse("n26-campaigns"),
        }
        assert endpoint_result(client.post(url, request, **JSON)) == result
        analytics.assert_called_once()
    league.refresh_from_db()
    assert (
        league.archived
        and league.pack.archived
        and not league.memberships.get().playing
    )
    assert league.events.filter(kind=CampaignEvent.Kind.ARCHIVED).count() == 1
    assert client.get(url, **JSON).status_code == 404
    assert (
        client.post(url, {**request, "request_key": str(uuid4())}, **JSON).status_code
        == 404
    )
    client.force_login(User.objects.create_user("another-owner"))
    assert client.post(url, request, **JSON).status_code == 404


@pytest.mark.parametrize("route", ["n26-edit-campaign", "n26-archive-campaign"])
def test_hidden_from_non_owners_and_protected_from_missing_keys(client, league, route):
    url = reverse(route, args=[league.pk])
    assert client.post(url, {"name": "Not saved"}, **JSON).status_code == 422
    client.force_login(User.objects.create_user("spectator"))
    for tab in ("general", "counters-and-labels", "asset-types"):
        assert client.get(url, {"tab": tab}, **JSON).status_code == 404
    assert (
        client.post(
            url, {"name": "Not saved", "request_key": str(uuid4())}, **JSON
        ).status_code
        == 404
    )
    client.logout()
    assert client.post(url, {}, **JSON).status_code == 401
    assert client.post(reverse("n26-create-campaign"), {}, **JSON).status_code == 401
    league.refresh_from_db()
    assert not league.archived and league.name == "Ash Gate"


def test_more_setup_cards_do_not_add_queries(client, owner, campaign_type):
    url = reverse("n26-create-campaign")
    add_built_in(campaign_type, create_counter("Reputation"), amount=3)
    client.get(url, **JSON)
    with CaptureQueriesContext(connection) as small:
        initial = client.get(url, **JSON).json()["campaignType"]["options"]
    for i in range(7):
        other = create_campaign_type(f"Chapter {i}")
        add_built_in(other, create_counter(f"Influence {i}"), amount=i + 1)
    with CaptureQueriesContext(connection) as large:
        options = client.get(url, **JSON).json()["campaignType"]["options"]
    assert len(options) == len(initial) + 7
    assert any("Influence 6 at 7" in text for c in options for text in c["details"])
    assert len(large) <= len(small)
