"""Campaign form wording and ownership cards remain readable and consistent."""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.forms import AddAssetTypeForm, AddCounterForm, AddLabelForm
from n26.library.authoring import add_asset_type
from n26.library.models import AssetType
from n26.tests.sandbox.actions import found_campaign
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def campaign(client, campaign_type):
    owner = User.objects.create_user("arbitrator")
    client.force_login(owner)
    return found_campaign("Dust Falls", campaign_type, owner=owner)


def page(client, route, campaign):
    response = client.get(reverse(route, args=[campaign.pk]))
    assert response.status_code == 200
    return BeautifulSoup(response.content, "html.parser")


class TestCampaignFormCopy:
    def test_counter_has_a_reputation_example_and_starting_value(
        self, client, campaign
    ):
        form = AddCounterForm()
        assert form.fields["name"].help_text == 'e.g. "Reputation".'
        assert form.fields["opening"].label == "Starting value"
        assert not form.fields["opening"].help_text
        response = client.get(reverse("n26-campaign-add-counter", args=[campaign.pk]))
        text = BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True)
        props = island_props(response, "campaign-addition")
        assert props["kind"] == "counter"
        assert props["lead"] == (
            "A value every gang in the campaign tracks, such as Reputation."
        )
        assert props["name"]["description"] == 'e.g. "Reputation".'
        assert props["submitLabel"] == "Add counter"
        assert props["opening"]["label"] == "Starting value"
        assert props["opening"]["value"] == "0"
        assert props["opening"]["description"] == ""
        assert props["cancelUrl"].endswith("?tab=counters-and-labels")
        assert props["csrfToken"]
        assert props["breadcrumbs"][0]["person"]["name"] == "arbitrator"
        assert "Opening value" not in text
        assert "What every gang starts at." not in text

    def test_label_has_a_faction_example_and_one_sentence_lead(self, client, campaign):
        assert AddLabelForm().fields["name"].help_text == (
            'What the choice is called, e.g. "Faction".'
        )
        response = client.get(reverse("n26-campaign-add-label", args=[campaign.pk]))
        text = BeautifulSoup(response.content, "html.parser").get_text(" ", strip=True)
        props = island_props(response, "campaign-addition")
        assert props["kind"] == "label"
        assert props["lead"] == (
            "An optional set of categories gangs can be placed into, such as factions."
        )
        assert (
            props["name"]["description"] == 'What the choice is called, e.g. "Faction".'
        )
        assert props["submitLabel"] == "Add label"
        assert props["options"]["description"] == (
            'One option per line, e.g. "Law Abiding" then "Outlaw".'
        )
        assert props["sectionTitle"] == "The label"
        assert "Alignment" not in text

    def test_player_action_says_invite(self, client, campaign):
        document = page(client, "n26-campaign", campaign)
        invite = document.find(
            "a", href=reverse("n26-campaign-add-player", args=[campaign.pk])
        )
        assert invite is not None
        assert invite.get_text(" ", strip=True) == "Invite players"


class TestOwnershipCopy:
    def test_new_labels_keep_the_stored_values(self):
        expected = [("held-one-each", "Inherent"), ("pooled", "Transferable")]
        assert AssetType.Ownership.choices == expected
        assert list(AddAssetTypeForm().fields["ownership"].choices) == expected
        for value, label in expected:
            assert AssetType(ownership=value).get_ownership_display() == label

    def test_missing_ownership_names_the_visible_choices(self):
        form = AddAssetTypeForm({"label_singular": "Territory"})
        assert not form.is_valid()
        assert form.errors["ownership"] == ["Select Inherent or Transferable."]

    def test_ownership_cards_get_the_full_descriptions(self, client, campaign):
        response = client.get(
            reverse("n26-campaign-add-asset-type", args=[campaign.pk])
        )
        expected = {
            "pooled": (
                "Transferable",
                "One gang holds it at a time, and it can change hands.",
            ),
            "held-one-each": (
                "Inherent",
                "Each gang that receives an asset owns its own.",
            ),
        }
        props = island_props(response, "campaign-asset-form")
        assert props["radios"]["name"] == "ownership"
        assert {
            option["value"]: (option["label"], option["description"])
            for option in props["radios"]["options"]
        } == expected

    def test_asset_type_cards_get_the_same_labels(self, client, campaign):
        for ownership in AssetType.Ownership:
            add_asset_type(
                campaign.campaign_type,
                f"A long asset type name with {ownership.label.lower()} ownership",
                ownership,
            )
        response = client.get(reverse("n26-campaign-new-asset", args=[campaign.pk]))
        props = island_props(response, "campaign-asset-form")
        assert props["radios"]["name"] == "asset_type"
        radios = props["radios"]["options"]
        assert len(radios) == 2
        for radio in radios:
            asset_type = AssetType.objects.get(pk=radio["value"])
            description = (
                "Owned by one gang at a time and can be transferred."
                if asset_type.is_holding
                else f"Each gang has its own {asset_type.label_singular.lower()}."
            )
            assert radio["description"] == description

    @pytest.mark.parametrize("has_inherent_assets", [False, True])
    def test_assets_empty_state_explains_setup(
        self, client, campaign, has_inherent_assets
    ):
        if has_inherent_assets:
            add_asset_type(
                campaign.campaign_type, "Settlement", AssetType.Ownership.POSSESSION
            )
        document = page(client, "n26-campaign", campaign)
        assets = document.select_one("#assets")
        text = assets.get_text(" ", strip=True)
        assert assets.find("h2").get_text(strip=True) == "Campaign assets"
        heading = assets.find("h2")
        help_host = heading.parent.select_one('[data-react-name="help"]')
        help_props = json.loads(document.find(id=help_host["data-react-props"]).string)
        assert help_props == {
            "label": "About campaign assets",
            "paragraphs": [
                "Track territories and other assets that gangs can claim and transfer."
            ],
        }
        assert help_host.find("details") is not None
        assert "Add an asset type, such as territories." in text
        assert "use selection tables to generate them." in text
        add = assets.find(
            "a", href=reverse("n26-campaign-add-asset-type", args=[campaign.pk])
        )
        assert add.get_text(" ", strip=True) == "Add asset type"
        assert (
            document.find("a", href=reverse("n26-campaign-tables", args=[campaign.pk]))
            is None
        )

    def test_tables_without_any_asset_types(self, client, campaign):
        response = client.get(reverse("n26-campaign-tables", args=[campaign.pk]))
        props = island_props(response, "campaign-tables")
        assert props["emptyState"]["title"] == "No asset types yet"
        assert "Add a transferable asset type" in props["emptyState"]["body"]
        assert props["emptyState"]["addHref"] == reverse(
            "n26-campaign-add-asset-type", args=[campaign.pk]
        )

    def test_tables_empty_state_uses_inherent(self, client, campaign):
        add_asset_type(
            campaign.campaign_type, "Settlement", AssetType.Ownership.POSSESSION
        )
        response = client.get(reverse("n26-campaign-tables", args=[campaign.pk]))
        props = island_props(response, "campaign-tables")
        assert not props["lead"]
        assert props["emptyState"]["title"] == "No transferable asset types"
        assert "inherent" in props["emptyState"]["body"]
        assert props["emptyState"]["addHref"] == reverse(
            "n26-campaign-add-asset-type", args=[campaign.pk]
        )
        assert "possession" not in props["emptyState"]["body"]
