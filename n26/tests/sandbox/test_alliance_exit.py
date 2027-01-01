"""End agreements from real changes to the ownership, roster and ledger."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core import alliance_injury, alliance_settlement, alliances
from n26.core.campaigns import campaign_operation
from n26.core.models import AllianceAgreement, Assignment, Campaign, LedgerEvent
from n26.core.operations import Refusal, operation
from n26.core.status import Status
from n26.library import authoring as a
from n26.tests.sandbox.actions import (
    add_asset,
    assign_asset,
    found_gang,
    join_campaign,
    remove_asset,
    unassign_asset,
)
from n26.tests.sandbox.test_alliance_agreement import (
    build_alliance,
    build_awakening,
    check,
    request_for,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def offer(owner, gang_type, person_type, campaign_type):
    return build_alliance(owner, gang_type, person_type, campaign_type, budget=600)


def _submit(deal, intent):
    return alliances.submit(deal.gang, deal.gang.owner, **request_for(deal, intent))


@pytest.fixture
def playing(owner, gang_type, person_type, campaign_type):
    arbitrator = User.objects.create_user("campaign-owner")
    offer = build_alliance(
        owner, gang_type, person_type, campaign_type, arbitrator=arbitrator
    )
    campaign = offer.campaign
    with campaign_operation(campaign, arbitrator) as op:
        op.invite(owner)
    with campaign_operation(campaign, owner) as op:
        op.answer_invitation(owner, accepted=True)
    return offer


def _confirmation(page, **fields):
    return {"request_key": page["requestKey"], "revision": page["revision"], **fields}


def test_exit_must_be_reviewed_if_a_gang_has_since_formed_an_alliance(client, playing):
    campaign, gang = playing.campaign, playing.gang
    owner = gang.owner
    remove = reverse("n26-campaign-remove-gang", args=[campaign.pk, gang.pk])
    leave = reverse("n26-leave-campaign", args=[campaign.pk])
    archive = reverse("n26-archive-campaign", args=[campaign.pk])
    player = reverse("n26-campaign-remove-player", args=[campaign.pk, owner.pk])

    def preview(url):
        return _confirmation(island_props(client.get(url), "confirm-action")["command"])

    client.force_login(owner)
    drop, depart = preview(remove), preview(leave)
    client.force_login(campaign.owner)
    close, eject = preview(archive), preview(player)
    _submit(playing, "form")
    headers = {"HTTP_ACCEPT": "application/json"}
    assert client.post(archive, close, **headers).status_code == 409
    assert (
        client.post(player, eject | {"gangs": "remove"}, **headers).status_code == 409
    )
    client.force_login(owner)
    assert client.post(remove, drop, **headers).status_code == 409
    assert client.post(leave, depart, **headers).status_code == 409
    client.force_login(campaign.owner)
    assert client.post(player, eject | {"gangs": "keep"}, **headers).status_code == 200
    assert campaign.memberships.filter(
        gang=gang, left__isnull=True, agreements__ended=""
    ).exists()
    fresh = preview(remove)
    for _ in range(2):
        assert client.post(remove, fresh, **headers).status_code == 200
    assert not campaign.memberships.filter(gang=gang, left__isnull=True).exists()


def test_only_the_affected_exit_warns_about_the_alliance(client, owner, playing):
    offer = playing
    campaign = offer.campaign
    arbitrator = campaign.owner
    build_awakening(offer)
    remove = reverse("n26-campaign-remove-gang", args=[campaign.pk, offer.gang.pk])
    leave = reverse("n26-leave-campaign", args=[campaign.pk])
    archive = reverse("n26-archive-campaign", args=[campaign.pk])
    player = reverse("n26-campaign-remove-player", args=[campaign.pk, owner.pk])

    def confirm(address):
        return island_props(client.get(address), "confirm-action")

    client.force_login(owner)
    assert "alliance" not in confirm(remove)["alerts"][0]["body"]
    _submit(offer, "form_and_hire")
    assert client.get(archive).status_code == 404
    assert client.get(player).status_code == 404
    departures = [confirm(remove), confirm(leave)]
    client.force_login(arbitrator)
    departures.append(confirm(archive))
    keep, drop = confirm(player)["choice"]["options"]
    assert "alliance" not in keep["description"]
    for warning in [p["alerts"][0]["body"] for p in departures] + [drop["description"]]:
        assert "alliance with Harbour guild ends" in warning
        assert "rating falls by 250¢" in warning
        assert "delegates leave with their gear" in warning
        assert "owner must still settle Psychic Awakening" in warning

    client.force_login(User.objects.create_user("observer"))
    for url in (remove, leave, archive, player):
        assert client.get(url).status_code == 404


def _appoint(offer, campaign_type):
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
    return site, other, question


def test_transfer_and_unassign_require_review_after_an_appointment(
    offer, campaign_type, gang_type, client
):
    site, other, _ = _appoint(offer, campaign_type)
    recipient = found_gang("Receivers", gang_type, owner=offer.gang.owner)
    member = join_campaign(recipient, offer.campaign)
    client.force_login(offer.gang.owner)
    headers = {"HTTP_ACCEPT": "application/json"}
    unassign = reverse("n26-campaign-asset-unassign", args=[offer.campaign.pk, site.pk])
    transfer = reverse("n26-campaign-asset-transfer", args=[offer.campaign.pk, site.pk])
    unrelated = reverse(
        "n26-campaign-asset-unassign", args=[offer.campaign.pk, other.pk]
    )
    release = _confirmation(client.get(unassign, **headers).json())
    hand_over = _confirmation(
        client.get(transfer, **headers).json(), membership=str(member.pk)
    )
    other_release = _confirmation(client.get(unrelated, **headers).json())
    agreement = _submit(offer, "form").agreement
    assert client.post(transfer, hand_over, **headers).status_code == 409
    assert client.post(unassign, release, **headers).status_code == 409
    assert client.post(unrelated, other_release, **headers).status_code == 200
    site.refresh_from_db()
    agreement.refresh_from_db()
    assert site.holder_id == offer.membership.pk and not agreement.ended
    fresh = _confirmation(client.get(unassign, **headers).json())
    for _ in range(2):
        assert client.post(unassign, fresh, **headers).status_code == 200
    agreement.refresh_from_db()
    assert agreement.ended == AllianceAgreement.End.ASSET


@pytest.mark.parametrize("nested", [False, True])
def test_break_reviews_both_slot_and_offer_choices_that_will_be_removed(offer, nested):
    gang = offer.gang
    creed = a.create_affiliation("Ash creed")
    choice = a.ef_offers_choice(type(creed), label="Creed", will_be_assigned_to="gang")
    a.modifier(
        "Choose the creed",
        a.targets_gang(),
        choice,
        attach_to=offer.relic if nested else offer.pick,
    )
    agreement = _submit(offer, "form").agreement
    before = request_for(offer, "break")
    anchor = agreement.source
    if nested:
        anchor = Assignment.objects.get(chosen_for=anchor, pickable=offer.relic)
    with operation(gang, actor=gang.owner) as op:
        selected = op.choose(anchor, creed, offer=choice)
    active = alliances.page(gang, gang.owner)["active"]
    assert active["consequences"] == [
        f"Your gang loses {offer.relic.name}.",
        "Your gang loses Ash creed.",
    ]
    with pytest.raises(alliances.StaleAlliance):
        alliances.submit(gang, gang.owner, **before)
    _submit(offer, "break")
    selected.refresh_from_db()
    assert selected.archived
    check(gang, 100, 0)


def test_appointment_is_linked_to_one_holding_period(offer, campaign_type, client):
    site, other, question = _appoint(offer, campaign_type)
    agreement = _submit(offer, "form_and_hire").agreement
    assert agreement.appointment_id == site.pk
    active = alliances.page(offer.gang, offer.gang.owner)["active"]
    assert f"Your gang keeps {site}. Its appointment ends." in active["consequences"]

    def address(asset, verb="unassign"):
        return reverse(f"n26-campaign-asset-{verb}", args=[offer.campaign.pk, asset.pk])

    client.force_login(offer.gang.owner)
    for asset in (site, other):
        page = client.get(address(asset), HTTP_ACCEPT="application/json").json()
        warning = " ".join(page["bullets"])
        assert ("alliance with Harbour guild ends" in warning) == (asset == site)
        assert "Awakening" not in warning
        transfer = client.get(
            address(asset, "transfer"), HTTP_ACCEPT="application/json"
        ).json()
        assert ("alliance with Harbour guild ends" in transfer.get("warning", "")) == (
            asset == site
        )
    client.force_login(User.objects.create_user("observer"))
    for verb in ("unassign", "transfer"):
        assert (
            client.get(address(site, verb), HTTP_ACCEPT="application/json").status_code
            == 404
        )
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


@pytest.mark.parametrize("decision", ["pay", "release"])
def test_awakening_survives_until_the_owner_pays_or_releases(offer, decision):
    fighter = build_awakening(offer)
    gang = offer.gang
    agreement = _submit(offer, "form").agreement
    gift = agreement.snapshot["awakening"]
    assert len(gift["pool"]) == 6 and gift["draw"] == gift["pool"][gift["face"] - 1]
    check(gang, 350, 350)
    _submit(offer, "break")
    check(gang, 100, 100)
    assert Assignment.objects.filter(pk__in=gift["grants"], archived=False).count() == 2
    quote = alliance_settlement.preview(gang, gang.owner)
    assert quote["value"] == 100
    inputs = dict(request_key=uuid4(), revision=quote["revision"], decision=decision)
    with pytest.raises(Refusal):
        alliance_settlement.settle(gang, gang.owner, **(inputs | {"revision": "bad"}))
    receipt = alliance_settlement.settle(gang, gang.owner, **inputs)
    events = LedgerEvent.objects.filter(gang=gang).count()
    assert alliance_settlement.settle(gang, gang.owner, **inputs) == receipt
    assert events == LedgerEvent.objects.filter(gang=gang).count()
    fighter.refresh_from_db()
    assert fighter.status == (Status.ACTIVE if decision == "pay" else Status.LEFT)
    assert not alliance_settlement.pending(gang)
    check(gang, 0 if decision == "pay" else 100, 100 if decision == "pay" else 0)


@pytest.mark.parametrize(
    "ending", [AllianceAgreement.End.LEFT, AllianceAgreement.End.EXPIRED]
)
def test_awakening_still_requires_settlement_after_campaign_exit(offer, ending):
    fighter = build_awakening(offer)
    gang = offer.gang
    agreement = _submit(offer, "form").agreement
    assert not alliance_settlement.pending(gang)
    with campaign_operation(offer.campaign, gang.owner) as op:
        if ending == AllianceAgreement.End.LEFT:
            op.remove_gang(offer.membership)
        else:
            op.set_status(Campaign.Status.POST_CAMPAIGN)
    check(gang, 350, 100)
    agreement.refresh_from_db()
    assert agreement.ended == ending
    assert alliance_settlement.pending(gang) == agreement
    assert alliances.sheet(gang, gang.owner)["action"] == "Settle awakening"
    facts = alliance_settlement.preview(gang, gang.owner)
    assert facts["name"] == fighter.name
    alliance_settlement.settle(
        gang,
        gang.owner,
        request_key=uuid4(),
        revision=facts["revision"],
        decision="pay",
    )
    assert not alliance_settlement.pending(gang)
    check(gang, 250, 100)


@pytest.mark.parametrize("stage", ["allied", "awaiting_payment", "paid"])
def test_only_paid_awakening_grants_travel_with_clones(offer, stage):
    from django.db.models import Q

    from n26.core.operations import clone_gang
    from n26.core.reconcile import assert_reconciled

    fighter = build_awakening(offer)
    gang = offer.gang
    agreement = _submit(offer, "form").agreement
    if stage != "allied":
        _submit(offer, "break")
        gang.refresh_from_db()
    if stage == "paid":
        facts = alliance_settlement.preview(gang, gang.owner)
        alliance_settlement.settle(
            gang,
            gang.owner,
            request_key=uuid4(),
            revision=facts["revision"],
            decision="pay",
        )
    role, power = agreement.snapshot["awakening"]["grants"]
    grants = Q(subtype_id=Assignment.objects.get(pk=role).subtype_id) | Q(
        power_id=Assignment.objects.get(pk=power).power_id
    )
    expected = 2 if stage == "paid" else 0
    gang.refresh_from_db()
    copied = clone_gang(gang, name="Second watch", owner=gang.owner, actor=gang.owner)
    assert (
        Assignment.objects.filter(grants, gang_root=copied, archived=False).count()
        == expected
    )
    with operation(gang, actor=gang.owner) as op:
        copy = op.clone_miniature(fighter, name="Second agent")
    assert (
        Assignment.objects.filter(grants, miniature_root=copy, archived=False).count()
        == expected
    )
    assert (
        Assignment.objects.filter(
            grants, miniature_root=fighter, archived=False
        ).count()
        == 2
    )
    gang.refresh_from_db()
    assert_reconciled(gang)
    assert_reconciled(copied)
