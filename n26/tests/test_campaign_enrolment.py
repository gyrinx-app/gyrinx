"""Campaign replies, enrolment and departure share their writes with native forms."""

from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Notification
from n26.core.campaigns import campaign_operation
from n26.core.models import Assignment, CampaignEvent, CampaignParticipant, LedgerEvent
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign, tally
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def table(client, campaign_type):
    owner = User.objects.create_user("arb")
    player = User.objects.create_user("vex")
    campaign = found_campaign("Ash Gates", campaign_type, owner=owner, budget=1000)
    with campaign_operation(campaign, actor=owner) as op:
        op.invite(player, message="Friday night")
    client.force_login(player)
    return campaign, player


def accept(campaign, player):
    with campaign_operation(campaign, actor=player) as op:
        op.answer_invitation(player, accepted=True)


def answer_data(row, answer):
    return {
        "request_key": row["requestKey"],
        "revision": row["revision"],
        "answer": answer,
    }


@pytest.mark.parametrize("answer", ["accept", "decline"])
def test_reply_to_invitation(
    client, table, answer, endpoint_result, django_capture_on_commit_callbacks
):
    campaign, player = table
    detail = reverse("n26-campaign", args=[campaign.pk])
    panels = [
        island_props(client.get(reverse("n26-dashboard")), "dashboard-tabs"),
        island_props(client.get(reverse("n26-campaigns")), "campaign-invitations"),
        island_props(client.get(detail), "campaign-invitations"),
    ]
    assert panels[-1]["campaign"]
    row = panels[0]["invitations"][0]
    for panel in panels:
        invitation = panel["invitations"][0]
        assert invitation["revision"] == row["revision"]
        assert invitation["message"] == "Friday night"
        assert invitation["answerHref"] == row["answerHref"]
    data = {**answer_data(row, answer), "next": "https://elsewhere.example/"}
    with django_capture_on_commit_callbacks(execute=True):
        for _ in range(2):
            result = endpoint_result(client.post(row["answerHref"], data, **JSON))
            assert result["requestKey"] == row["requestKey"]
            assert result["answer"] == answer
            assert result["nextUrl"] == (
                detail if answer == "accept" else reverse("n26-campaigns")
            )
    assert Notification.objects.filter(owner=campaign.owner).count() == 1
    assert campaign.events.filter(actor=player, batch=row["requestKey"]).count() == 1
    state = CampaignParticipant.State
    assert campaign.participants.get().state == (
        state.ACCEPTED if answer == "accept" else state.DECLINED
    )
    contrary = "decline" if answer == "accept" else "accept"
    assert (
        client.post(row["answerHref"], {**data, "answer": contrary}, **JSON).status_code
        == 409
    )
    assert (
        client.post(
            row["answerHref"],
            answer_data(panels[1]["invitations"][0], contrary),
            **JSON,
        ).status_code
        == 409
    )


@pytest.mark.parametrize("surface", ["dashboard", "campaigns", "campaign"])
@pytest.mark.parametrize("answer", ["accept", "decline"])
def test_retrying_a_native_reply_recognises_the_first_answer(
    client, table, surface, answer
):
    campaign, player = table
    detail = reverse("n26-campaign", args=[campaign.pk])
    url = {
        "dashboard": reverse("n26-dashboard") + "?tab=Campaigns",
        "campaigns": reverse("n26-campaigns"),
        "campaign": detail,
    }[surface]
    page = client.get(url)
    island = "dashboard-tabs" if surface == "dashboard" else "campaign-invitations"
    row = island_props(page, island)["invitations"][0]
    form = BeautifulSoup(page.content, "html.parser").find(
        "form", action=row["answerHref"]
    )
    assert form is not None
    data = {
        field["name"]: field["value"] for field in form.select("input[type=hidden]")
    }
    assert data["request_key"] == row["requestKey"]
    assert data["revision"] == row["revision"]
    data["answer"] = answer
    for _ in range(2):
        response = client.post(form["action"], data)
        assert response.url == (detail if answer == "accept" else url)
    feedback = list(get_messages(response.wsgi_request))
    assert "already" in str(feedback[-1])
    assert campaign.events.filter(actor=player, batch=row["requestKey"]).count() == 1


def test_a_new_invitation_cannot_be_answered_by_an_earlier_form(client, table):
    campaign, player = table
    row = island_props(client.get(reverse("n26-campaigns")), "campaign-invitations")[
        "invitations"
    ][0]
    url = row["answerHref"]
    client.force_login(campaign.owner)
    assert client.post(url, answer_data(row, "accept"), **JSON).status_code == 404
    client.force_login(player)
    data = answer_data(row, "decline")
    assert client.post(url, data, **JSON).status_code == 200
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.invite(player, message="Different invitation")
    assert client.post(url, data, **JSON).status_code == 200
    assert (
        client.post(url, {**data, "request_key": str(uuid4())}, **JSON).status_code
        == 409
    )
    assert (
        client.post(url, {"answer": "accept", "revision": row["revision"]}).status_code
        == 302
    )
    assert campaign.participants.get().waiting


