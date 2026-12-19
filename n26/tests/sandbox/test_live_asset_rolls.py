"""Roll from the campaign sheet, including retries after an uncertain response."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.apps import apps
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import close_old_connections, connection
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignEvent
from n26.library.core_campaign import CAMPAIGN_TYPE
from n26.library.models import AssetTable, CampaignType, Dice
from n26.library.territory_table import TABLE, seed_territory_table
from n26.tests.sandbox.actions import (
    found_campaign,
    found_gang,
    join_campaign,
    remove_from_campaign,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def campaign(client, default_pack):
    seed_territory_table(apps)
    owner = User.objects.create_user("arbitrator")
    client.force_login(owner)
    return found_campaign(
        "Dust Falls", CampaignType.objects.get(name=CAMPAIGN_TYPE), owner=owner
    )


@pytest.fixture
def gang(campaign, gang_type):
    gang = found_gang(
        "Dockside Runners", gang_type, owner=User.objects.create_user("player")
    )
    join_campaign(gang, campaign)
    return gang


def editor(client, campaign, gang=None):
    base = reverse("n26-campaign", args=[campaign.pk])
    territory = str(
        campaign.campaign_type.asset_types.get(label_singular="Territory").pk
    )
    query = (
        {"starting": str(gang.pk), "type": territory} if gang else {"roll": territory}
    )
    response = client.get(base, query, **JSON)
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert "Accept" in response.headers["Vary"]
    return response.json()["prompt"]


def fields(page, *, table=None, count="1", rolled=""):
    option = next(t for t in page["tables"] if t["value"] == (table or page["table"]))
    return {
        "type": page["assetType"],
        "gang": page["gangId"],
        "request_key": page["requestKey"],
        "revision": option["revision"],
        "table": option["value"],
        "count": count if page["count"] else "",
        "rolled": rolled,
        "avoid_duplicates": "",
    }


def events(campaign):
    return campaign.events.filter(kind=CampaignEvent.Kind.ASSET_ROLLED)


def test_pool_batch_returns_the_saved_draws_and_live_sections(
    client, campaign, gang, endpoint_result
):
    page = editor(client, campaign)
    assert page["kind"] == "pool"
    assert page["count"]["value"] == "3"
    assert len(page["tables"][0]["faces"]) == 36
    assert "17" not in page["tables"][0]["faces"]
    payload = {**fields(page, count="4"), "avoid_duplicates": "on"}
    url = page["action"] + "?asset_group=holder&asset_sort=-income&sort=-name"
    response = client.post(url, payload, **JSON)
    data = endpoint_result(response)
    assert not list(get_messages(response.wsgi_request))
    assert data["requestKey"] == payload["request_key"]
    result = data["result"]
    assert len(result["draws"]) == 4
    names = {draw["name"] for draw in result["draws"]}
    assert len(names) == 4
    assert names == {str(asset) for asset in campaign.campaign_assets.all()}
    assert "asset_group=holder" in result["again"]
    assert "roll=" + page["assetType"] in result["again"]
    repeat = client.get(result["again"], **JSON).json()["prompt"]
    assert repeat["requestKey"] != payload["request_key"]
    assert repeat["table"] == payload["table"]
    assert repeat["count"]["value"] == "4"
    assert repeat["rolled"]["value"] == ""
    assert repeat["avoidDuplicates"]["checked"]
    assert str(gang.pk) in result["nextGang"]["href"]
    changes = data["changes"]
    assert changes["gangs"]["sort"] == "-name"
    inventory = next(t for t in changes["assets"] if t["typeId"] == page["assetType"])
    assert (inventory["group"], inventory["sort"]) == ("holder", "-income")
    assert len(inventory["entries"]) == 4
    assert inventory["holdingCount"] == "0 held, 4 unclaimed"
    assert changes["activity"]["acts"]
    assert "items" in changes["setup"]
    assert client.get(result["href"], **JSON).json()["result"] == result
    assert island_props(client.get(result["href"]), "campaign-roll")["result"] == result
    again = client.post(url, payload, **JSON).json()
    assert again["result"] == result
    assert "already saved" in again["notice"]
    assert client.post(url, {**payload, "count": "2"}, **JSON).status_code == 409
    assert events(campaign).count() == campaign.campaign_assets.count() == 4


@pytest.mark.parametrize("target", ["../missing", "a" * 37, "α"])
def test_malformed_starting_link_keeps_the_campaign_accessible(
    client, campaign, target
):
    path = reverse("n26-campaign", args=[campaign.pk])
    query = {
        "starting": target,
        "type": str(
            campaign.campaign_type.asset_types.get(label_singular="Territory").pk
        ),
    }
    html = client.get(path, query)
    assert html.status_code == 200
    dialog = client.get(path, query, **JSON)
    assert dialog.status_code == 200
    for manager in (island_props(html, "campaign-roll"), dialog.json()):
        assert manager["unavailable"]
        assert manager["prompt"] is None
        assert manager["action"] == ""


def test_starting_allocation_replays_after_the_action_disappears(
    client, campaign, gang, endpoint_result
):
    table = AssetTable.objects.get(name=TABLE)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        holding = op.roll_asset(table, rolled=34).campaign_asset
        op.set_starting_from_pool(True)
    page = editor(client, campaign, gang)
    assert page["allocating"] and page["poolHref"] and not page["avoidDuplicates"]
    choice = page["tables"][0]
    assert choice["availableCount"] == 1
    assert choice["faces"]["34"] == {"name": str(holding), "available": True}
    assert choice["faces"]["11"]["available"] is False
    payload = fields(page, rolled="34")
    result = endpoint_result(client.post(page["action"], payload, **JSON))
    holding.refresh_from_db()
    assert holding.holder.gang == gang
    assert result["result"]["draws"] == [{"name": str(holding), "face": 34}]
    assert result["result"]["manual"]
    assert result["result"]["nextGang"] is None
    (row,) = result["changes"]["gangs"]["gangs"]
    assert row["assets"] and row["rolls"] == []
    assert result["changes"]["assets"][0]["entries"][0]["holderId"] == str(gang.pk)
    fresh = client.get(page["href"], **JSON).json()
    assert fresh["prompt"] is None and fresh["action"] == page["action"]
    assert (
        client.post(fresh["action"], payload, **JSON).json()["result"]
        == result["result"]
    )
    assert (
        client.post(
            page["action"], {**payload, "request_key": str(uuid4())}, **JSON
        ).status_code
        == 409
    )
    assert events(campaign).count() == 2
    assert campaign.campaign_assets.count() == 1


def test_changing_pool_availability_needs_review_and_a_new_key(client, campaign, gang):
    table = AssetTable.objects.get(name=TABLE)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.set_starting_from_pool(True)
    page = editor(client, campaign, gang)
    payload = fields(page, rolled="34")
    with campaign_operation(campaign, actor=campaign.owner) as op:
        holding = op.roll_asset(table, rolled=34).campaign_asset
    refused = client.post(page["action"], payload, **JSON)
    assert refused.status_code == 409
    latest = refused.json()["prompt"]
    assert latest["tables"][0]["availableCount"] == 1
    assert latest["requestKey"] != page["requestKey"]
    holding.refresh_from_db()
    assert holding.holder is None
    assert (
        client.post(page["action"], fields(latest, rolled="34"), **JSON).status_code
        == 200
    )


def test_rejoining_does_not_make_an_old_starting_roll_valid(client, campaign, gang):
    page = editor(client, campaign, gang)
    remove_from_campaign(gang, campaign)
    join_campaign(gang, campaign)
    response = client.post(page["action"], fields(page, rolled="34"), **JSON)
    assert response.status_code == 409
    assert response.json()["recorded"]
    assert not campaign.campaign_assets.exists()


def test_refused_roll_stays_refused_when_the_table_is_restored(client, campaign):
    standard = AssetTable.objects.get(name=TABLE)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        custom = op.create_table(standard.asset_type, "Dockside", dice="d6")
        op.add_table_entry(custom, standard.entries.first().asset, roll_low=1)
        op.open_table(custom)
    page = editor(client, campaign)
    target = next(t for t in page["tables"] if t["value"] == str(custom.pk))
    assert target["faces"]["2"] is None
    payload = fields(page, table=target["value"], rolled="1")
    with campaign_operation(campaign, actor=campaign.owner) as op:
        added = op.add_table_entry(custom, standard.entries.last().asset, roll_low=2)
    assert client.post(page["action"], payload, **JSON).status_code == 409
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.remove_table_entry(added)
    assert client.post(page["action"], payload, **JSON).status_code == 409
    assert not events(campaign).exists()
    fresh = editor(client, campaign)
    assert (
        client.post(
            page["action"], fields(fresh, table=target["value"], rolled="1"), **JSON
        ).status_code
        == 200
    )


@pytest.mark.parametrize(
    ("invalid", "field"),
    [
        ({"rolled": "17"}, "rolled"),
        ({"count": "0"}, "count"),
        ({"count": "2", "rolled": "34"}, "rolled"),
        ({"count": "100", "avoid_duplicates": "on"}, "count"),
    ],
)
def test_invalid_roll_reports_the_control_and_preserves_the_original_failure(
    client, campaign, invalid, field
):
    page = editor(client, campaign)
    payload = {**fields(page), **invalid}
    response = client.post(page["action"], payload, **JSON)
    assert response.status_code == 422
    problem = response.json()
    assert problem["errors"][field]
    assert problem["recorded"]
    assert problem["prompt"]["requestKey"] != page["requestKey"]
    assert (
        client.post(page["action"], payload, **JSON).json()["errors"]
        == problem["errors"]
    )
    assert not events(campaign).exists()
    assert (
        client.post(
            page["action"], fields(problem["prompt"], rolled="34"), **JSON
        ).status_code
        == 200
    )
    assert events(campaign).count() == 1


def test_a_partial_batch_rolls_back_before_recording_the_failure(
    client, campaign, monkeypatch
):
    draws = iter((34, 99))
    monkeypatch.setattr(Dice, "roll", lambda dice, rng=None: next(draws))
    page = editor(client, campaign)
    payload = fields(page, count="2")
    for _ in range(2):
        response = client.post(page["action"], payload, **JSON)
        assert response.status_code == 422
        assert "99" in response.json()["errors"]["__all__"][0]
    assert not campaign.campaign_assets.exists()
    assert not events(campaign).exists()
    assert campaign.table_command_receipts.count() == 1


def test_missing_or_bad_tokens_do_not_generate_a_new_roll(client, campaign):
    page = editor(client, campaign)
    payload = fields(page, rolled="34")
    for key, value in [("request_key", ""), ("request_key", "bad"), ("revision", "")]:
        assert (
            client.post(page["action"], {**payload, key: value}, **JSON).status_code
            == 422
        )
    payload.pop("request_key")
    payload.pop("revision")
    client.post(page["action"], payload)
    assert not campaign.campaign_assets.exists()
    assert not campaign.table_command_receipts.exists()


def test_read_write_and_replay_are_arbitrator_only(client, campaign, gang):
    page = editor(client, campaign)
    payload = fields(page, rolled="34")
    result = client.post(page["action"], payload, **JSON).json()["result"]
    client.force_login(gang.owner)
    assert client.get(page["href"], **JSON).status_code == 404
    assert client.get(result["href"], **JSON).status_code == 404
    assert client.post(page["action"], payload, **JSON).status_code == 404
    assert client.post(page["action"], fields(page), **JSON).status_code == 404
    assert Client().post(page["action"], payload, **JSON).status_code == 401
    assert events(campaign).count() == 1


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same_request", [True, False])
def test_simultaneous_rolls_commit_once(client, campaign, gang, same_request):
    page = editor(client, campaign, None if same_request else gang)
    left = fields(page, rolled="34")
    right = (
        left if same_request else fields(editor(client, campaign, gang), rolled="11")
    )
    ready = Barrier(2, timeout=15)

    def submit(payload):
        close_old_connections()
        try:
            browser = Client()
            browser.force_login(User.objects.get(pk=campaign.owner_id))
            ready.wait()
            return browser.post(page["action"], payload, **JSON).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [left, right]))
    assert sorted(results) == ([200, 200] if same_request else [200, 409])
    assert events(campaign).count() == campaign.campaign_assets.count() == 1


def test_more_holdings_and_gangs_do_not_add_per_row_reads(client, campaign, gang):
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.set_starting_from_pool(True)

    def measure():
        with CaptureQueriesContext(connection) as queries:
            prompt = editor(client, campaign, gang)
        return len(queries), prompt["tables"][0]["availableCount"]

    table = AssetTable.objects.get(name=TABLE)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.roll_asset(table, rolled=34)
    small, count = measure()
    assert count == 1
    for i in range(5):
        join_campaign(
            found_gang(f"Others {i}", gang.gang_type, owner=gang.owner), campaign
        )
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.roll_assets(table, count=10, request_key=uuid4())
    large, count = measure()
    assert count == 11
    assert large <= small


def test_allocating_an_edited_copy_requires_a_fresh_preview(client, campaign, gang):
    table = AssetTable.objects.get(name=TABLE)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        first = op.roll_asset(table, rolled=34).campaign_asset
        op.roll_asset(table, rolled=34)
        op.set_starting_from_pool(True)
        op.edit_asset(first, name="The Boneyard")
    page = editor(client, campaign, gang)
    option = page["tables"][0]
    assert option["availableCount"] == 2
    assert option["faces"]["34"]["name"] == "The Boneyard"
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.edit_asset(first, name="Graveyard")
    response = client.post(page["action"], fields(page, rolled="34"), **JSON)
    assert response.status_code == 409
    fresh = response.json()["prompt"]
    assert fresh["tables"][0]["faces"]["34"]["name"] == "Graveyard"
    assert fresh["tables"][0]["availableCount"] == 2
    assert not campaign.campaign_assets.exclude(holder=None).exists()
    result = client.post(page["action"], fields(fresh, rolled="34"), **JSON).json()
    assert result["result"]["draws"] == [{"face": 34, "name": "Graveyard"}]
    first.refresh_from_db()
    assert first.holder.gang == gang


def test_plain_form_validates_the_selected_table_snapshot_and_replays_once(
    client, campaign
):
    from bs4 import BeautifulSoup

    page = editor(client, campaign)
    form = BeautifulSoup(client.get(page["href"]).content, "html.parser").select_one(
        '[data-react-name="campaign-roll"] form'
    )
    assert form["action"] == page["action"]
    payload = {
        item["name"]: item["value"]
        for item in form.select('input[type="hidden"][name]')
    }
    payload.update(count="1", rolled="34")
    revision = "revision_" + page["table"]
    assert payload[revision] == page["tables"][0]["revision"]
    assert client.post(page["action"], {**payload, revision: "old"}).status_code == 302
    assert not events(campaign).exists()
    payload["request_key"] = page["requestKey"]
    for _ in range(2):
        assert client.post(page["action"], payload).status_code == 302
    assert events(campaign).count() == 1
    assert campaign.campaign_assets.count() == 1


def test_a_repeated_native_field_refusal_survives_the_redirect(client, campaign):
    page = editor(client, campaign)
    data = fields(page, rolled="17")
    for _ in range(2):
        response = client.post(page["action"], data)
        assert response.status_code == 302
        assert (
            "cannot roll 17" in next(iter(get_messages(response.wsgi_request))).message
        )
    assert not events(campaign).exists()
