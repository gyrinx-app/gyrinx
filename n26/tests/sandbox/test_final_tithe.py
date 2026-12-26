"""An expired agreement can still pay the closing cycle's appointed boon."""

from uuid import uuid4

import pytest
from django.urls import reverse

from n26.core import alliances, cycles
from n26.core.access import actions_for
from n26.core.reconcile import assert_reconciled
from n26.library import asset_actions
from n26.library import authoring as a
from n26.tests import test_campaign_cycles as clock
from n26.tests.sandbox.actions import (
    add_asset,
    assign,
    assign_asset,
    hire,
    unassign_asset,
)
from n26.tests.sandbox.test_alliance_agreement import build_alliance, request_for

pytestmark = pytest.mark.django_db
opened = clock.opened
template = clock.template
post_cycle_flag = clock.post_cycle_flag


@pytest.fixture
def patrol(
    owner,
    gang_type,
    person_type,
    campaign_type,
    template,
    opened,
    post_cycle_flag,
    counter_tracking,
    client,
):
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    gang, campaign = deal.gang, deal.campaign
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=0,
        mode="repeating",
        request_key=uuid4(),
    )
    deal.rank = rank = a.create_subtype("Champion")
    a.add_built_in(deal.profile, rank)
    profile = a.create_profile("Officer", person_type, gang_type)
    deal.officer = hire(gang, profile, "Frost")
    assign(rank, miniature=deal.officer)
    kind = a.add_asset_type(campaign_type, "Territory", "pooled")
    asset = a.create_asset("Workshop", kind, income=13)
    deal.site = assign_asset(add_asset(campaign, asset, name="North"), gang)
    assign_asset(add_asset(campaign, asset, name="South"), gang)
    deal.action = asset_actions._action(
        kind, asset_actions.TITHE, "Collect Tithe", boonSource="own"
    )
    a.modifier(
        "Imperial appointment",
        a.targets_every_model(a.is_profile_type(person_type), a.has_subtypes(rank)),
        a.ef_adds(deal.action),
        attach_to=deal.pick,
    )
    appointment = a.add_alliance_input(
        deal.terms,
        "Appoint a territory?",
        "holding",
        required=False,
        position=1,
        purpose="appointment",
        asset_type=kind,
    )
    deal.choices[str(appointment.pk)] = [str(deal.site.pk)]
    gang.refresh_from_db()
    deal.agreement = alliances.submit(
        gang, owner, **request_for(deal, "form_and_hire")
    ).agreement
    deal.delegate = alliances.delegates(deal.agreement).first()
    client.force_login(owner)
    return deal


def _finish(deal):
    campaign = deal.campaign
    before = cycles.load(campaign)
    key = uuid4()
    for _ in range(2):
        cycles.finish(
            campaign,
            actor=campaign.owner,
            expected_current=before.current_cycle_id,
            expected_revision=before.revision,
            request_key=key,
        )
    deal.agreement.refresh_from_db()
    assert deal.agreement.ended == deal.agreement.End.EXPIRED
    assert deal.action.pk not in [item.action.pk for item in actions_for(deal.officer)]
    return reverse(
        "n26-post-cycle", args=[campaign.pk, deal.gang.pk, before.current_cycle_id]
    )


def _start(client, patrol, url, fighter):
    return client.post(
        url,
        dict(
            command="start",
            fighter=fighter.pk,
            action=patrol.action.pk,
            key=str(uuid4()),
        ),
    )


@pytest.mark.parametrize("transfer", [False, True])
def test_collect_tithe_after_finish_uses_only_the_original_appointment(
    patrol, client, transfer
):
    gang = patrol.gang
    before = gang.recompute_credits()
    url = _finish(patrol)
    page = client.get(url, HTTP_ACCEPT="application/json").json()["props"]
    (officer,) = page["fighters"]
    assert officer["id"] == str(patrol.officer.pk)
    assert str(patrol.action.pk) in {item["id"] for item in officer["actions"]}
    assert _start(client, patrol, url, patrol.delegate).status_code == 404

    response = _start(client, patrol, url, patrol.officer)
    assert response.status_code == 200, response.content
    review = client.get(response.json()["href"]).context["action_props"]
    (option,) = review["facts"]["reviewChoice"]["boon"]["options"]
    assert option["value"] == str(patrol.site.pk)
    submit = {**review["values"], "roll_boon": option["value"]}
    if transfer:
        unassign_asset(patrol.site)
        assign_asset(patrol.site, gang)
        assert client.post(review["commandHref"], submit).status_code in (400, 409, 422)
        assert gang.recompute_credits() == before
    else:
        response = client.post(review["commandHref"], submit)
        assert response.status_code == 200, response.content
        assert client.post(review["commandHref"], submit).json()["replayed"]
        assert gang.recompute_credits() == before + 13
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_the_final_grant_excludes_new_champions_and_other_cycles(
    patrol, client, make_profile
):
    campaign = patrol.campaign
    original = cycles.load(campaign)
    clock.advance(campaign, campaign.owner, original)
    earlier = reverse(
        "n26-post-cycle", args=[campaign.pk, patrol.gang.pk, original.current_cycle_id]
    )
    url = _finish(patrol)
    assert _start(client, patrol, earlier, patrol.officer).status_code == 422
    recruit = hire(patrol.gang, make_profile("Reserve"), "New arrival")
    assign(patrol.rank, miniature=recruit)
    assert _start(client, patrol, url, recruit).status_code == 422
    assert _start(client, patrol, url, patrol.officer).status_code == 200
    patrol.gang.refresh_from_db()
    assert_reconciled(patrol.gang)
