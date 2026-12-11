"""Selecting campaign holdings and retrying a submitted batch."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import CampaignAsset, CampaignEvent
from n26.library.authoring import add_asset_type, create_asset
from n26.library.models import AssetType
from n26.tests.sandbox.actions import found_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def batch(client, campaign_type):
    owner = User.objects.create_user("batch-arbitrator")
    campaign = found_campaign("Batch review", campaign_type, owner=owner)
    kind = add_asset_type(
        campaign_type,
        "Territory",
        AssetType.Ownership.HOLDING,
        label_plural="Territories",
    )
    assets = [create_asset("Old Ruins", kind), create_asset("Market", kind)]
    client.force_login(owner)
    return campaign, kind, assets


def post(client, batch, *, accept="text/html", **changes):
    campaign, kind, assets = batch
    return client.post(
        reverse("n26-campaign-add-asset", args=[campaign.pk]) + f"?type={kind.pk}",
        {
            "asset": [str(asset.pk) for asset in assets],
            "request_key": str(uuid4()),
            **changes,
        },
        HTTP_ACCEPT=accept,
    )


@pytest.mark.parametrize(
    "route",
    [
        "n26-campaign-add-asset",
        "n26-campaign-new-asset",
        "n26-campaign-add-asset-type",
        "n26-campaign-grouping",
    ],
)
def test_campaign_editor_returns_a_json_sign_in_refusal(client, batch, route):
    campaign, _, _ = batch
    client.logout()
    url = reverse(route, args=[campaign.pk])
    refused = client.post(url, HTTP_ACCEPT="application/json")
    assert refused.status_code == 401
    assert "Sign in" in refused.json()["error"]
    assert client.post(url).status_code == 302


class TestBatchSelection:
    @pytest.mark.parametrize(
        "changes,field,label",
        [
            ({"asset": []}, "asset", "Assets"),
            ({"name": "Both places"}, "name", "Name in this campaign"),
            ({"income": "-1"}, "income", "Income override"),
        ],
    )
    def test_json_and_native_validation_refuse_the_same_batch(
        self, client, batch, changes, field, label
    ):
        campaign, _, _ = batch
        before = campaign.events.count()
        native = post(client, batch, **changes)
        assert native.status_code == 200
        errors = list(native.context["form"].errors[field])
        command = post(client, batch, accept="application/json", **changes)
        assert command.status_code == 422
        assert command.json()["errors"][field] == [
            f"{label}: {error}" for error in errors
        ]
        assert not campaign.campaign_assets.exists()
        assert campaign.events.count() == before

    def test_the_selected_assets_are_added_together_and_unclaimed(
        self, client, batch, endpoint_result
    ):
        response = post(client, batch, accept="application/json")
        assert endpoint_result(response)["nextUrl"].endswith("#assets")
        campaign, _, assets = batch
        holdings = list(CampaignAsset.objects.filter(campaign=campaign))
        assert {holding.asset_id for holding in holdings} == {
            asset.pk for asset in assets
        }
        assert all(holding.holder_id is None for holding in holdings)
        events = CampaignEvent.objects.filter(
            campaign=campaign, kind=CampaignEvent.Kind.ASSET_ADDED
        )
        assert events.count() == 2
        assert len(set(events.values_list("batch", flat=True))) == 1

    def test_correcting_a_legacy_form_keeps_a_batch_key_through_archive_and_retry(
        self, client, batch
    ):
        from uuid import UUID

        campaign, _, assets = batch
        url = reverse("n26-campaign-add-asset", args=[campaign.pk])
        invalid = client.post(url, {"name": "Missing selection"})
        key = invalid.context["asset_form"]["requestKey"]
        assert UUID(key)
        fields = {"asset": [str(a.pk) for a in assets]}
        refused = client.post(url, fields, HTTP_ACCEPT="application/json")
        assert refused.status_code == 422 and "request_key" in refused.json()["errors"]
        assert not campaign.campaign_assets.exists()
        fields["request_key"] = key
        saved = client.post(url, fields, HTTP_ACCEPT="application/json")
        assert saved.status_code == 200
        assets[0].archived = True
        assets[0].save(update_fields=["archived"])
        retried = client.post(url, fields, HTTP_ACCEPT="application/json")
        assert retried.status_code == 200 and retried.json() == saved.json()
        assert campaign.campaign_assets.count() == 2
        assert (
            campaign.events.filter(
                batch=key, kind=CampaignEvent.Kind.ASSET_ADDED
            ).count()
            == 2
        )
        fields["request_key"] = str(uuid4())
        assert (
            client.post(url, fields, HTTP_ACCEPT="application/json").status_code == 422
        )

    def test_a_repeated_post_does_not_add_or_record_a_second_batch(self, client, batch):
        key = str(uuid4())
        post(client, batch, request_key=key)
        campaign, _, _ = batch
        before = campaign.events.count()
        response = post(client, batch, request_key=key)
        assert response.status_code == 302
        assert campaign.campaign_assets.count() == 2
        assert campaign.events.count() == before

    def test_retrying_after_removal_does_not_recreate_the_holdings(self, client, batch):
        key = str(uuid4())
        post(client, batch, request_key=key)
        campaign, _, _ = batch
        with campaign_operation(campaign, actor=campaign.owner) as act:
            for holding in campaign.campaign_assets.all():
                act.remove_asset(holding)
        post(client, batch, request_key=key)
        assert not campaign.campaign_assets.exists()

    def test_another_visit_can_add_another_copy(self, client, batch):
        post(client, batch)
        post(client, batch)
        assert batch[0].campaign_assets.count() == 4

    def test_a_name_is_refused_for_multiple_assets_without_a_partial_write(
        self, client, batch
    ):
        response = post(client, batch, name="Both territories")
        assert response.status_code == 200
        assert "Select one asset" in response.content.decode()
        assert not batch[0].campaign_assets.exists()

    def test_a_single_selection_keeps_its_optional_name(self, client, batch):
        response = post(client, batch, asset=[str(batch[2][0].pk)], name="By the sump")
        assert response.status_code == 302
        assert batch[0].campaign_assets.get().name == "By the sump"

    def test_individual_names_are_refused_for_a_batch_without_partial_writes(
        self, client, batch
    ):
        first, second = batch[2]
        response = post(
            client,
            batch,
            **{
                f"name_{first.pk}": " By the sump ",
                f"name_{second.pk}": "Eastern market",
            },
        )
        assert response.status_code == 200
        assert "Select one asset" in response.content.decode()
        assert not batch[0].campaign_assets.exists()

    def test_blank_names_keep_the_library_names(self, client, batch):
        first, second = batch[2]
        assert (
            post(
                client, batch, **{f"name_{first.pk}": " ", f"name_{second.pk}": ""}
            ).status_code
            == 302
        )
        assert all(not holding.name for holding in batch[0].campaign_assets.all())

    def test_an_invalid_name_rejects_the_batch_and_preserves_each_draft(
        self, client, batch
    ):
        first, second = batch[2]
        response = post(
            client,
            batch,
            **{
                f"name_{first.pk}": "x" * 201,
                f"name_{second.pk}": "Eastern market",
            },
        )
        assert response.status_code == 200
        assert not batch[0].campaign_assets.exists()
        props = response.context["asset_form"]["selection"]
        by_id = {item["value"]: item for item in props["options"]}
        assert by_id[str(first.pk)]["name"] == "x" * 201
        assert by_id[str(first.pk)]["nameErrors"]
        assert by_id[str(second.pk)]["name"] == "Eastern market"

    def test_an_invalid_member_rejects_the_whole_selection(self, client, batch):
        response = post(
            client, batch, asset=[str(batch[2][0].pk), "01ARZ3NDEKTSV4RRFFQ69G5FAV"]
        )
        assert response.status_code == 200
        assert not batch[0].campaign_assets.exists()

    def test_the_page_title_is_plural_and_does_not_repeat_the_type_heading(
        self, client, batch
    ):
        campaign, kind, _ = batch
        response = client.get(
            reverse("n26-campaign-add-asset", args=[campaign.pk]) + f"?type={kind.pk}"
        )
        html = response.content.decode()
        assert "Add territories" in html
        assert "The territories this campaign deals in" not in html
        page = response.context["asset_form"]
        assert len(page["selection"]["options"]) == 2
        assert page["requestKey"]

    def test_an_unrelated_account_cannot_add_a_batch(self, client, batch):
        client.force_login(User.objects.create_user("other-player"))
        assert post(client, batch).status_code == 404
        assert not batch[0].campaign_assets.exists()
