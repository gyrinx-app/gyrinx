"""Cycle checks use the Action definition accepted when forming the Alliance."""

import json
from uuid import uuid4

import pytest
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import alliances, cycles, post_cycle
from n26.core.models.cycle import CycleDecision
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import GANG_ACTIONS
from n26.library import authoring
from n26.library.action_builder import create_from_draft
from n26.library.gang_action_content import builder_version
from n26.tests import test_campaign_cycles as clock
from n26.tests.sandbox.actions import hire
from n26.tests.sandbox.test_alliance_agreement import build_alliance, request_for

pytestmark = pytest.mark.django_db
opened = clock.opened
template = clock.template
post_cycle_flag = clock.post_cycle_flag


@pytest.mark.parametrize("finish", [False, True])
def test_original_recovery_terms_survive_a_library_edit(
    finish,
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
    FeatureFlag.objects.create(slug=GANG_ACTIONS, availability=Availability.EVERYONE)
    deal = build_alliance(owner, gang_type, person_type, campaign_type)
    campaign = deal.campaign
    cycles.configure(
        campaign,
        actor=owner,
        template_id=template.pk,
        current_position=0,
        mode="repeating",
        request_key=uuid4(),
    )
    draft = dict(
        name="Water supply",
        subject="gang",
        timing="before_post_cycle_actions",
        target="recovering",
        optional=True,
        dice="d6",
        minimum=6,
        change="recover",
    )
    action = create_from_draft(json.dumps(draft))
    authoring.modifier(
        "Drink water",
        authoring.targets_gang_alone(),
        authoring.ef_adds(action),
        attach_to=deal.pick,
    )
    agreement = alliances.submit(
        deal.gang, owner, **request_for(deal, "form")
    ).agreement
    profile = authoring.create_profile("Regular", person_type, gang_type, price=60)
    fighter = hire(deal.gang, profile, "Echo", paid=60)
    with operation(deal.gang, actor=owner) as op:
        op.set_status(fighter, Status.RECOVERY)
    before = cycles.load(campaign)
    if finish:

        def finish_campaign():
            cycles.finish(
                campaign,
                actor=owner,
                expected_current=before.current_cycle_id,
                expected_revision=before.revision,
                request_key=key,
            )

        key = uuid4()
        finish_campaign()
        finish_campaign()
        deal.gang.refresh_from_db()
        agreement.refresh_from_db()
        assert agreement.ended == agreement.End.EXPIRED
        assert deal.gang.rating == 60
        assert_reconciled(deal.gang)
    else:
        clock.advance(campaign, owner, before)
    cycle = post_cycle.ended_cycle(post_cycle.endings(campaign).get())
    url = reverse("n26-post-cycle", args=[campaign.pk, deal.gang.pk, cycle.pk])
    client.force_login(owner)

    def pending():
        return client.get(url, HTTP_ACCEPT="application/json").json()["props"][
            "checks"
        ]["pending"]

    (original,) = pending()
    create_from_draft(
        json.dumps(draft | {"minimum": 3}),
        editing=action,
        version=builder_version(action),
    )
    (current,) = pending()
    assert current["revision"] == original["revision"]
    body = dict(
        command="decide",
        key=original["key"],
        revision=original["revision"],
        mode="record",
        faces="[4]",
    )
    assert client.post(url, body).status_code == 200
    assert client.post(url, body).status_code == 200
    assert not pending()
    assert (
        CycleDecision.objects.get(gang=deal.gang).definition
        == agreement.snapshot["actions"][0]
    )
    fighter.refresh_from_db()
    assert fighter.status == Status.RECOVERY
    assert_reconciled(deal.gang)