def join_data(picker, gang):
    row = next(row for row in picker["gangs"] if row["pk"] == str(gang.pk))
    return {
        "gang": row["pk"],
        "revision": row["revision"],
        "request_key": picker["requestKey"],
    }


def command(page):
    return {
        "request_key": page["command"]["requestKey"],
        "revision": page["command"]["revision"],
    }


def test_arbitrator_reviews_a_changed_budget_before_adding_a_players_gang(
    client, table, gang_type
):
    campaign, player = table
    accept(campaign, player)
    client.force_login(campaign.owner)
    gang = found_gang("Dust Riders", gang_type, owner=player)
    url = reverse("n26-campaign-add-gang", args=[campaign.pk])
    picker = client.get(url, **JSON).json()
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.set_budget(800)
    assert client.post(url, join_data(picker, gang), **JSON).status_code == 409
    assert not campaign.memberships.exists()
    current = client.get(url, **JSON).json()
    assert client.post(url, join_data(current, gang), **JSON).status_code == 200
    gang.refresh_from_db()
    assert gang.starting_credits == gang.credits == 800


def test_add_gang_updates_picker_once(client, table, gang_type, endpoint_result):
    campaign, player = table
    accept(campaign, player)
    first = found_gang("Slag Kings", gang_type, owner=player, budget=1500)
    other = found_gang("Wild Cats", gang_type, owner=player)
    url = reverse("n26-campaign-add-gang", args=[campaign.pk])
    picker = island_props(client.get(url), "campaign-gang-picker")
    data = join_data(picker, first)
    for _ in range(2):
        result = endpoint_result(client.post(url, data, **JSON))
        assert result["requestKey"] == picker["requestKey"]
        assert result["picker"]["requestKey"] != picker["requestKey"]
        assert "over the budget" in result["warnings"][0]
        row = next(
            row for row in result["picker"]["gangs"] if row["pk"] == str(first.pk)
        )
        assert row["playing"]
        assert row["removeHref"] == reverse(
            "n26-campaign-remove-gang", args=[campaign.pk, first.pk]
        )
    assert campaign.memberships.count() == 1
    assert (
        LedgerEvent.objects.filter(
            gang=first,
            request_key=data["request_key"],
            kind=LedgerEvent.Kind.JOINED_CAMPAIGN,
        ).count()
        == 1
    )
    assert client.post(url, join_data(picker, other), **JSON).status_code == 409
    assert (
        client.post(url, {**data, "request_key": str(uuid4())}, **JSON).status_code
        == 409
    )
    for _ in range(2):
        second = endpoint_result(
            client.post(url, join_data(result["picker"], other), **JSON)
        )
        assert not second["warnings"]
        row = next(
            row for row in second["picker"]["gangs"] if row["pk"] == str(other.pk)
        )
        assert not row["unlimited"] and not row["budgetHref"]
    other.refresh_from_db()
    assert other.starting_credits == other.credits == 1000
    event = LedgerEvent.objects.get(gang=other, kind=LedgerEvent.Kind.BUDGET_SET)
    assert event.campaign == campaign and event.actor == player
    assert event.request_key is None
    assert campaign.memberships.count() == 2
    with campaign_operation(campaign, actor=player) as op:
        op.remove_gang(campaign.memberships.get(gang=first))
    assert client.post(url, data, **JSON).status_code == 200
    assert not campaign.memberships.filter(gang=first, left__isnull=True).exists()


@pytest.mark.parametrize("picker", [True, False])
def test_remove_gang_once(client, table, gang_type, endpoint_result, picker):
    campaign, player = table
    accept(campaign, player)
    gang = found_gang("Slag Kings", gang_type, owner=player)
    member = join_campaign(gang, campaign)
    url = reverse("n26-campaign-remove-gang", args=[campaign.pk, gang.pk])
    page = (
        client.get(url, **JSON).json()
        if picker
        else island_props(client.get(url), "confirm-action")
    )
    assert page["action"] == url
    data = command(page)
    target = url + "?picker=1" if picker else url
    for _ in range(2):
        result = endpoint_result(client.post(target, data, **JSON))
        assert result["requestKey"] == data["request_key"]
        if picker:
            assert not result["picker"]["gangs"][0]["playing"]
            assert not result["picker"]["gangs"][0]["removeHref"]
        else:
            assert result["nextUrl"] == reverse("n26-campaign", args=[campaign.pk])
    member.refresh_from_db()
    assert member.left is not None
    assert (
        LedgerEvent.objects.filter(
            gang=gang, kind=LedgerEvent.Kind.LEFT_CAMPAIGN
        ).count()
        == 1
    )
    second = join_campaign(gang, campaign)
    assert client.post(target, data, **JSON).status_code == 200
    assert (
        client.post(target, {**data, "request_key": str(uuid4())}, **JSON).status_code
        == 409
    )
    assert campaign.memberships.get(left__isnull=True) == second


