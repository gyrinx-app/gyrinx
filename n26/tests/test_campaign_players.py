"""The Players screen and profile invitations use the same locked commands."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Notification
from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignEvent, CampaignParticipant
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db

JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def players(client, campaign_type):
    owner = User.objects.create_user("arb")
    player = User.objects.create_user("vex")
    campaign = found_campaign("Dust Falls", campaign_type, owner=owner)
    client.force_login(owner)
    url = reverse("n26-campaign-add-player", args=[campaign.pk])
    return owner, player, campaign, url


def invited(campaign, player):
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.invite(player)
    with campaign_operation(campaign, actor=player) as op:
        op.answer_invitation(player, accepted=True)


def test_invite_updates_search_and_replays_once(
    client, players, endpoint_result, django_capture_on_commit_callbacks
):
    owner, player, campaign, url = players
    User.objects.create_user("vexation")
    query = f"{url}?q=vex"
    opened = client.get(f"{query}&invite={player.pk}", **JSON)
    assert "Accept" in opened["Vary"]
    assert "no-store" in opened["Cache-Control"]
    roster = opened.json()
    assert roster["players"] == []
    data = {
        "user": roster["asking"]["id"],
        "message": "  Sunday  ",
        "request_key": roster["asking"]["requestKey"],
    }
    with django_capture_on_commit_callbacks(execute=True):
        for _ in range(2):
            result = endpoint_result(client.post(query, data, **JSON))
            assert result["requestKey"] == data["request_key"]
            assert result["roster"]["query"] == "vex"
            assert [person["note"] for person in result["roster"]["people"]] == [
                "Already asked",
                "",
            ]
            assert [row["state"]["label"] for row in result["roster"]["players"]] == [
                "Invited"
            ]
        assert (
            client.post(query, {**data, "message": "Different"}, **JSON).status_code
            == 409
        )
        assert (
            client.post(
                query, {**data, "request_key": str(uuid4())}, **JSON
            ).status_code
            == 422
        )
    assert campaign.participants.get().message == "Sunday"
    assert (
        campaign.events.filter(kind=CampaignEvent.Kind.INVITED, actor=owner).count()
        == 1
    )
    assert Notification.objects.filter(owner=player).count() == 1
    with campaign_operation(campaign, actor=player) as op:
        op.answer_invitation(player, accepted=False)
    # Replaying the first invitation must not overwrite a later decline.
    retried = endpoint_result(client.post(query, data, **JSON))["roster"]
    assert retried["players"][0]["state"]["label"] == "Declined"
    assert retried["people"][0]["note"] == ""
    endpoint_result(
        client.post(
            query, {**data, "request_key": str(uuid4()), "message": "Next week"}, **JSON
        )
    )
    assert campaign.participants.get().message == "Next week"
    assert campaign.events.filter(kind=CampaignEvent.Kind.INVITED).count() == 2


def test_profile_invite_accepts_both_addresses_once(client, players, endpoint_result):
    _, player, campaign, _ = players
    data = {
        "user": str(player.pk),
        "message": "Welcome",
        "request_key": str(uuid4()),
        "campaign": str(campaign.pk),
    }
    canonical = reverse("n26-invite-user", args=[player.username])
    for url in [
        canonical,
        reverse("n26-invite-user-by-id", args=[player.pk]),
        f"/n26/users/{player.username}/invite/",
    ]:
        assert island_props(client.get(url), "invite-user")["action"] == canonical
        result = endpoint_result(client.post(canonical, data, **JSON))
        assert client.post(url, data, **JSON).json() == result
        assert result["requestKey"] == data["request_key"]
        assert result["nextUrl"] == reverse("n26-campaign", args=[campaign.pk])
    assert campaign.participants.get(user=player).message == "Welcome"
    assert campaign.events.filter(kind=CampaignEvent.Kind.INVITED).count() == 1
    assert client.post(url, {**data, "message": "Changed"}, **JSON).status_code == 409


def test_profile_rejects_unavailable_choices_and_reassigned_names(
    client, players, campaign_type
):
    _, player, campaign, _ = players
    other = found_campaign("Hidden", campaign_type, owner=player)
    url = reverse("n26-invite-user", args=[player.username])
    data = {"user": str(player.pk), "request_key": str(uuid4())}
    for choice in ["", "invalid", str(other.pk)]:
        response = client.post(url, {**data, "campaign": choice}, **JSON)
        assert response.status_code == 422
        assert "campaign" in response.json()["errors"]
        assert other.name not in response.content.decode()
    player.username = "renamed"
    player.save()
    User.objects.create_user("vex")
    assert (
        client.post(url, {**data, "campaign": str(campaign.pk)}, **JSON).status_code
        == 422
    )
    assert not CampaignParticipant.objects.exists()


@pytest.mark.parametrize("choice", ["keep", "remove"])
def test_remove_updates_roster_once(
    client, players, gang_type, choice, endpoint_result
):
    owner, player, campaign, url = players
    invited(campaign, player)
    gang = found_gang("Rust Kings", gang_type, owner=player)
    join_campaign(gang, campaign)
    page = client.get(f"{url}?q=vex&remove={player.pk}", **JSON).json()["removing"]
    assert page["choice"]["items"] == [gang.name]
    assert page["choice"]["options"][0]["checked"]
    data = {
        "gangs": choice,
        "request_key": page["command"]["requestKey"],
        "revision": page["command"]["revision"],
    }
    command = page["action"]
    result = endpoint_result(client.post(f"{command}?roster=1&q=vex", data, **JSON))
    assert result["roster"]["players"] == []
    assert result["roster"]["people"][0]["note"] == ""
    assert not campaign.participants.exists()
    assert campaign.memberships.get(gang=gang).playing == (choice == "keep")
    # Removing an earlier participation must never remove the replacement.
    invited(campaign, player)
    retry = endpoint_result(client.post(command, data, **JSON))
    assert retry["nextUrl"] == url
    assert campaign.participants.get().state == CampaignParticipant.State.ACCEPTED
    assert (
        campaign.events.filter(
            kind=CampaignEvent.Kind.PLAYER_REMOVED, actor=owner
        ).count()
        == 1
    )
    opposite = "remove" if choice == "keep" else "keep"
    assert client.post(command, {**data, "gangs": opposite}, **JSON).status_code == 409


def test_removal_requires_the_same_participation_and_gangs(client, players, gang_type):
    owner, player, campaign, url = players
    invited(campaign, player)
    command = reverse("n26-campaign-remove-player", args=[campaign.pk, player.pk])
    page = island_props(client.get(command), "confirm-action")
    data = {
        "request_key": page["command"]["requestKey"],
        "gangs": "remove",
        "revision": page["command"]["revision"],
    }
    assert client.post(command, {**data, "gangs": "unknown"}, **JSON).status_code == 422
    gang = found_gang("New arrival", gang_type, owner=player)
    join_campaign(gang, campaign)
    stale = client.post(command, data, **JSON)
    assert stale.status_code == 409
    assert "changed" in stale.json()["errors"]["__all__"][0]
    assert campaign.memberships.get(gang=gang).playing
    fresh = client.get(f"{url}?remove={player.pk}", **JSON).json()["removing"][
        "command"
    ]
    with campaign_operation(campaign, actor=owner) as op:
        op.remove_player(campaign.participants.get())
    invited(campaign, player)
    assert (
        client.post(
            command, {**data, "revision": fresh["revision"]}, **JSON
        ).status_code
        == 409
    )
    assert campaign.participants.exists()
    assert campaign.memberships.get(gang=gang).playing


def test_commands_require_an_owner_active_account_and_key(client, players):
    owner, player, campaign, url = players
    data = {"user": str(player.pk), "request_key": str(uuid4())}
    for value in ("", "bad"):
        assert (
            client.post(url, {**data, "request_key": value}, **JSON).status_code == 422
        )
    for target in ("missing", "1" * 60, str(owner.pk)):
        assert client.post(url, {**data, "user": target}, **JSON).status_code == 422
    invalid = client.post(url, {**data, "message": "invalid\x00text"}, **JSON)
    assert invalid.status_code == 422
    assert invalid.json()["errors"]["message"]
    client.logout()
    assert client.post(url, data, **JSON).status_code == 401
    client.force_login(player)
    assert client.get(url, **JSON).status_code == 404
    assert client.post(url, data, **JSON).status_code == 404
    client.force_login(owner)
    player.is_active = False
    player.save()
    assert client.post(url, data, **JSON).status_code == 422
    assert not campaign.participants.exists()


def test_json_search_query_count_is_independent_of_roster_and_results(client, players):
    owner, player, campaign, url = players

    def count():
        with CaptureQueriesContext(connection) as queries:
            response = client.get(f"{url}?q=vex&remove={player.pk}", **JSON)
            assert response.status_code == 200
        return len(queries), len(response.json()["people"])

    with campaign_operation(campaign, actor=owner) as op:
        op.invite(player)
    count()
    small, one = count()
    with campaign_operation(campaign, actor=owner) as op:
        for i in range(12):
            op.invite(User.objects.create_user(f"vex-{i}"))
    large, limit = count()
    assert (one, limit) == (1, 10)
    assert large == small


@pytest.mark.parametrize("surface", ["profile", "roster", "number"])
def test_replay_survives_a_renamed_or_deactivated_account(client, players, surface):
    _, player, campaign, roster = players
    url = {
        "roster": roster,
        "profile": reverse("n26-invite-user", args=[player.username]),
        "number": reverse("n26-invite-user-by-id", args=[player.pk]),
    }[surface]
    data = {
        "request_key": str(uuid4()),
        "user": str(player.pk),
        "campaign": str(campaign.pk),
        "message": "Welcome",
    }
    first = client.post(url, data, **JSON).json()
    player.username = "renamed"
    player.is_active = False
    player.save()
    User.objects.create_user("vex")
    result = client.post(url, data, **JSON)
    assert result.status_code == 200
    assert result.json()["requestKey"] == first["requestKey"]
    assert campaign.participants.get().user_id == player.pk
    assert campaign.events.filter(kind=CampaignEvent.Kind.INVITED).count() == 1
    assert (
        client.post(url, {**data, "request_key": str(uuid4())}, **JSON).status_code
        == 422
    )
