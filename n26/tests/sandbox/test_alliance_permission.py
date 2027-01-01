"""A single exception follows the gang in this campaign and moves no money."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core import alliance_permission, alliances, history
from n26.core.campaigns import campaign_operation
from n26.core.models import LedgerEvent
from n26.core.models.alliance import AlliancePermission
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import ALLIANCES, DEPARTURES
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import found_campaign
from n26.tests.sandbox.test_alliance_agreement import build_alliance, build_awakening

pytestmark = pytest.mark.django_db


def _form(watch):
    gang = watch.gang
    (ally,) = alliances.page(gang, gang.owner)["allies"]
    inputs = {"ally": ally["key"], "choices": watch.choices, "members": []}
    quote = alliances.review(gang, gang.owner, **inputs)
    return alliances.submit(
        gang,
        gang.owner,
        request_key=uuid4(),
        intent="form",
        revision=quote["revision"],
        **inputs,
    ).agreement


def _break(watch):
    gang = watch.gang
    active = alliances.page(gang, gang.owner)["active"]
    return alliances.submit(
        gang,
        gang.owner,
        request_key=uuid4(),
        intent="break",
        revision=active["revision"],
        ally=active["ally"],
        choices={},
        members=[],
    ).agreement


@pytest.fixture
def watch(owner, gang_type, person_type, campaign_type):
    fixture = build_alliance(
        owner,
        gang_type,
        person_type,
        campaign_type,
        budget=1500,
        arbitrator=User.objects.create_user("arbitrator"),
    )
    _form(fixture)
    fixture.previous = _break(fixture)
    fixture.gang.refresh_from_db()
    return fixture


def test_the_arbitrator_allows_one_new_alliance(client, watch, endpoint_result):
    gang = watch.gang
    actor = watch.campaign.owner
    href = reverse("n26-alliance-permission", args=[gang.pk])
    sheet = reverse("n26-gang", args=[gang.pk])
    client.force_login(actor)
    entry = island_props(client.get(sheet).content, "gang-sheet")["alliance"]
    assert entry["href"] == href and entry["action"] == "Allow a new alliance"
    props = island_props(client.get(href).content, "alliances")
    assert props["campaign"] == watch.campaign.name
    assert props["ally"] == watch.pick.name
    assert not props["granted"]
    data = {"request_key": props["requestKey"], "revision": props["revision"]}
    client.force_login(gang.owner)
    assert client.get(href).status_code == 404
    assert client.post(href, data).status_code == 404
    assert alliances.page(gang, gang.owner)["mode"] == "closed"
    client.force_login(actor)
    assert client.post(href, data | {"revision": "stale"}).status_code == 409
    assert not AlliancePermission.objects.exists()
    response = endpoint_result(client.post(href, data))
    assert response == {
        "requestKey": data["request_key"],
        "destination": sheet,
        "outcome": "saved",
    }
    assert endpoint_result(client.post(href, data)) == response
    assert client.post(href, data | {"request_key": uuid4()}).status_code == 409
    assert client.post(href, data | {"revision": "tampered"}).status_code == 422
    event = LedgerEvent.objects.get(gang=gang, request_key=data["request_key"])
    assert event.actor == actor and event.campaign == watch.campaign
    assert event.credits_delta == event.rating_delta == 0
    assert any(
        "granted permission to form another alliance" in act.search
        for act in history.build(gang)
    )
    permission = AlliancePermission.objects.get(previous=watch.previous)
    assert permission.granted_by == actor and not permission.used_by
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (1000, 0)
    assert_reconciled(gang)
    new = _form(watch)
    permission.refresh_from_db()
    assert permission.used_by == new
    assert endpoint_result(client.post(href, data)) == response
    _break(watch)
    assert alliances.page(gang, gang.owner)["mode"] == "closed"
    assert client.post(href, data | {"request_key": uuid4()}).status_code == 409
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (500, 0)
    assert_reconciled(gang)


def test_a_used_permission_can_be_deleted_with_both_agreements(watch):
    from django.db.models.deletion import RestrictedError

    from n26.core.deletion import destroy_gang
    from n26.core.models import AllianceAgreement

    gang, actor = watch.gang, watch.campaign.owner
    review = alliance_permission.preview(gang, actor)
    alliance_permission.grant(
        gang, actor, request_key=uuid4(), revision=review["revision"]
    )
    current = _form(watch)
    assert AlliancePermission.objects.filter(used_by=current).exists()
    with pytest.raises(RestrictedError):
        current.delete()
    destroy_gang(gang)
    assert not AlliancePermission.objects.filter(used_by=current).exists()
    assert not AllianceAgreement.objects.filter(
        pk__in=[watch.previous.pk, current.pk]
    ).exists()


def test_the_offer_and_permission_stay_with_their_campaign(watch, campaign_type):
    gang, campaign = watch.gang, watch.campaign
    actor = campaign.owner
    prepared = alliance_permission.preview(gang, actor)
    with campaign_operation(campaign, actor) as op:
        op.remove_gang(watch.membership)
        current = op.add_gang(gang)
    with pytest.raises(alliances.StaleAlliance):
        alliance_permission.grant(
            gang, actor, request_key=uuid4(), revision=prepared["revision"]
        )
    assert alliances.page(gang, gang.owner)["mode"] == "closed"
    consent = alliance_permission.preview(gang, actor)
    key = uuid4()
    alliance_permission.grant(
        gang, actor, request_key=key, revision=consent["revision"]
    )
    with campaign_operation(campaign, actor) as op:
        op.remove_gang(current)
    other = found_campaign("Other basin", campaign_type, owner=actor)
    with campaign_operation(other, actor) as op:
        second = op.add_gang(gang)
    assert not alliance_permission.preview(gang, actor)["revision"]
    with pytest.raises(Refusal):
        alliance_permission.grant(
            gang, actor, request_key=key, revision=consent["revision"]
        )
    assert not AlliancePermission.objects.get(previous=watch.previous).used_by
    with campaign_operation(other, actor) as op:
        op.remove_gang(second)
    with campaign_operation(campaign, actor) as op:
        op.add_gang(gang)
    assert alliance_permission.preview(gang, actor)["granted"]
    new = _form(watch)
    assert AlliancePermission.objects.get(previous=watch.previous).used_by == new
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_outstanding_awakening_batches_inactive_recipients(
    owner, gang_type, person_type, campaign_type, django_assert_num_queries
):
    from n26.core import alliance_settlement
    from n26.tests.sandbox.actions import hire

    judge = User.objects.create_user("judge")
    watch = build_alliance(
        owner, gang_type, person_type, campaign_type, budget=2000, arbitrator=judge
    )
    gang = watch.gang
    first = build_awakening(watch)
    question = next(
        key for key, values in watch.choices.items() if values == [str(first.pk)]
    )
    for index in range(3):
        if index:
            review = alliance_permission.preview(gang, judge)
            alliance_permission.grant(
                gang, judge, request_key=uuid4(), revision=review["revision"]
            )
            recipient = hire(
                gang,
                first.membership.profile,
                f"Agent {index}",
                paid=0,
                actor=owner,
                rating=100,
            )
            watch.choices[question] = [str(recipient.pk)]
        else:
            recipient = first
        gang.refresh_from_db()
        _form(watch)
        _break(watch)
        with operation(gang, actor=owner) as op:
            op.set_status(recipient, Status.DEAD)
        with django_assert_num_queries(2):
            assert alliance_settlement.pending(gang) is None
    assert_reconciled(gang)


@pytest.mark.parametrize("decision", ["pay", "release"])
def test_the_owner_settles_an_awakening(
    client, owner, gang_type, person_type, campaign_type, decision, endpoint_result
):
    actor = User.objects.create_user("judge")
    watch = build_alliance(
        owner,
        gang_type,
        person_type,
        campaign_type,
        budget=600 if decision == "pay" else 500,
        arbitrator=actor,
    )
    recipient = build_awakening(watch)
    gang = watch.gang
    deal = _form(watch)
    active = alliances.page(gang, owner)["active"]
    awakening = deal.snapshot["awakening"]
    assert any(
        awakening["power"] in name and recipient.name in name
        for name in active["choices"]
    )
    assert any(recipient.name in message for message in active["consequences"])
    _break(watch)
    gang.refresh_from_db()
    address = reverse("n26-alliance-settle", args=[gang.pk])
    assert alliances.sheet(gang, owner)["href"] == address
    assert alliances.page(gang, owner)["settlementHref"] == address
    blocked = alliance_permission.preview(gang, actor)
    assert blocked["awaitingSettlement"] and not blocked["revision"]
    client.force_login(actor)
    assert client.get(address).status_code == 404
    assert client.post(address, {"decision": decision}).status_code == 404
    client.force_login(owner)
    page = island_props(client.get(address).content, "alliances")
    assert page["name"] == recipient.name and page["power"] == awakening["power"]
    assert page["value"] == 100 and page["canPay"] == (decision == "pay")
    data = {
        "request_key": page["requestKey"],
        "decision": decision,
        "revision": page["revision"],
    }
    access = FeatureFlag.objects.filter(slug=ALLIANCES)
    access.update(availability=Availability.OFF)
    assert alliances.sheet(gang, owner) is None
    assert client.get(address).status_code == 404
    assert client.post(address, data).status_code == 404
    access.update(availability=Availability.EVERYONE)
    assert alliances.sheet(gang, owner)["href"] == address
    assert client.post(address, data | {"revision": "stale"}).status_code == 409
    if decision == "release":
        FeatureFlag.objects.filter(slug=DEPARTURES).update(
            availability=Availability.OFF
        )
        with (
            pytest.raises(Refusal, match="leaving the gang"),
            operation(gang, actor=owner) as op,
        ):
            op.set_status(recipient, Status.LEFT)
        assert client.post(address, data | {"decision": "pay"}).status_code == 422
    result = endpoint_result(client.post(address, data))
    assert result == {
        "outcome": "saved",
        "destination": page["gangHref"],
        "requestKey": data["request_key"],
    }
    assert endpoint_result(client.post(address, data)) == result
    assert client.get(address).status_code == 302
    recover = {"recover": "1", "request_key": page["requestKey"]}
    reloaded = island_props(client.get(address, recover).content, "alliances")
    assert reloaded["recoveryOnly"]
    assert reloaded["name"] == recipient.name
    assert reloaded["recoveryKey"] == page["recoveryKey"]
    assert str(deal.pk) in reloaded["recoveryKey"]
    assert endpoint_result(client.post(address + "?recover=1", data)) == result
    assert client.get(address, recover | {"request_key": "invalid"}).status_code == 302
    client.force_login(actor)
    assert client.get(address, recover).status_code == 404
    assert alliance_permission.preview(gang, actor)["revision"]
    recipient.refresh_from_db()
    gang.refresh_from_db()
    assert gang.credits == 0
    assert recipient.status == ("active" if decision == "pay" else "left")
    assert gang.rating == (100 if decision == "pay" else 0)
    changes = LedgerEvent.objects.filter(
        gang=gang, miniature=recipient, kind=LedgerEvent.Kind.STATUS_SET
    )
    assert changes.count() == (0 if decision == "pay" else 1)
    assert_reconciled(gang)
