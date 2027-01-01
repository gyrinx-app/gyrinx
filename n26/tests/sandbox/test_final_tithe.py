"""An expired agreement can still pay the closing cycle's appointed boon."""

from uuid import uuid4

import pytest
from django.urls import reverse

from n26.core import alliances, cycles, final_tithe
from n26.core.access import actions_for
from n26.core.campaigns import campaign_operation
from n26.core.models import Campaign
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.library import asset_actions
from n26.library import authoring as a
from n26.tests import test_campaign_cycles as clock
from n26.tests.sandbox.actions import (
    add_asset,
    assign,
    assign_asset,
    hire,
    remove,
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
    deal.rank_assignment = assign(rank, miniature=deal.officer)
    kind = a.add_asset_type(campaign_type, "Territory", "pooled")
    asset = a.create_asset("Workshop", kind, income=13)
    deal.site = assign_asset(add_asset(campaign, asset, name="North"), gang)
    deal.other = assign_asset(add_asset(campaign, asset, name="South"), gang)
    deal.action = asset_actions._action(
        kind, asset_actions.TITHE, "Collect Tithe", boonSource="own"
    )
    a.modifier(
        "Imperial appointment",
        a.targets_every_model(a.is_profile_type(person_type), a.has_subtypes(rank)),
        a.ef_adds(deal.action),
        attach_to=deal.pick,
    )
    deal.appointment = a.add_alliance_input(
        deal.terms,
        "Appoint a territory?",
        "holding",
        required=False,
        position=1,
        purpose="appointment",
        asset_type=kind,
    )
    deal.choices[str(deal.appointment.pk)] = [str(deal.site.pk)]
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


def test_a_recovering_champion_can_collect_when_active_again(patrol, client):
    gang, officer = patrol.gang, patrol.officer
    cycle_id = cycles.load(patrol.campaign).current_cycle_id
    with operation(gang, actor=gang.owner) as op:
        op.set_status(officer, Status.RECOVERY)
    url = _finish(patrol)
    officer.refresh_from_db()
    assert not final_tithe.permits(officer, patrol.action, cycle_id)
    with operation(gang, actor=gang.owner) as op:
        op.set_status(officer, Status.ACTIVE)
    assert _start(client, patrol, url, officer).status_code == 200
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_finishing_the_same_cycle_again_replaces_both_recipients_and_appointment(
    patrol, client, make_profile
):
    gang, campaign = patrol.gang, patrol.campaign
    url = _finish(patrol)
    campaign.refresh_from_db()
    with campaign_operation(campaign, campaign.owner) as op:
        op.set_status(Campaign.Status.IN_PROGRESS)
    remove(patrol.rank_assignment)
    reserve = hire(gang, make_profile("Reserve"), "New officer")
    assign(patrol.rank, miniature=reserve)
    patrol.choices[str(patrol.appointment.pk)] = [str(patrol.other.pk)]
    gang.refresh_from_db()
    patrol.agreement = alliances.submit(
        gang, gang.owner, **request_for(patrol, "form")
    ).agreement
    assert _finish(patrol) == url
    assert _start(client, patrol, url, patrol.officer).status_code == 422
    response = _start(client, patrol, url, reserve)
    assert response.status_code == 200, response.content
    review = client.get(response.json()["href"]).context["action_props"]
    (option,) = review["facts"]["reviewChoice"]["boon"]["options"]
    assert option["value"] == str(patrol.other.pk)
    unassign_asset(patrol.other)
    assert not final_tithe.for_cycle(gang, cycles.load(campaign).current_cycle_id)
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("withdraw", ["stage", "archive", "archive_pack"])
def test_withdrawing_content_preserves_the_earned_tithe_and_its_draft(
    patrol, client, withdraw
):
    url = _finish(patrol)
    response = _start(client, patrol, url, patrol.officer)
    assert response.status_code == 200, response.content
    href = response.json()["href"]
    review = client.get(href).context["action_props"]
    if withdraw == "stage":
        a.stage(patrol.action)
    elif withdraw == "archive":
        a.revise(patrol.action, archived=True)
    else:
        a.revise(patrol.action.pack, archived=True)
    before = patrol.gang.recompute_credits()
    submit = {**review["values"], "roll_boon": str(patrol.site.pk)}
    response = client.post(review["commandHref"], submit)
    if withdraw != "archive_pack":
        # Editing the Action invalidates the signed review, but the same draft
        # must still offer the appointment when the player reviews it again.
        assert response.status_code == 422
        assert "The action changed" in response.json()["errors"]["__all__"][0]
        assert patrol.gang.recompute_credits() == before
        review = client.get(href).context["action_props"]
        submit = {**review["values"], "roll_boon": str(patrol.site.pk)}
        response = client.post(review["commandHref"], submit)
    assert response.status_code == 200, response.content
    assert patrol.gang.recompute_credits() == before + 13
    patrol.gang.refresh_from_db()
    assert_reconciled(patrol.gang)
