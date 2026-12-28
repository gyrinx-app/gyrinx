"""An owner edits their own campaign label from the live, sorted table."""

from urllib.parse import urlencode
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation, own_additions
from n26.core.models import ModelChoiceReceipt
from n26.library import authoring
from n26.tests.sandbox.actions import choose, found_campaign, found_gang, join_campaign
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def setup(campaign_type, gang_type):
    arbitrator = User.objects.create_user("arb")
    player = User.objects.create_user("player")
    campaign = found_campaign("Rust Harbour", campaign_type, owner=arbitrator)
    with campaign_operation(campaign, actor=arbitrator) as op:
        label = op.add_label("Allegiance", ["Loyal", "Rebel"])
    gang = found_gang("Sump Hounds", gang_type, owner=player)
    join_campaign(gang, campaign)
    return arbitrator, player, campaign, gang, label


def label_editor(client, setup, *, grouped=True):
    _, player, campaign, _, _ = setup
    client.force_login(player)
    base = reverse("n26-campaign", args=[campaign.pk])
    sheet = island_props(client.get(base), "campaign-gangs")
    label = sheet["labels"][0]["token"]
    back = (
        base
        + "?"
        + urlencode(
            {
                "group": label if grouped else "",
                "sort": "-wealth",
                "asset_group": "holder",
                "asset_sort": "income",
            }
        )
        + "#gangs"
    )
    href = sheet["gangs"][0]["labelHrefs"][0]
    query = {"return": back, "dialog": "campaign", "display": "table"}
    response = client.get(href, query, **JSON)
    assert response.status_code == 200
    assert "Accept" in response["Vary"] and "no-store" in response["Cache-Control"]
    page = response.json()
    assert page["back"] == back
    return href + "?" + urlencode(query), page, label


def label_data(page, name):
    option = next(
        item
        for group in page["offer"]["groups"]
        for item in group["options"]
        if item["name"] == name
    )
    return {
        "request_key": page["requestKey"],
        "revision": page["revision"],
        "returning": page["back"],
        "thing": option["key"],
        "act": "choose",
    }


@pytest.mark.parametrize("grouped", [True, False])
def test_campaign_table_label_updates_the_group_once(
    client, setup, grouped, endpoint_result
):
    _, player, campaign, gang, _ = setup
    href, page, label = label_editor(client, setup, grouped=grouped)
    assert page["gangName"] == gang.name and page["title"] == "Allegiance"
    data = label_data(page, "Loyal")
    command = page["commandHref"]
    for thing in ["", "missing"]:
        invalid = client.post(command, {**data, "thing": thing}, **JSON)
        assert invalid.status_code == 422 and invalid.json()["errors"]["thing"]
    for _ in range(2):
        response = client.post(command, data, **JSON)
        result = endpoint_result(response)
        assert result["requestKey"] == data["request_key"]
        assert not list(get_messages(response.wsgi_request))
        table = result["table"]
        assert table["group"] == (label if grouped else "")
        assert table["sort"] == "-wealth"
        assert "asset_group=holder" in table["href"]
        assert table["gangs"][0]["labels"] == ["Loyal"]
        assert table["gangs"][0]["sortValues"][label] == "loyal"
    receipt = ModelChoiceReceipt.objects.get(gang=gang, actor=player)
    assert str(receipt.request_key) == data["request_key"]
    after = client.get(href, **JSON).json()
    assert after["revision"] != page["revision"]
    assert (
        next(
            item["name"]
            for item in after["offer"]["groups"][0]["options"]
            if item["current"]
        )
        == "Loyal"
    )
    assert client.post(command, label_data(page, "Rebel"), **JSON).status_code == 409
    assert client.post(command, label_data(after, "Rebel"), **JSON).status_code == 200
    replay = client.post(command, data, **JSON).json()
    assert replay["table"]["gangs"][0]["labels"] == ["Rebel"]
    assert campaign.memberships.filter(gang=gang, left__isnull=True).exists()


def test_only_the_gang_owner_sees_or_changes_a_campaign_label(client, setup):
    arbitrator, _, campaign, _, _ = setup
    href, page, _ = label_editor(client, setup)
    data = label_data(page, "Rebel")
    for user in [arbitrator, User.objects.create_user("spectator")]:
        client.force_login(user)
        table = island_props(
            client.get(reverse("n26-campaign", args=[campaign.pk])),
            "campaign-gangs",
        )
        assert not table["gangs"][0]["labelHrefs"]
        assert client.get(href, **JSON).status_code == 404
        assert client.post(page["commandHref"], data, **JSON).status_code == 404
    client.logout()
    assert client.post(page["commandHref"], data, **JSON).status_code == 401


