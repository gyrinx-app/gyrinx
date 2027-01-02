"""Detail overview island props for staff authoring pages."""

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.library.authoring import create_category, create_gang_type, create_rule, stage
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def author(client):
    user = User.objects.create_user("author", is_staff=True)
    client.force_login(user)
    return user


def _overview(client, kind, thing):
    return island_props(
        client.get(reverse("authoring-detail", args=[kind, thing.pk])).content,
        "authoring-detail-overview",
    )


class TestTheDetailOverview:
    def test_staff_receive_the_heading_trail_and_siblings(
        self, client, author, default_pack
    ):
        here = create_rule("Lead Ritual")
        other = create_rule("Sump Sense")
        props = _overview(client, "rule", here)

        assert props["title"] == "Lead Ritual"
        assert props["breadcrumbs"] == [
            {"label": "Content management", "href": reverse("authoring-index")},
            {
                "label": "Special rules",
                "href": reverse("authoring-leaf", args=["rule"]),
            },
            {"label": "Lead Ritual"},
        ]
        assert props["switcher"]["menuLabel"] == "Switch to another special rule"
        assert props["switcher"]["hotkey"] == "r"
        assert props["switcher"]["current"] == reverse(
            "authoring-detail", args=["rule", here.pk]
        )
        labels = {item["label"] for item in props["switcher"]["items"]}
        assert {"Lead Ritual", "Sump Sense"} <= labels
        assert props["overview"] is None
        assert other.name == "Sump Sense"

    def test_a_plain_user_is_turned_away(self, client, default_pack):
        rule = create_rule("Lead Ritual")
        client.force_login(User.objects.create_user("reader"))
        response = client.get(reverse("authoring-detail", args=["rule", rule.pk]))
        assert response.status_code == 302
        assert "login" in response["Location"]

    def test_a_staged_kind_embeds_the_put_live_controls(
        self, client, author, default_pack
    ):
        nomads = stage(create_gang_type("Ash Wastes Nomads"))
        props = _overview(client, "gang-type", nomads)
        assert props["staging"]["staged"] is True
        assert props["staging"]["act"] == "put_live"
        assert props["staging"]["submitLabel"] == "Put live"
        assert props["staging"]["badge"] == "Staged"

    def test_a_live_kind_embeds_the_stage_controls(self, client, author, default_pack):
        nomads = create_gang_type("Ash Wastes Nomads")
        props = _overview(client, "gang-type", nomads)
        assert props["staging"]["staged"] is False
        assert props["staging"]["act"] == "stage"
        assert props["staging"]["submitLabel"] == "Stage"
        assert props["staging"]["badge"] == "Live"

    def test_a_kind_that_cannot_be_staged_has_no_staging_controls(
        self, client, author, default_pack
    ):
        combat = create_category("Skills", "Combat")
        props = _overview(client, "category", combat)
        assert props["staging"] is None

    def test_putting_a_row_live_still_posts_to_the_detail_page(
        self, client, author, default_pack
    ):
        from n26.library.models import GangType

        nomads = stage(create_gang_type("Ash Wastes Nomads"))
        response = client.post(
            reverse("authoring-detail", args=["gang-type", nomads.pk]),
            {"act": "put_live"},
            follow=True,
        )
        assert GangType.objects.get(pk=nomads.pk).staged is False
        props = island_props(response.content, "authoring-detail-overview")
        assert props["staging"]["badge"] == "Live"
        assert props["staging"]["act"] == "stage"

    def test_a_nested_asset_breadcrumbs_through_its_campaign_type(
        self, client, author, default_pack
    ):
        from n26.library.authoring import (
            add_asset_type,
            create_asset,
            create_campaign_type,
        )
        from n26.library.models import AssetType

        campaign_type = create_campaign_type("Dominion")
        asset_type = add_asset_type(
            campaign_type, "Territory", AssetType.Ownership.HOLDING
        )
        asset = create_asset("Sump Gate", asset_type)
        props = _overview(client, "asset", asset)
        assert props["breadcrumbs"][1]["href"] == reverse(
            "authoring-leaf", args=["campaign-type"]
        )
        assert props["breadcrumbs"][2]["label"] == "Dominion"
        assert props["breadcrumbs"][-1] == {"label": "Sump Gate"}

    def test_a_fighter_action_offers_the_grant_page(self, client, author, default_pack):
        from n26.library.authoring import create_action

        action = create_action("Take cover", "recruitment")
        props = _overview(client, "action", action)
        assert props["overview"]["kind"] == "action"
        assert props["overview"]["grantUrl"] == reverse(
            "authoring-action-grant", args=[action.pk]
        )
