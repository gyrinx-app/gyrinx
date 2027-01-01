"""A fighter's equipment is charged, moved or archived exactly as reviewed."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26.core.models import Assignment, CounterValue, EquipReceipt, LedgerEvent
from n26.core.operations import operation
from n26.core.owned import thing_key
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.flags import DEPARTURES
from n26.library.authoring import (
    create_collection,
    create_counter,
    create_wargear,
    create_weapon,
    create_weapon_accessory,
    offer_option,
)
from n26.tests.sandbox.actions import assign, attach, buy, found_gang, hire, move

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def fighter(client, owner, gang_type, make_profile):
    client.force_login(owner)
    gang = found_gang("Night Watch", gang_type, owner=owner, budget=500)
    return hire(gang, make_profile("Ganger", price=0), "Mara")


@pytest.fixture
def gun(fighter, default_pack):
    return buy(fighter, thing=create_weapon("Pistol", price=25))


def review(client, fighter, item, kind, *, equip=False):
    route = "n26-equip-fighter-display" if equip else "n26-edit-fighter"
    response = client.get(reverse(route, args=[fighter.pk]), {kind: item.pk}, **JSON)
    assert response.status_code == 200
    page = response.json()["page"]
    panel = page["dialog" if equip else "equipmentDialog"]
    assert panel["assignment"] == str(item.pk) and panel["kind"] == kind
    command = {
        "assignment": str(item.pk),
        "request_key": str(uuid4()),
        "recovery_key": page["recoveryKey"],
        "equipment_review": panel["review"],
    }
    assert command["equipment_review"]
    if equip:
        command["action"] = "reassign" if kind in {"fit", "detach"} else kind
        return page["commandHref"], command
    route = "reassign" if kind in {"fit", "detach"} else kind
    assert panel["action"] == reverse(f"n26-{route}", args=[item.pk])
    return panel["action"], dict(command, act=kind, model=str(fighter.pk))


def submit(client, address, command):
    first = client.post(address, command, **JSON)
    assert first.status_code == 200, first.content[:300]
    events = LedgerEvent.objects.count()
    again = client.post(address, command, **JSON)
    assert again.status_code == 200
    assert (
        first.json()["requestKey"]
        == again.json()["requestKey"]
        == command["request_key"]
    )
    assert LedgerEvent.objects.count() == events
    return first


def test_sell_the_reviewed_copy(client, fighter, gun, endpoint_result):
    endpoint_result(removal(client, fighter, gun, "sell", 488))


def test_remove_the_reviewed_copy(client, fighter, gun, endpoint_result):
    endpoint_result(removal(client, fighter, gun, "remove", 475))


def test_refund_the_reviewed_copy(client, fighter, gun, endpoint_result):
    endpoint_result(removal(client, fighter, gun, "refund", 500))


def removal(client, fighter, gun, kind, credits):
    address, command = review(client, fighter, gun, kind)
    saved = submit(client, address, command)
    assert saved.json()["outcome"] == "completed"
    gun.refresh_from_db()
    assert gun.archived
    gang = fighter.gang
    gang.refresh_from_db()
    assert gang.credits == credits and gang.rating == 0
    assert EquipReceipt.objects.filter(gang=gang).count() == 1
    assert_reconciled(gang)
    return saved


def test_equipment_moves_replay_after_a_change_of_holder(
    client, fighter, gun, make_profile, endpoint_result
):
    gang = fighter.gang
    other = hire(gang, make_profile("Scout"), "Hale")
    address, command = review(client, fighter, gun, "reassign")
    invalid = client.post(
        address, dict(command, to="model", miniature=str(fighter.pk)), **JSON
    )
    assert invalid.status_code == 422
    assert invalid.json()["errors"]["miniature"]
    command.update(to="model", miniature=str(other.pk))
    saved = submit(client, address, command)
    assert endpoint_result(saved)["outcome"] == "completed"
    gun.refresh_from_db()
    assert gun.miniature_root == other
    changed = client.post(address, dict(command, to="stash"), **JSON)
    assert changed.status_code == 409
    address, command = review(client, other, gun, "reassign")
    submit(client, address, dict(command, to="stash"))
    gun.refresh_from_db()
    assert gun.stash_root == gang.stash
    gang.refresh_from_db()
    assert gang.credits == 475 and gang.stash_rating == 25
    assert_reconciled(gang)


def test_buy_detach_and_fit_an_accessory_on_the_reviewed_fighter(
    client, fighter, gun, make_profile, endpoint_result
):
    gang = fighter.gang
    other = hire(gang, make_profile("Scout"), "Hale")
    another = buy(fighter, thing=gun.assignable)
    elsewhere = buy(other, thing=gun.assignable)
    sight = create_weapon_accessory("Sight", price=10, staged=False)
    address, command = review(client, fighter, gun, "accessorise")
    refused = client.post(address, dict(command, accessory="wrong"), **JSON)
    assert refused.status_code == 422 and refused.json()["errors"]["accessory"]
    saved = submit(client, address, dict(command, accessory=str(sight.pk)))
    assert endpoint_result(saved)["outcome"] == "completed"
    fitted = Assignment.objects.get(parent=gun, weapon_accessory=sight)
    address, command = review(client, fighter, fitted, "detach")
    endpoint_result(submit(client, address, dict(command, to="held")))
    fitted.refresh_from_db()
    assert fitted.parent_id is None and fitted.miniature_root == fighter
    address, command = review(client, fighter, fitted, "fit")
    refused = client.post(
        address, dict(command, to="weapon", weapon=str(elsewhere.pk)), **JSON
    )
    assert refused.status_code == 422 and refused.json()["errors"]["weapon"]
    endpoint_result(
        submit(client, address, dict(command, to="weapon", weapon=str(another.pk)))
    )
    fitted.refresh_from_db()
    assert fitted.parent_id == another.pk
    gang.refresh_from_db()
    assert gang.credits == 415
    assert_reconciled(gang)


def test_change_the_paid_options_on_the_reviewed_item(
    client, fighter, default_pack, endpoint_result
):
    gear = create_wargear("Harness", price=10)
    offer_option(gear, "Plain", price=0)
    armed = offer_option(gear, "Armed", price=5)
    item = buy(fighter, thing=gear)
    address, command = review(client, fighter, item, "rechoose")
    saved = submit(
        client, address, dict(command, selection=json.dumps([str(armed.pk)]))
    )
    assert endpoint_result(saved)["outcome"] == "completed"
    item.refresh_from_db()
    assert item.ledger_entry.paid == 15
    assert set(item.chosen_options.values_list("default_set_id", flat=True)) == {
        armed.default_set_id
    }
    fighter.gang.refresh_from_db()
    assert fighter.gang.credits == 485 and fighter.gang.rating == 15
    assert_reconciled(fighter.gang)


@pytest.mark.parametrize("equip", [True, False])
def test_reject_a_changed_accessory_price_and_settle_the_key(
    client, fighter, gun, equip
):
    sight = create_weapon_accessory("Sight", price=10, staged=False)
    url, command = review(client, fighter, gun, "accessorise", equip=equip)
    command["accessory"] = str(sight.pk)
    for price in (30, 10):
        sight.price = price
        sight.save()
        changed = client.post(url, command, **JSON)
        assert changed.status_code == 409
        assert changed.json()["terminal"] is True
        assert changed.json()["requestKey"] == command["request_key"]
        assert not Assignment.objects.filter(
            parent=gun, weapon_accessory=sight
        ).exists()
    assert EquipReceipt.objects.filter(gang=fighter.gang).count() == 1
    assert_reconciled(fighter.gang)


def test_a_free_accessory_cannot_be_charged_after_the_final_catalogue_read(
    client, fighter, gun, monkeypatch
):
    from n26.core.views.owned import accessory_catalogue

    sight = create_weapon_accessory("Sight", price=0, staged=False)
    url, command = review(client, fighter, gun, "accessorise")
    command["accessory"] = str(sight.pk)

    # Library edits can land between the locked panel read and the purchase.
    catalogue = accessory_catalogue()
    monkeypatch.setattr(
        "n26.core.views.owned.accessory_catalogue", lambda **kwargs: catalogue
    )
    sight.price = 10
    sight.save()
    refused = client.post(url, command, **JSON)
    assert refused.status_code == 422
    assert "price changed" in refused.json()["errors"]["accessory"][0]
    assert not Assignment.objects.filter(parent=gun, weapon_accessory=sight).exists()
    gang = fighter.gang
    gang.refresh_from_db()
    assert gang.credits == 475
    assert_reconciled(gang)


@pytest.mark.parametrize("keep, balance", [("stash", 478), ("sell", 483)])
def test_sell_only_the_reviewed_contents(client, fighter, gun, keep, balance):
    sight = create_weapon_accessory("Sight", price=10, staged=False)
    url, old = review(client, fighter, gun, "sell")
    attached = attach(gun, sight)
    stale = client.post(url, old, **JSON)
    assert stale.status_code == 409 and stale.json()["terminal"]
    gun.refresh_from_db()
    assert not gun.archived
    url, command = review(client, fighter, gun, "sell")
    submit(client, url, dict(command, accessories=keep))
    attached.refresh_from_db()
    gang = fighter.gang
    gang.refresh_from_db()
    assert gang.credits == balance
    if keep == "stash":
        assert attached.stash_root == gang.stash and not attached.archived
    else:
        assert attached.archived
    assert_reconciled(gang)


@pytest.mark.parametrize("equip", [True, False])
def test_corrections_belong_to_the_rejected_field(client, fighter, gun, equip):
    gang = fighter.gang
    sight = create_weapon_accessory("Scope", price=499, staged=False)
    url, command = review(client, fighter, gun, "accessorise", equip=equip)
    refused = client.post(url, dict(command, accessory=str(sight.pk)), **JSON)
    assert refused.status_code == 422 and refused.json()["errors"]["accessory"]
    assert not Assignment.objects.filter(parent=gun, weapon_accessory=sight).exists()
    gear = create_wargear("Harness", price=10)
    offer_option(gear, "Plain", price=0)
    offer_option(gear, "Armed", price=5)
    item = buy(fighter, thing=gear)
    url, command = review(client, fighter, item, "rechoose", equip=equip)
    for bad in ({}, {"selection": "broken"}, {"selection": '["unavailable"]'}):
        refused = client.post(url, {**command, **bad}, **JSON)
        assert refused.status_code == 422 and refused.json()["errors"]["selection"]
    assert not EquipReceipt.objects.filter(gang=gang).exists()
    gang.refresh_from_db()
    assert gang.credits == 465
    assert_reconciled(gang)


def test_a_different_destination_or_charge_needs_a_new_review(
    client, fighter, gun, make_profile
):
    gang = fighter.gang
    other = hire(gang, make_profile("Scout"), "Hale")
    url, command = review(client, fighter, gun, "reassign")
    with operation(gang, actor=gang.owner) as op:
        op.rename(other, "Vale")
    stale = client.post(url, dict(command, miniature=str(other.pk), to="model"), **JSON)
    assert stale.status_code == 409 and stale.json()["terminal"]
    gun.refresh_from_db()
    assert gun.miniature_root == fighter

    gear = create_wargear("Harness", price=10)
    offer_option(gear, "Plain", price=0)
    armed = offer_option(gear, "Armed", price=5)
    item = buy(fighter, thing=gear)
    url, command = review(client, fighter, item, "rechoose")
    armed.default_set.price = 35
    armed.default_set.save()
    stale = client.post(
        url, dict(command, selection=json.dumps([str(armed.pk)])), **JSON
    )
    assert stale.status_code == 409 and stale.json()["terminal"]
    item.refresh_from_db()
    assert item.ledger_entry.paid == 10
    assert_reconciled(gang)


def test_both_pages_review_the_same_copy_but_reject_swapped_commands(
    client, fighter, gun
):
    other = buy(fighter, thing=gun.assignable)
    url, command = review(client, fighter, gun, "sell")
    _, catalogue = review(client, fighter, gun, "sell", equip=True)
    assert command["equipment_review"] == catalogue["equipment_review"]
    for mismatch in (
        {"assignment": str(other.pk)},
        {"act": "remove"},
        {"equipment_review": ""},
    ):
        forged = dict(command, request_key=str(uuid4()), **mismatch)
        assert client.post(url, forged, **JSON).status_code == 409
    for target, act in ((other, "sell"), (gun, "remove")):
        address = reverse(f"n26-{act}", args=[target.pk])
        forged = dict(
            command, request_key=str(uuid4()), act=act, assignment=str(target.pk)
        )
        refused = client.post(address, forged, **JSON)
        assert refused.status_code == 409 and refused.json()["terminal"]
    assert (
        client.post(
            url, dict(command, recovery_key=catalogue["recovery_key"]), **JSON
        ).status_code
        == 409
    )
    client.logout()
    assert client.post(url, command, **JSON).status_code == 401
    client.force_login(User.objects.create_user("other-owner"))
    assert client.post(url, command, **JSON).status_code == 409
    other_actor = dict(
        command,
        recovery_key=f"fighter-edit:{User.objects.get(username='other-owner').pk}:{fighter.pk}",
    )
    assert client.post(url, other_actor, **JSON).status_code == 404
    assert (
        Assignment.objects.filter(pk__in=[gun.pk, other.pk], archived=False).count()
        == 2
    )
    assert_reconciled(fighter.gang)


@pytest.mark.parametrize("equip", [False, True])
def test_the_original_request_can_be_checked_after_the_model_leaves(
    client, fighter, gun, equip
):
    gang = fighter.gang
    url, command = review(client, fighter, gun, "refund", equip=equip)
    assert client.post(url, command, **JSON).status_code == 200
    assert (
        client.post(reverse("n26-delete-fighter", args=[fighter.pk])).status_code == 302
    )
    before = LedgerEvent.objects.filter(gang=gang).count()
    again = client.post(url, command, **JSON)
    assert again.status_code == 200
    assert again.json()["reviewHref"] == reverse("n26-gang", args=[gang.pk])
    assert again.json()["requestKey"] == command["request_key"]
    page = reverse("n26-equip" if equip else "n26-edit-fighter", args=[fighter.pk])
    reloaded = client.get(page, {"recover": command["request_key"]})
    assert reloaded.status_code == 302 and reloaded.url == again.json()["reviewHref"]
    forged = dict(command, equipment_review="different")
    assert client.post(url, forged, **JSON).status_code == 404
    assert LedgerEvent.objects.filter(gang=gang).count() == before
    gang.refresh_from_db()
    assert gang.credits == 500 and gang.rating == 0
    assert_reconciled(gang)


@pytest.mark.parametrize("equip", [False, True])
def test_earlier_review_of_departed_equipment_gets_a_final_refusal(
    client, fighter, gun, equip
):
    FeatureFlag.objects.create(slug=DEPARTURES, availability=Availability.EVERYONE)
    url, command = review(client, fighter, gun, "sell", equip=equip)
    gang = fighter.gang
    with operation(gang, actor=gang.owner) as op:
        op.set_status(fighter, Status.LEFT)
    before = LedgerEvent.objects.filter(gang=gang).count()
    for _ in range(2):
        response = client.post(url, command, **JSON)
        assert response.status_code == 409 and response.json()["terminal"]
    assert EquipReceipt.objects.filter(gang=gang).count() == 1
    assert LedgerEvent.objects.filter(gang=gang).count() == before
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("action", ["buy", "tally"])
@pytest.mark.parametrize("saved", [True, False])
def test_equipment_retries_after_departure_keep_the_original_outcome(
    client, fighter, action, saved
):
    FeatureFlag.objects.create(slug=DEPARTURES, availability=Availability.EVERYONE)
    gang = fighter.gang
    gear = create_wargear("Harness", price=10)
    collection = create_collection("Supplies", entries=[gear])
    assign(collection, gang=gang)
    counter = assign(create_counter("Marks"), miniature=fighter)
    page = client.get(reverse("n26-equip-fighter-display", args=[fighter.pk])).json()[
        "page"
    ]
    body = dict(
        action=action, request_key=str(uuid4()), recovery_key=page["recoveryKey"]
    )
    if action == "buy":
        body.update(
            thing=thing_key(gear),
            list=str(collection.pk),
            paid="10",
            selection="[]",
            parts="[]",
        )
    else:
        body.update(assignment=str(counter.pk), change="1")
    url = page["commandHref"]
    if saved:
        assert client.post(url, body, **JSON).json()["outcome"] == "completed"
    with operation(gang, actor=gang.owner) as op:
        op.set_status(fighter, Status.LEFT)
    before = LedgerEvent.objects.filter(gang=gang).count()
    for _ in range(2):
        retry = client.post(url, body, **JSON)
        assert retry.status_code == (200 if saved else 409)
        assert retry.json()["requestKey"] == body["request_key"]
        assert retry.json()["reviewHref"] == reverse("n26-gang", args=[gang.pk])
        if saved:
            assert retry.json()["outcome"] == "completed"
        else:
            assert retry.json()["terminal"]
    address = reverse("n26-equip", args=[fighter.pk])
    response = client.get(address, {"recover": body["request_key"]})
    assert response.status_code == 302 and response.url == reverse(
        "n26-gang", args=[gang.pk]
    )
    assert client.post(url, dict(body, paid="8", change="2"), **JSON).status_code == 404
    client.force_login(User.objects.create_user("another-owner"))
    assert client.get(address, {"recover": body["request_key"]}).status_code == 404
    assert client.post(url, body, **JSON).status_code == 404
    assert LedgerEvent.objects.filter(gang=gang).count() == before
    assert EquipReceipt.objects.filter(gang=gang).count() == 1
    # Neither a delayed first delivery nor an earlier retry can run the command
    # again if a correction subsequently restores the model.
    with operation(gang, actor=gang.owner) as op:
        op.set_status(fighter, Status.ACTIVE, restore_departure=True)
    client.force_login(gang.owner)
    retry = client.post(url, body, **JSON)
    assert retry.status_code == (200 if saved else 409)
    if not saved:
        assert retry.json()["terminal"]
    assert CounterValue.objects.filter(assignment=counter, value=1).exists() == (
        saved and action == "tally"
    )
    gang.refresh_from_db()
    assert gang.credits == (490 if saved and action == "buy" else 500)
    assert_reconciled(gang)


def test_a_departed_fighters_unconfirmed_purchase_never_reports_success(
    client, fighter
):
    gang = fighter.gang
    gear = create_wargear("Harness", price=10)
    collection = create_collection("Supplies", entries=[gear])
    assign(collection, gang=gang)
    page = client.get(reverse("n26-equip-fighter-display", args=[fighter.pk])).json()[
        "page"
    ]
    body = dict(
        action="buy",
        thing=thing_key(gear),
        list=str(collection.pk),
        paid="5",
        selection="[]",
        parts="[]",
        request_key=str(uuid4()),
        recovery_key=page["recoveryKey"],
    )
    url = page["commandHref"]
    assert client.post(url, body, **JSON).json()["outcome"] == "confirmation"
    assert (
        client.post(reverse("n26-delete-fighter", args=[fighter.pk])).status_code == 302
    )
    retry = client.post(url, body, **JSON)
    assert retry.status_code == 409 and retry.json()["terminal"]
    assert "confirmation" in str(retry.json()["errors"])
    page = client.get(
        reverse("n26-equip", args=[fighter.pk]), {"recover": body["request_key"]}
    )
    assert page.status_code == 302
    assert list(get_messages(page.wsgi_request))[-1].level_tag == "warning"
    assert EquipReceipt.objects.get(gang=gang).result["confirmation"]
    assert not Assignment.objects.filter(gang_root=gang, wargear=gear).exists()
    gang.refresh_from_db()
    assert gang.credits == 500
    assert_reconciled(gang)


def test_equip_refuses_an_unsaved_change_when_the_model_has_left(client, fighter, gun):
    url, command = review(client, fighter, gun, "sell", equip=True)
    gang = fighter.gang
    client.post(reverse("n26-delete-fighter", args=[fighter.pk]))
    gang.refresh_from_db()
    before = gang.credits
    for _ in range(2):
        response = client.post(url, command, **JSON)
        assert response.status_code == 409 and response.json()["terminal"]
        assert response.json()["reviewHref"] == reverse("n26-gang", args=[gang.pk])
    assert EquipReceipt.objects.filter(gang=gang).count() == 1
    gang.refresh_from_db()
    assert gang.credits == before
    assert_reconciled(gang)


def test_moving_back_cannot_revive_a_refused_sale(client, fighter, gun):
    url, data = review(client, fighter, gun, "sell")
    move(gun, fighter.gang.stash)
    first = client.post(url, data, **JSON)
    assert first.status_code == 409 and first.json()["terminal"]
    gun.refresh_from_db()
    move(gun, fighter)
    again = client.post(url, data, **JSON)
    assert again.status_code == 409 and again.json()["terminal"]
    gun.refresh_from_db()
    assert gun.miniature_root == fighter and not gun.archived
    assert_reconciled(fighter.gang)


@pytest.mark.django_db(transaction=True)
def test_concurrent_confirmations_buy_one_accessory(client, fighter, gun, owner):
    sight = create_weapon_accessory("Sight", price=10, staged=False)
    url, data = review(client, fighter, gun, "accessorise")
    data["accessory"] = str(sight.pk)
    start = Barrier(2)

    def save(_):
        close_old_connections()
        try:
            tab = Client()
            tab.force_login(User.objects.get(pk=owner.pk))
            start.wait(timeout=15)
            response = tab.post(url, data, headers={"Accept": "application/json"})
            assert response.status_code == 200
            return response.json()["requestKey"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(save, range(2))) == [data["request_key"]] * 2
    assert Assignment.objects.filter(parent=gun, weapon_accessory=sight).count() == 1
    gang = fighter.gang
    gang.refresh_from_db()
    assert gang.credits == 465 and EquipReceipt.objects.filter(gang=gang).count() == 1
    assert_reconciled(gang)


def test_review_queries_do_not_grow_with_weapons_or_attachments(
    client, fighter, gun, make_profile
):
    def counts():
        result = []
        for kind in ("accessorise", "sell", "reassign"):
            with CaptureQueriesContext(connection) as queries:
                review(client, fighter, gun, kind)
            result.append(len(queries))
        return result

    gang = fighter.gang
    other = make_profile("Scout")
    sight = create_weapon_accessory("Sight", price=2, staged=False)
    hire(gang, other, "Scout")
    attach(gun, sight)
    counts()
    before = counts()
    with operation(gang, actor=gang.owner) as op:
        for i in range(8):
            op.hire(other, f"Scout {i}", paid=0)
            op.buy(fighter, thing=gun.assignable)
            op.buy(gun, thing=sight)
    after = counts()
    assert all(end <= start for start, end in zip(before, after, strict=True)), (
        before,
        after,
    )