def test_an_older_label_form_cannot_replace_a_new_choice_or_restore_an_archive(
    client, setup
):
    arbitrator, _, campaign, _, _ = setup
    href, page, _ = label_editor(client, setup)
    old = client.get(href, **JSON).json()
    cmd = page["commandHref"]
    assert client.post(cmd, label_data(page, "Rebel"), **JSON).status_code == 200
    stale = client.post(cmd, label_data(old, "Loyal"), **JSON)
    assert stale.status_code == 409
    assert stale.json()["table"]["gangs"][0]["labels"] == ["Rebel"]
    latest = client.get(href, **JSON).json()
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.archive_label(own_additions(campaign, "slot").get())
    archived = client.post(cmd, label_data(latest, "Loyal"), **JSON)
    assert archived.status_code == 409
    assert archived.json()["table"]["group"] == ""
    assert archived.json()["table"]["labels"] == []


def test_multiple_picks_can_be_added_and_removed_from_the_table(client, setup):
    authoring.revise(setup[4], min_picks=0, max_picks=3)
    href, page, _ = label_editor(client, setup)
    assert page["offer"]["takesSeveral"]
    for act, name in [("choose", "Loyal"), ("choose", "Rebel"), ("remove", "Loyal")]:
        data = {**label_data(page, name), "act": act}
        response = client.post(page["commandHref"], data, **JSON)
        assert response.status_code == 200 and "table" in response.json()
        page = client.get(href, **JSON).json()
    assert response.json()["table"]["gangs"][0]["labels"] == ["Rebel"]


def test_editing_a_label_does_not_touch_the_gangs_own_question_with_the_same_name(
    client, gang_type, campaign_type
):
    kind = authoring.create_slot_type("Allegiance")
    guild = authoring.create_pickable("Guild", kind)
    options = authoring.create_picklist("House", kind, members=[guild])
    house = authoring.create_slot(
        "House allegiance", kind, options, label="Allegiance", position=100
    )
    authoring.add_built_in(gang_type, house)
    player = User.objects.create_user("participant")
    campaign = found_campaign("Rust Harbour", campaign_type, owner=player)
    with campaign_operation(campaign, actor=player) as op:
        label = op.add_label("Allegiance", ["Loyal", "Rebel"])
    gang = found_gang("Sump Hounds", gang_type, owner=player)
    join_campaign(gang, campaign)
    own = gang.assignments.get(slot=house, archived=False)
    choose(own, guild)
    _, page, _ = label_editor(client, (player, player, campaign, gang, label))
    result = client.post(page["commandHref"], label_data(page, "Rebel"), **JSON)
    assert result.json()["table"]["gangs"][0]["labels"] == ["Rebel"]
    assert gang.assignments.get(chosen_for=own, archived=False).pickable_id == guild.pk


def test_the_table_refresh_uses_the_same_queries_for_seven_gangs_as_for_one(
    client, setup, gang_type
):
    _, player, campaign, _, _ = setup
    url, _, _ = label_editor(client, setup)

    def save(name):
        page = client.get(url, **JSON).json()
        with CaptureQueriesContext(connection) as queries:
            response = client.post(page["commandHref"], label_data(page, name), **JSON)
            assert response.status_code == 200
        return len(queries), len(response.json()["table"]["gangs"])

    save("Rebel")
    few, count = save("Loyal")
    assert count == 1
    for number in range(6):
        join_campaign(found_gang(f"Others {number}", gang_type, owner=player), campaign)
    many, count = save("Rebel")
    assert count == 7
    assert many <= few


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("duplicate", [True, False])
def test_concurrent_replies_apply_once_or_report_a_changed_label(
    client, setup, duplicate
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections
    from django.test import Client

    _, player, _, gang, _ = setup
    href, page, _ = label_editor(client, setup)
    left = label_data(page, "Loyal")
    right = left if duplicate else label_data(client.get(href, **JSON).json(), "Rebel")
    ready = Barrier(2, timeout=10)

    def submit(data):
        close_old_connections()
        try:
            browser = Client()
            browser.force_login(User.objects.get(pk=player.pk))
            ready.wait()
            return browser.post(
                page["commandHref"], data, HTTP_ACCEPT="application/json"
            ).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, [left, right]))
    assert sorted(results) == ([200, 200] if duplicate else [200, 409])
    assert (
        ModelChoiceReceipt.objects.filter(gang=gang, result__outcome="saved").count()
        == 1
    )
    assert (
        gang.assignments.filter(chosen_for__slot=setup[4], archived=False).count() == 1
    )


