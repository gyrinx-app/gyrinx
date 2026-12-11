"""The campaign battles page lists every battle past the overview cap."""

import pytest
from bs4 import BeautifulSoup
from django.urls import reverse

from n23.core.models import Battle


def _make_battles(campaign, owner, participant_list, count):
    """Create ``count`` battles in ``campaign`` with a single participant."""
    battles = []
    for i in range(count):
        battle = Battle.objects.create(
            campaign=campaign, mission=f"Mission {i}", owner=owner
        )
        battle.set_participants([participant_list])
        battles.append(battle)
    return battles


def _card(response, battle):
    document = BeautifulSoup(response.content, "html.parser")
    return document.find("a", href=reverse("core:battle", args=[battle.id]))


@pytest.mark.django_db
def test_campaign_battles_page_lists_all_battles(client, user, campaign, make_list):
    """The page renders and links every battle, past the overview cap."""
    client.force_login(user)
    gang = make_list("Gang")
    campaign.lists.add(gang)
    battles = _make_battles(campaign, user, gang, 6)

    response = client.get(reverse("core:campaign-battles", args=[campaign.id]))

    assert response.status_code == 200
    for battle in battles:
        assert _card(response, battle) is not None


@pytest.mark.django_db
def test_campaign_overview_links_to_view_all_battles(client, user, campaign, make_list):
    """The overview links to the battles page once the cap is passed."""
    client.force_login(user)
    gang = make_list("Gang")
    campaign.lists.add(gang)
    _make_battles(campaign, user, gang, 6)

    response = client.get(reverse("core:campaign", args=[campaign.id]))

    assert response.status_code == 200
    assert (
        reverse("core:campaign-battles", args=[campaign.id])
        in response.content.decode()
    )


@pytest.mark.django_db
def test_campaign_battles_page_with_no_battles_lists_none(client, user, campaign):
    client.force_login(user)

    response = client.get(reverse("core:campaign-battles", args=[campaign.id]))

    assert response.status_code == 200
    assert list(response.context["battles"]) == []
    document = BeautifulSoup(response.content, "html.parser")
    assert document.find("a", href=lambda href: href and "/battle/" in href) is None


@pytest.mark.django_db
def test_battle_card_names_participants_and_the_winner(
    client, user, campaign, make_list
):
    """The participant line has no space before the comma, and names the winner."""
    client.force_login(user)
    winner = make_list("Gang A")
    other = make_list("Gang B")
    campaign.lists.add(winner, other)
    battle = Battle.objects.create(campaign=campaign, mission="Mission", owner=user)
    battle.set_participants([winner, other])
    battle.winners.set([winner])

    response = client.get(reverse("core:campaign-battles", args=[campaign.id]))
    card = _card(response, battle)
    line = " ".join(card.find("p").get_text().replace("\xa0", " ").split())

    assert "winner" in line.lower()
    assert line.index("Gang A") < line.lower().index("winner") < line.index(", Gang B")
    assert " ," not in line
    assert card.find("i", attrs={"aria-hidden": "true"}) is not None