def test_leave_once(client, table, gang_type, endpoint_result):
    campaign, player = table
    accept(campaign, player)
    first = found_gang("Slag Kings", gang_type, owner=player)
    join_campaign(first, campaign)
    url = reverse("n26-leave-campaign", args=[campaign.pk])
    earlier = command(island_props(client.get(url), "confirm-action"))
    other = found_gang("Wild Cats", gang_type, owner=player)
    join_campaign(other, campaign)
    assert client.post(url, earlier, **JSON).status_code == 409
    assert campaign.memberships.filter(left__isnull=True).count() == 2
    page = island_props(client.get(url), "confirm-action")
    data = command(page)
    for _ in range(2):
        result = endpoint_result(client.post(url, data, **JSON))
        assert result["nextUrl"] == reverse("n26-campaign", args=[campaign.pk])
    assert not campaign.memberships.filter(left__isnull=True).exists()
    assert not campaign.participants.filter(user=player).exists()
    assert campaign.events.filter(kind=CampaignEvent.Kind.PLAYER_LEFT).count() == 1
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.invite(player)
    accept(campaign, player)
    assert client.post(url, data, **JSON).status_code == 200
    assert (
        client.post(url, {**data, "request_key": str(uuid4())}, **JSON).status_code
        == 409
    )
    assert campaign.participants.get().state == CampaignParticipant.State.ACCEPTED


def test_picker_rechecks_authority_and_bounds_the_query_count(client, table, gang_type):
    campaign, player = table
    gang = found_gang("Player gang", gang_type, owner=player)
    owners_gang = found_gang("Arbitrator gang", gang_type, owner=campaign.owner)
    url = reverse("n26-campaign-add-gang", args=[campaign.pk])
    assert client.get(url, **JSON).status_code == 404
    accept(campaign, player)
    picker = client.get(url, **JSON).json()
    assert len(picker["gangs"]) == 1
    assert (
        client.post(
            url, {**join_data(picker, gang), "gang": str(owners_gang.pk)}, **JSON
        ).status_code
        == 422
    )
    client.force_login(campaign.owner)

    def count():
        with CaptureQueriesContext(connection) as queries:
            response = client.get(url, **JSON)
            assert response.status_code == 200
            assert "Accept" in response["Vary"]
            assert "no-store" in response["Cache-Control"]
        return len(queries), len(response.json()["gangs"])

    # Warm the same badge and account caches for both measurements.
    count()
    before, offered = count()
    assert offered == 2
    for i in range(6):
        found_gang(f"Another {i}", gang_type, owner=player)
    after, offered = count()
    assert after <= before
    assert offered == 8
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.remove_player(campaign.participants.get())
    client.force_login(player)
    assert client.post(url, join_data(picker, gang), **JSON).status_code == 404
    client.logout()
    assert client.post(url, join_data(picker, gang), **JSON).status_code == 401
    assert not campaign.memberships.exists()


def test_removal_requires_the_current_loss_preview(client, table, gang_type):
    campaign, player = table
    accept(campaign, player)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        counter = op.add_counter("Fuel", opening=7)
    gang = found_gang("Kings", gang_type, owner=player)
    member = join_campaign(gang, campaign)
    url = reverse("n26-campaign-remove-gang", args=[campaign.pk, gang.pk])
    before = command(client.get(url, **JSON).json())
    tally(Assignment.objects.get(gang_root=gang, counter=counter, archived=False), 1)
    assert client.post(url, before, **JSON).status_code == 409
    assert campaign.memberships.get(left__isnull=True) == member
    page = client.get(url, **JSON).json()
    assert "Fuel" in str(page["sections"])
    client.force_login(User.objects.create_user("outsider"))
    assert client.get(url, **JSON).status_code == 404
    assert client.post(url, command(page), **JSON).status_code == 404
    assert campaign.memberships.get(left__isnull=True) == member


def test_invalid_choices_get_field_errors_and_no_receipt(client, table, gang_type):
    campaign, player = table
    accept(campaign, player)
    gang = found_gang("Slag Kings", gang_type, owner=player)
    url = reverse("n26-campaign-add-gang", args=[campaign.pk])
    data = join_data(client.get(url, **JSON).json(), gang)
    for value in ("", "invalid"):
        invalid = client.post(url, {**data, "gang": value}, **JSON)
        assert invalid.status_code == 422
        assert invalid.json()["errors"]["gang"]
    assert not LedgerEvent.objects.filter(request_key=data["request_key"]).exists()
    assert client.post(url, data, **JSON).status_code == 200
