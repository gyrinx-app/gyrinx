"""End agreements from real changes to the ownership, roster and ledger."""

from uuid import uuid4

import pytest

from n26.core import alliance_injury, alliances
from n26.core.models import AllianceAgreement, Assignment
from n26.core.operations import Refusal, operation
from n26.core.status import Status
from n26.library import authoring as a
from n26.tests.sandbox.actions import (
    add_asset,
    assign_asset,
    remove_asset,
    unassign_asset,
)
from n26.tests.sandbox.test_alliance_agreement import build_alliance, check, request_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def offer(owner, gang_type, person_type, campaign_type):
    return build_alliance(owner, gang_type, person_type, campaign_type, budget=600)


def _submit(deal, intent):
    return alliances.submit(deal.gang, deal.gang.owner, **request_for(deal, intent))


def test_appointment_is_linked_to_one_holding_period(offer, campaign_type):
    territory = a.add_asset_type(campaign_type, "Territory", "pooled")
    warehouse = a.create_asset("Warehouse", territory)
    site = add_asset(offer.campaign, warehouse)
    other = add_asset(offer.campaign, warehouse)
    assign_asset(site, offer.gang)
    assign_asset(other, offer.gang)
    offer.gang.refresh_from_db()
    question = a.add_alliance_input(
        offer.terms,
        "Appoint a territory?",
        "holding",
        required=False,
        position=1,
        purpose="appointment",
        asset_type=territory,
    )
    offer.choices[str(question.pk)] = [str(site.pk)]
    agreement = _submit(offer, "form_and_hire").agreement
    assert agreement.appointment_id == site.pk
    unassign_asset(other)
    check(offer.gang, 350, 250)
    unassign_asset(site)
    check(offer.gang, 350, 0)
    agreement.refresh_from_db()
    assert agreement.ended == AllianceAgreement.End.ASSET
    assert not alliances.delegates(agreement).exists()
    assign_asset(site, offer.gang)
    assert alliances.page(offer.gang, offer.gang.owner)["mode"] == "closed"
    unassign_asset(site)
    remove_asset(site)
    agreement.refresh_from_db()
    assert (
        not agreement.appointment_id
        and agreement.snapshot["selections"][str(question.pk)]
    )


def _injury(offer, fighter, decision="", face=6, correction=None):
    gang = offer.gang
    review = alliance_injury.preview(
        gang, gang.owner, fighter.pk, correction=correction
    )
    return alliance_injury.apply(
        gang,
        gang.owner,
        fighter.pk,
        request_key=uuid4(),
        revision=review["revision"],
        face=face,
        decision=decision,
        correction=correction,
    )


def test_departed_delegates_stay_out_of_the_pinned_casualties(
    client, offer, make_profile
):
    from n26.tests.sandbox.actions import hire
    from n26.tests.test_card_manager import command, read

    gang = offer.gang
    client.force_login(gang.owner)
    scout = hire(gang, make_profile("Scout", price=50), "Ash", paid=50)
    agreement = _submit(offer, "form_and_hire").agreement
    first, other = alliances.delegates(agreement)
    ash, visitor, guard = map(str, (scout.pk, first.pk, other.pk))
    layout = read(client, gang)["layout"]
    order = [ash, guard, visitor]
    assert client.post(layout["href"], command(layout, order=order)).status_code == 200

    with operation(gang, actor=gang.owner) as op:
        op.set_status(scout, Status.DEAD)
    loss = _injury(offer, first, "decline")
    sheet = read(client, gang)
    layout = sheet["layout"]
    assert layout["order"] == [guard, ash]
    assert layout["deadStart"] == ash
    assert layout["groups"][-1]["ids"] == [ash]
    assert layout["groups"][-1]["pin"] == "bottom"
    assert layout["refundable"] == []
    assert layout["protected"] == [guard]
    assert [m["card"]["stored"]["id"] for m in sheet["members"]] == [
        guard,
        ash,
        visitor,
    ]
    assert not sheet["members"][-1]["editHref"]
    for key in (guard, ash, visitor):
        assert "error" in client.get(layout["previewHref"], {"refund": key}).json()
    saved = command(layout, order=[guard, ash], groups=layout["groups"], hidden=[ash])
    assert client.post(layout["href"], saved).status_code == 200
    assert read(client, gang)["layout"]["masked"] == [ash]

    _injury(offer, first, face=4, correction=loss.request_key)
    with operation(gang, actor=gang.owner) as op:
        op.set_status(scout, Status.ACTIVE)
    sheet = read(client, gang)
    layout = sheet["layout"]
    assert not layout["deadStart"]
    assert layout["refundable"] == [ash]
    assert set(layout["protected"]) == {visitor, guard}
    assert {m["card"]["stored"]["id"] for m in sheet["members"]} == set(order)
    assert len(sheet["members"]) == 3
    check(gang, 300, 300)


def test_decline_consumes_the_only_election_and_last_departure_can_be_corrected(offer):
    gang = offer.gang
    agreement = _submit(offer, "form_and_hire").agreement
    first, last = alliances.delegates(agreement)
    with pytest.raises(Refusal), operation(gang, actor=gang.owner) as op:
        op.set_status(first, Status.DEAD)
    _injury(offer, first, "decline")
    with pytest.raises(Refusal):
        _injury(offer, last, "accept")
    closed = _injury(offer, last)
    assert closed.result["ended"]
    check(gang, 350, 0)
    corrected = _injury(offer, last, face=4, correction=closed.request_key)
    assert not corrected.result["ended"]
    check(gang, 350, 250)
    first.refresh_from_db()
    last.refresh_from_db()
    assert (first.status, last.status) == (Status.LEFT, Status.RECOVERY)
    assert Assignment.objects.filter(
        chosen_for=agreement.source, archived=False, pickable=offer.relic
    ).exists()
    assert not alliance_injury.preview(gang, gang.owner, last.pk)["available"]