def test_a_new_label_becomes_editable_only_when_delivered_to_the_gang(
    client, setup, task_queue
):
    from gyrinx.site.models import Availability, FeatureFlag
    from n26.flags import BUILT_IN_PROPAGATION

    arbitrator, player, campaign, gang, _ = setup
    FeatureFlag.objects.create(
        slug=BUILT_IN_PROPAGATION,
        name="Built-in propagation",
        availability=Availability.EVERYONE,
    )
    base = reverse("n26-campaign", args=[campaign.pk])
    edit = reverse("n26-edit-campaign", args=[campaign.pk]) + "?tab=counters-and-labels"
    client.force_login(arbitrator)
    form = client.get(edit, **JSON).json()["label"]
    data = {
        "request_key": form["requestKey"],
        "name": "District",
        "options": "Docks\nCanal",
    }
    with task_queue.capture():
        response = client.post(form["action"] + "?settings=1", data, **JSON)
        assert response.status_code == 200

    def district():
        table = island_props(client.get(base), "campaign-gangs")
        index = next(
            i for i, label in enumerate(table["labels"]) if label["label"] == "District"
        )
        return table["gangs"][0]["labelHrefs"][index]

    client.force_login(player)
    assert district() == ""
    task_queue.deliver_all()
    href = district()
    assert href
    page = client.get(
        href, {"return": base, "dialog": "campaign", "display": "table"}, **JSON
    ).json()
    assert page["gangName"] == gang.name
    saved = client.post(page["commandHref"], label_data(page, "Docks"), **JSON)
    assert saved.status_code == 200
    assert "Docks" in saved.json()["table"]["gangs"][0]["labels"]


def test_sheet_choice_is_returned_once_without_a_table(client, setup, endpoint_result):
    _, player, _, gang, _ = setup
    client.force_login(player)
    sheet = reverse("n26-gang-sheet-data", args=[gang.pk])

    def choice():
        rows = client.get(sheet, **JSON).json()["campaign"]["rows"]
        return next(row["parts"][0] for row in rows if row["label"] == "Allegiance")

    before = choice()
    page = client.get(before["control"]["href"] + "&display=sheet", **JSON).json()
    data = label_data(page, "Loyal")
    for _ in range(2):
        saved = endpoint_result(client.post(page["commandHref"], data, **JSON))
        assert saved["requestKey"] == page["requestKey"]
        assert saved["notice"] and "table" not in saved and "nextUrl" not in saved
    assert choice()["value"] == "Loyal"
    stale = label_data(page, "Rebel")
    stale["request_key"] = str(uuid4())
    assert client.post(page["commandHref"], stale, **JSON).status_code == 409
    assert choice()["value"] == "Loyal"


def test_native_dismissal_returns_to_the_selected_card(client, setup):
    _, owner, _, gang, _ = setup
    client.force_login(owner)
    at = reverse("n26-gang", args=[gang.pk])
    page = BeautifulSoup(client.get(at).content, "html.parser")
    form = page.select_one(
        '#n26-campaign-state form:has(button[aria-label="Dismiss Allegiance"])'
    )
    back = form.select_one('input[name="back"]')["value"]
    assert back == at + "#campaign"
    response = client.post(form["action"], {"back": back})
    assert response.url == back


def test_sheet_dismissal_removes_only_the_selected_offer(
    client, setup, endpoint_result
):
    _, player, _, gang, _ = setup
    client.force_login(player)
    at = reverse("n26-gang", args=[gang.pk])

    def remaining():
        return client.get(
            reverse("n26-gang-sheet-data", args=[gang.pk]), **JSON
        ).json()["campaign"]["rows"]

    choice = next(
        row["parts"][0] for row in remaining() if row["label"] == "Allegiance"
    )
    data = {"back": at, "source": "sheet", "request_key": str(uuid4())}
    for _ in range(2):
        saved = endpoint_result(
            client.post(choice["control"]["dismissHref"], data, **JSON)
        )
        assert saved["requestKey"] == data["request_key"]
        assert saved["notice"]
    assert all(row["label"] != "Allegiance" for row in remaining())
