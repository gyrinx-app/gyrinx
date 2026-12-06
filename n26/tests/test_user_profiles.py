"""Public account links and the seam into campaign invitations."""

from urllib.parse import unquote

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.browse import browse
from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignParticipant
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.tests.sandbox.actions import (
    buy,
    create_collection,
    create_weapon,
    found_campaign,
    found_gang,
    hire_with_option,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def people(client):
    arbitrator = User.objects.create_user("arbitrator")
    player = User.objects.create_user(
        "public-player",
        email="private@example.com",
        first_name="Private",
        last_name="Name",
    )
    stranger = User.objects.create_user("other-arbitrator")
    client.force_login(arbitrator)
    return arbitrator, player, stranger


def test_public_profile_shows_gang_links_without_account_or_campaign_details(
    client, people, gang_type, campaign_type
):
    _, player, _ = people
    gang = found_gang("Rust Kings", gang_type, owner=player)
    archived = found_gang("Hidden archive", gang_type, owner=player)
    with operation(archived, actor=player) as op:
        op.archive_gang()
    found_campaign("Private campaign name", campaign_type, owner=player)
    client.logout()
    response = client.get(
        reverse("user-profile", args=[player.username]), {"tab": "n26"}
    )
    assert response.status_code == 200
    html = response.content.decode()
    soup = BeautifulSoup(html, "html.parser")
    assert soup.find("a", href=reverse("n26-gang", args=[gang.pk]))
    for hidden in [
        player.email,
        "Private Name",
        "Hidden archive",
        "Private campaign name",
        "Invite to N26 campaign",
    ]:
        assert hidden not in html


def test_public_gang_wealth_includes_models_credits_and_stashed_equipment(
    client, people, gang_type, make_profile
):
    _, player, _ = people
    gang = found_gang("Equipped gang", gang_type, owner=player)
    hire_with_option(gang, make_profile("Leader", price=135), "Leader")
    equipment = create_collection(
        "Equipment",
        entries=[(create_weapon("Spare weapon"), {"price_override": 65})],
    )
    buy(gang.stash, next(browse(equipment).all_lines()))
    cash = found_gang("Gang with credits", gang_type, owner=player, budget=1234)
    client.logout()
    response = client.get(
        reverse("user-profile", args=[player.username]), {"tab": "n26"}
    )
    wealths = {
        entry.name: entry.wealth for entry in response.context["sections"][0].entries
    }
    assert wealths == {gang.name: 200, cash.name: 1234}
    html = response.content.decode()
    assert "200¢" in html
    assert "1234¢" in html
    entries = {entry.name: entry for entry in response.context["sections"][0].entries}
    sheet = entries[gang.name].sheet
    assert (
        sheet.model_count,
        sheet.rating,
        sheet.credits,
        sheet.stash_rating,
        sheet.wealth,
    ) == (1, 135, 0, 65, 200)
    soup = BeautifulSoup(html, "html.parser")
    assert soup.select_one("[data-profile-placeholder]")
    assert len(soup.select("[data-profile-entries] [data-record-row]")) == 2
    assert not soup.select("[data-profile-entries] [data-react-name='action-menu']")
    assert_reconciled(gang)
    assert_reconciled(cash)


@pytest.mark.parametrize("edition", ["n23", "n26"])
def test_profile_drawer_uses_n26_navigation_and_the_viewers_own_gangs(
    client, people, gang_type, edition
):
    viewer, player, _ = people
    own = found_gang("Viewer's gang", gang_type, owner=viewer)
    archived = found_gang("Viewer's archived gang", gang_type, owner=viewer)
    with operation(archived, actor=viewer) as op:
        op.archive_gang()
    response = client.get(
        reverse("user-profile", args=[player.username]), {"tab": edition}
    )
    soup = BeautifulSoup(response.content, "html.parser")
    dice = soup.find("a", attrs={"aria-label": "Dice roller"})
    assert dice["href"] == reverse("core:dice")
    assert dice.find("svg") is not None
    assert soup.find("a", href=reverse("n26-gangs")) is not None
    assert soup.find("a", href=reverse("n26-campaigns")) is not None
    assert soup.find("a", href=reverse("n26-gang", args=[own.pk])) is not None
    assert soup.find("a", href=reverse("n26-gang", args=[archived.pk])) is None
    assert (
        soup.find("h2", string=lambda text: text and text.strip() == "Your gangs")
        is not None
    )
    assert soup.find("a", href=reverse("authoring-index")) is None
    client.logout()
    public = client.get(
        reverse("user-profile", args=[player.username]), {"tab": edition}
    )
    public_soup = BeautifulSoup(public.content, "html.parser")
    assert (
        public_soup.find(
            "h2", string=lambda text: text and text.strip() == "Your gangs"
        )
        is None
    )
    assert public_soup.find("a", href=reverse("n26-gang", args=[own.pk])) is None


@pytest.mark.parametrize("edition", ["n23", "n26"])
def test_campaign_invitation_entry_is_available_on_either_profile_tab(
    client, people, campaign_type, edition
):
    arbitrator, player, _ = people
    found_campaign("Available league", campaign_type, owner=arbitrator)
    response = client.get(
        reverse("user-profile", args=[player.username]), {"tab": edition}
    )
    soup = BeautifulSoup(response.content, "html.parser")
    invitation = soup.find("a", href=reverse("n26-invite-user", args=[player.username]))
    assert invitation is not None
    assert invitation.get_text(strip=True) == "Invite to N26 campaign"


@pytest.mark.parametrize("viewer", ["owner", "visitor", "anonymous"])
def test_profile_campaigns_follow_read_access_and_include_accepted_places(
    client, people, campaign_type, viewer
):
    arbitrator, player, _ = people
    owned = found_campaign("Owned league", campaign_type, owner=player)
    joined = found_campaign("Joined league", campaign_type, owner=arbitrator)
    pending = found_campaign("Pending league", campaign_type, owner=arbitrator)
    declined = found_campaign("Declined league", campaign_type, owner=arbitrator)
    archived = found_campaign("Archived league", campaign_type, owner=player)
    for campaign in (joined, pending, declined):
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.invite(player)
    with campaign_operation(joined, actor=player) as op:
        op.answer_invitation(player, accepted=True)
    with campaign_operation(declined, actor=player) as op:
        op.answer_invitation(player, accepted=False)
    with campaign_operation(archived, actor=player) as op:
        op.archive()
    if viewer == "owner":
        client.force_login(player)
    elif viewer == "anonymous":
        client.logout()
    response = client.get(
        reverse("user-profile", args=[player.username]),
        {"tab": "n26", "category": "campaigns"},
    )
    assert response.status_code == 200
    sections = {section.title: section for section in response.context["sections"]}
    if viewer == "anonymous":
        assert "Campaigns" not in sections
        html = response.content.decode()
        assert owned.name not in html
        assert joined.name not in html
        return
    campaigns = sections["Campaigns"]
    assert [entry.name for entry in campaigns.entries] == [joined.name, owned.name]
    assert all(entry.detail == campaign_type.name for entry in campaigns.entries)
    assert all(entry.state == "Pre-campaign" for entry in campaigns.entries)
    assert campaigns.add_href == (
        reverse("n26-create-campaign") if viewer == "owner" else ""
    )
    soup = BeautifulSoup(response.content, "html.parser")
    for campaign in (joined, owned):
        assert soup.find("a", href=reverse("n26-campaign", args=[campaign.pk]))
    for campaign in (pending, declined, archived):
        assert soup.find("a", href=reverse("n26-campaign", args=[campaign.pk])) is None


def test_campaign_username_opens_the_named_public_profile(
    client, people, campaign_type, gang_type
):
    arbitrator, _, _ = people
    gang = found_gang("Profile gang", gang_type, owner=arbitrator)
    drawn = BeautifulSoup(
        client.get(reverse("n26-gang", args=[gang.pk])).content, "html.parser"
    )
    assert drawn.find("a", href=reverse("user-profile", args=[arbitrator.username]))
    campaign = found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    soup = BeautifulSoup(
        client.get(reverse("n26-campaign", args=[campaign.pk])).content, "html.parser"
    )
    profile_links = soup.find_all(
        "a", href=reverse("user-profile", args=[arbitrator.username])
    )
    assert profile_links
    assert all(
        link.get_text(" ", strip=True).startswith("arbitrator")
        for link in profile_links
    )
    assert not soup.select("button a")


def test_the_campaign_choice_sends_the_invitation_and_message_in_one_submission(
    client, people, campaign_type
):
    arbitrator, player, stranger = people
    first = found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    second = found_campaign("Sump league", campaign_type, owner=arbitrator)
    other = found_campaign("Other campaign", campaign_type, owner=stranger)
    response = client.get(reverse("n26-invite-user", args=[player.username]))
    values = {option["value"] for option in response.context["options"]}
    assert values == {str(first.pk), str(second.pk)}
    assert other.name not in response.content.decode()
    assert not CampaignParticipant.objects.filter(user=player).exists()
    assert 'name="message"' in response.content.decode()
    response = client.post(
        reverse("n26-invite-user", args=[player.username]),
        {"campaign": str(second.pk), "message": "Join the league."},
    )
    assert response.url == reverse("n26-campaign", args=[second.pk])
    invitation = CampaignParticipant.objects.get(campaign=second, user=player)
    assert invitation.state == CampaignParticipant.State.INVITED
    assert invitation.message == "Join the league."


def test_pending_and_accepted_memberships_explain_why_they_are_not_offered(
    client, people, campaign_type
):
    arbitrator, player, _ = people
    pending = found_campaign("Pending league", campaign_type, owner=arbitrator)
    joined = found_campaign("Joined league", campaign_type, owner=arbitrator)
    declined = found_campaign("Declined league", campaign_type, owner=arbitrator)
    for campaign in [pending, joined, declined]:
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.invite(player)
    with campaign_operation(joined, actor=player) as op:
        op.answer_invitation(player, accepted=True)
    with campaign_operation(declined, actor=player) as op:
        op.answer_invitation(player, accepted=False)
    response = client.get(reverse("n26-invite-user", args=[player.username]))
    assert {item["value"] for item in response.context["options"]} == {str(declined.pk)}
    assert {item["status"] for item in response.context["existing"]} == {
        "Invitation pending",
        "Already playing",
    }
    response = client.post(
        reverse("n26-invite-user", args=[player.username]),
        {"campaign": str(pending.pk)},
    )
    assert response.status_code == 200
    assert (
        pending.participants.get(user=player).state == CampaignParticipant.State.INVITED
    )


def test_a_forged_campaign_choice_cannot_open_somebody_elses_invitation(
    client, people, campaign_type
):
    arbitrator, player, stranger = people
    found_campaign("Own league", campaign_type, owner=arbitrator)
    other = found_campaign("Other league", campaign_type, owner=stranger)
    response = client.post(
        reverse("n26-invite-user", args=[player.username]), {"campaign": str(other.pk)}
    )
    assert response.status_code == 200
    assert "Select one of your available campaigns." in response.content.decode()
    assert other.name not in response.content.decode()
    assert not other.participants.exists()


def test_invitation_entry_asks_visitors_to_sign_in(client, people):
    _, player, _ = people
    client.logout()
    assert (
        client.get(reverse("n26-invite-user", args=[player.username])).status_code
        == 302
    )
    assert (
        client.get(reverse("user-profile", args=[player.username])).status_code == 200
    )


def test_profiles_do_not_show_inactive_accounts(client, people):
    _, player, _ = people
    player.is_active = False
    player.save()
    assert (
        client.get(reverse("user-profile", args=[player.username])).status_code == 404
    )


def test_more_gangs_and_campaigns_do_not_add_queries(
    client, people, gang_type, campaign_type
):
    arbitrator, player, _ = people
    found_gang("Rust Kings", gang_type, owner=player)
    found_campaign("First league", campaign_type, owner=arbitrator)
    found_campaign("First player league", campaign_type, owner=player)
    paths = [
        reverse("user-profile", args=[player.username]) + "?tab=n26",
        reverse("n26-invite-user", args=[player.username]),
    ]

    def counts():
        sizes = []
        for path in paths:
            client.get(path)
            with CaptureQueriesContext(connection) as queries:
                assert client.get(path).status_code == 200
            sizes.append(len(queries))
        return sizes

    small = counts()
    for number in range(8):
        found_gang(f"Gang {number}", gang_type, owner=player)
        found_gang(f"Viewer gang {number}", gang_type, owner=arbitrator)
        found_campaign(f"League {number}", campaign_type, owner=arbitrator)
        found_campaign(f"Player league {number}", campaign_type, owner=player)
    assert counts() == small


@pytest.mark.parametrize(
    "username", ["Upper.Player+tag@example.com", "12345", "Joueur-é", "@player"]
)
def test_profile_and_invitation_urls_use_the_whole_username(
    client, people, campaign_type, username
):
    arbitrator, _, _ = people
    player = User.objects.create_user(username)
    found_campaign("Available league", campaign_type, owner=arbitrator)
    profile = reverse("user-profile", args=[username])
    assert unquote(profile) == f"/user/@{username}/"
    assert client.get(profile).context["person"] == player
    assert client.get(profile.lower()).context["person"] == player
    invitation = reverse("n26-invite-user", args=[username])
    response = client.get(invitation)
    assert response.status_code == 200
    assert response.context["person"] == player


def test_an_invalid_campaign_keeps_the_invitation_message(
    client, people, campaign_type
):
    arbitrator, player, _ = people
    found_campaign("Available league", campaign_type, owner=arbitrator)
    response = client.post(
        reverse("n26-invite-user", args=[player.username]),
        {"campaign": "", "message": "Bring your gang."},
    )
    assert response.status_code == 200
    assert response.context["form"]["message"].value() == "Bring your gang."
    assert not CampaignParticipant.objects.filter(user=player).exists()


def test_the_invitation_message_starts_empty_and_keeps_only_the_submitted_text(
    client, people, campaign_type
):
    arbitrator, target, _ = people
    found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    client.force_login(arbitrator)
    url = reverse("n26-invite-user", args=[target.username])
    response = client.get(url)
    assert (
        BeautifulSoup(response.content, "html.parser")
        .find("textarea", {"name": "message"})
        .get_text()
        == ""
    )
    response = client.post(
        url, {"campaign": "", "message": "  Test <message>\ncontinued  "}
    )
    assert (
        BeautifulSoup(response.content, "html.parser")
        .find("textarea", {"name": "message"})
        .get_text()
        == "  Test <message>\ncontinued  "
    )


@pytest.mark.parametrize("route", ["user-profile", "n26-invite-user"])
def test_exact_username_wins_and_ambiguous_case_fallback_is_not_found(
    client, people, route
):
    lower = User.objects.create_user("alice")
    upper = User.objects.create_user("Alice")
    for person in [lower, upper]:
        response = client.get(reverse(route, args=[person.username]))
        assert response.status_code == 200
        assert response.context["person"] == person
    assert client.get(reverse(route, args=["ALICE"])).status_code == 404


def test_numeric_username_and_legacy_id_links_target_different_accounts(
    client, people, campaign_type
):
    arbitrator, original, _ = people
    numeric = User.objects.create_user(str(original.pk))
    campaign = found_campaign("Legacy league", campaign_type, owner=arbitrator)
    legacy = reverse("n26-user-profile-by-id", args=[original.pk])
    response = client.get(legacy)
    assert response.status_code == 302
    assert (
        response.url == reverse("user-profile", args=[original.username]) + "?tab=n26"
    )
    assert (
        client.get(reverse("user-profile", args=[numeric.username])).context["person"]
        == numeric
    )
    invitation = reverse("n26-invite-user-by-id", args=[original.pk])
    assert client.get(invitation).context["person"] == original
    response = client.post(
        invitation, {"campaign": str(campaign.pk), "message": "Join us"}
    )
    assert response.status_code == 302
    assert CampaignParticipant.objects.get(campaign=campaign).user == original
    assert (
        client.get(reverse("n26-invite-user", args=[numeric.username])).context[
            "person"
        ]
        == numeric
    )


def test_profile_gang_sorting_uses_n26_wealth_and_modification_times(
    client, people, gang_type
):
    _, player, _ = people
    found_gang("Zulu", gang_type, owner=player, budget=1500)
    found_gang("Alpha", gang_type, owner=player, budget=900)
    url = reverse("user-profile", args=[player.username])
    for sort, first in (("name", "Alpha"), ("modified", "Alpha"), ("wealth", "Zulu")):
        response = client.get(url, {"tab": "n26", "sort": sort})
        assert response.context["page"].object_list[0].name == first


@pytest.mark.parametrize("role", ["arbitrator", "administrator"])
def test_profile_actions_match_the_viewers_actual_role(
    client, people, campaign_type, role
):
    viewer, player, _ = people
    if role == "administrator":
        viewer.is_staff = True
        viewer.is_superuser = True
        viewer.save(update_fields=["is_staff", "is_superuser"])
    found_campaign("Viewer's league", campaign_type, owner=viewer)
    response = client.get(
        reverse("user-profile", args=[player.username]), {"tab": "n26"}
    )
    page = BeautifulSoup(response.content, "html.parser")
    invitation = page.find("a", href=reverse("n26-invite-user", args=[player.username]))
    assert invitation.get_text(strip=True) == "Invite to N26 campaign"
    impersonate = page.find(
        "form", action=reverse("core:impersonate-start", args=[player.pk])
    )
    assert bool(impersonate) == (role == "administrator")
    assert not page.select('[data-react-name="profile-settings"]')


def test_both_n26_record_types_can_be_pinned_without_revealing_archives(
    client, people, gang_type, campaign_type
):
    from gyrinx.accounts.models import ProfilePin

    _, player, _ = people
    gang = found_gang("Pin this gang", gang_type, owner=player)
    campaign = found_campaign("Pin this campaign", campaign_type, owner=player)
    client.force_login(player)
    for kind, record in (
        ("gang", gang),
        ("campaign", campaign),
    ):
        response = client.post(
            reverse("profile-pin", args=[player.username]),
            {
                "edition": "n26",
                "record_key": f"{kind}:{record.pk}",
                "pinned": "true",
            },
            follow=True,
        )
        assert response.status_code == 200
        assert response.context["page"].object_list[0].pinned
    assert ProfilePin.objects.filter(profile__user=player, edition="n26").count() == 2
    with operation(gang, actor=player) as op:
        op.archive_gang()
    response = client.get(
        reverse("user-profile", args=[player.username]),
        {"tab": "n26", "category": "gangs"},
    )
    assert not response.context["page"].object_list
