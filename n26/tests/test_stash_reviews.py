"""A gang-sheet action applies to the reviewed copy in the owner's stash."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import EquipReceipt
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.library.authoring import create_wargear, create_weapon, create_weapon_accessory
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import found_gang, hire

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def stash(client, gang_type, make_profile):
    owner = User.objects.create_user("storekeeper")
    gang = found_gang("Watch", gang_type, owner=owner, budget=400)
    model = hire(gang, make_profile("Guard", price=60), "Pip", paid=60)
    weapon = create_weapon("Autogun", price=20, profiles=[("", 0)])
    sight = create_weapon_accessory("Sight", price=10)
    with operation(gang, actor=owner) as op:
        gun = op.buy(gang.stash, thing=weapon)
        part = op.buy(gun, thing=sight)
        loose = op.buy(gun, thing=sight)
        op.move(loose, gang.stash)
    gang.refresh_from_db()
    client.force_login(owner)
    return gang, model, gun, part, loose


def sheet(gang):
    return reverse("n26-gang", args=[gang.pk])


def command(gang):
    return reverse("n26-equip-stash-command", args=[gang.pk]) + "?display=sheet"


def question(client, gang, item, action):
    response = client.get(sheet(gang), {action: item.pk}, **JSON)
    assert response.status_code == 200
    panel = response.json()["stashConfirmation"]
    assert panel["kind"] == action and panel["assignment"] == str(item.pk)
    return panel, {
        "request_key": panel["requestKey"],
        "revision": panel["revision"],
        "action": action,
        "assignment": str(item.pk),
    }


def live(client, gang):
    response = client.get(reverse("n26-gang-sheet-data", args=[gang.pk]), **JSON)
    assert response.status_code == 200
    return response.json()


def save_once(client, gang, data, endpoint_result=None):
    def send():
        response = client.post(command(gang), data, **JSON)
        assert response.status_code == 200
        return endpoint_result(response) if endpoint_result else response.json()

    first = send()
    assert first["message"] and first["requestKey"] == data["request_key"]
    assert not first["replay"]
    gang.refresh_from_db()
    stamp = gang.modified
    assert send() == {**first, "replay": True}
    gang.refresh_from_db()
    assert gang.modified == stamp
    assert (
        EquipReceipt.objects.filter(gang=gang, request_key=data["request_key"]).count()
        == 1
    )
    assert_reconciled(gang)


def test_move_from_stash(client, stash, endpoint_result):
    gang, model, gun, part, loose = stash
    panel, data = question(client, gang, gun, "reassign")
    assert panel["destination"] == "model"
    assert panel["choices"] == [
        {"pk": str(model.pk), "label": "Pip", "status": "", "dead": False}
    ]
    assert panel["attached"] == ["Sight"]
    assert "30¢" in panel["lead"]
    for fields in ({}, {"to": "stash"}, {"to": "weapon", "weapon": str(gun.pk)}):
        invalid = client.post(command(gang), {**data, **fields}, **JSON)
        assert invalid.status_code == 422 and invalid.json()["errors"]["miniature"]
    data.update(to="model", miniature=str(model.pk))
    save_once(client, gang, data, endpoint_result)
    assert (gang.credits, gang.rating, gang.stash_rating) == (300, 90, 10)
    for row in (gun, part):
        row.refresh_from_db()
        assert row.miniature_root == model
    assert live(client, gang)["stash"][0]["lines"][0]["id"] == str(loose.pk)
    changed = {**data, "miniature": ""}
    assert client.post(command(gang), changed, **JSON).status_code == 409


def test_fit_from_stash(client, stash):
    gang, model, gun, _, loose = stash
    panel, data = question(client, gang, loose, "reassign")
    assert panel["destination"] == "weapon"
    assert panel["choices"][0]["label"] == "Autogun (stash)"
    for fields in ({"to": "weapon"}, {"to": "model", "miniature": str(model.pk)}):
        invalid = client.post(command(gang), {**data, **fields}, **JSON)
        assert invalid.status_code == 422 and invalid.json()["errors"]["weapon"]
    data.update(to="weapon", weapon=str(gun.pk))
    save_once(client, gang, data)
    loose.refresh_from_db()
    assert loose.parent == gun
    assert live(client, gang)["stash"][0]["lines"][0]["rating"] == 40


def test_refund_from_stash(client, stash, endpoint_result):
    gang, _, gun, part, _ = stash
    panel, data = question(client, gang, gun, "refund")
    assert "30¢" in panel["lead"]
    save_once(client, gang, data, endpoint_result)
    assert (gang.credits, gang.stash_rating) == (330, 10)
    part.refresh_from_db()
    assert part.archived
    assert part.ledger_entry.paid == 0


def test_delete_from_stash(client, stash, endpoint_result):
    gang, _, gun, part, _ = stash
    panel, data = question(client, gang, gun, "remove")
    assert "No credits" in panel["lead"]
    save_once(client, gang, data, endpoint_result)
    assert (gang.credits, gang.stash_rating) == (300, 10)
    part.refresh_from_db()
    assert part.archived and part.ledger_entry.paid == 10


@pytest.mark.parametrize("choice,proceeds", [("stash", 10), ("sell", 15)])
def test_reviewed_sale(client, stash, choice, proceeds):
    gang, _, gun, part, _ = stash
    panel, data = question(client, gang, gun, "sell")
    assert panel["sale"]["keepable"] == "Sight"
    assert "10¢" in panel["sale"]["keep_label"]
    assert "15¢" in panel["sale"]["sell_all_label"]
    invalid = client.post(command(gang), data, **JSON)
    assert invalid.status_code == 422 and invalid.json()["errors"]["accessories"]
    data.update(accessories=choice)
    save_once(client, gang, data)
    part.refresh_from_db()
    assert gang.credits == 300 + proceeds
    assert part.archived == (choice == "sell")
    if choice == "stash":
        assert part.stash == gang.stash and not part.parent


@pytest.mark.parametrize("action", ["reassign", "remove", "refund", "sell"])
def test_a_move_between_review_and_save_cannot_change_model_equipment(
    client, stash, action
):
    gang, model, gun, _, _ = stash
    _, data = question(client, gang, gun, action)
    data.update(to="model", miniature=str(model.pk), accessories="sell")
    with operation(gang, actor=gang.owner) as op:
        op.move(gun, model)
    response = client.post(command(gang), data, **JSON)
    assert response.status_code == 409 and response.json()["code"] == "sheet_changed"
    assert client.get(sheet(gang), {action: gun.pk}, **JSON).status_code == 404
    with operation(gang, actor=gang.owner) as op:
        op.move(gun, gang.stash)
    assert client.post(command(gang), data, **JSON).status_code == 409
    gun.refresh_from_db()
    assert not gun.archived and gun.stash == gang.stash
    assert_reconciled(gang)


def test_a_different_accessory_at_the_same_price_needs_review(client, stash):
    gang, _, gun, part, loose = stash
    _, data = question(client, gang, gun, "sell")
    with operation(gang, actor=gang.owner) as op:
        op.move(part, gang.stash)
        op.move(loose, gun)
    response = client.post(command(gang), {**data, "accessories": "sell"}, **JSON)
    assert response.status_code == 409
    gun.refresh_from_db()
    assert not gun.archived
    assert_reconciled(gang)


def test_a_dead_recipient_must_be_seen_before_moving_the_weapon(client, stash):
    gang, model, gun, _, loose = stash
    _, data = question(client, gang, gun, "reassign")
    _, fit = question(client, gang, loose, "reassign")
    fields = {"to": "model", "miniature": str(model.pk)}
    with operation(gang, actor=gang.owner) as op:
        op.set_status(model, Status.DEAD)
    assert client.post(command(gang), {**data, **fields}, **JSON).status_code == 409
    panel, fresh = question(client, gang, gun, "reassign")
    assert panel["choices"][0]["status"] == "Dead" and panel["choices"][0]["dead"]
    assert client.post(command(gang), {**fresh, **fields}, **JSON).status_code == 200
    moved = client.post(
        command(gang), {**fit, "to": "weapon", "weapon": str(gun.pk)}, **JSON
    )
    assert moved.status_code == 409
    weapon = question(client, gang, loose, "reassign")[0]["choices"][0]
    assert weapon["dead"] and weapon["label"] == "Autogun (Pip)"
    gang.refresh_from_db()
    assert gang.rating == 0 and gang.stash_rating == 10
    assert_reconciled(gang)


def test_read_and_save_are_private_and_bound_to_one_stash(client, stash, gang_type):
    gang, model, gun, part, _ = stash
    _, data = question(client, gang, gun, "refund")
    other = found_gang("Neighbour", gang_type, owner=gang.owner, budget=500)
    assert client.get(sheet(gang), {"sell": part.pk}, **JSON).status_code == 404
    assert client.get(sheet(other), {"refund": gun.pk}, **JSON).status_code == 404
    assert client.post(command(other), data, **JSON).status_code == 409
    wrong = {**data, "action": "remove"}
    assert client.post(command(gang), wrong, **JSON).status_code == 409
    assert client.post(command(gang), {"action": "buy"}, **JSON).status_code == 422
    assert (
        client.post(command(gang), {**data, "request_key": "abc"}, **JSON).status_code
        == 422
    )
    client.force_login(User.objects.create_user("visitor"))
    for status in (404, 401):
        assert client.get(sheet(gang), {"refund": gun.pk}, **JSON).status_code == 404
        assert client.post(command(gang), data, **JSON).status_code == status
        props = live(client, gang)
        assert props["commands"] is None and props["stashConfirmation"] is None
        client.logout()
    gun.refresh_from_db()
    gang.refresh_from_db()
    assert gun.stash == gang.stash and not gun.archived and gang.credits == 300
    assert_reconciled(gang)
    assert_reconciled(other)


def test_native_direct_link_shows_the_review_and_rechecks_it(client, stash):
    gang, model, gun, _, _ = stash
    response = client.get(sheet(gang), {"reassign": gun.pk})
    dialog = response.context["dialog"]
    panel = island_props(response.content, "gang-sheet")["stashConfirmation"]
    assert "Includes Sight." in dialog["lead"]
    assert panel["revision"] == dialog["revision"]
    assert panel["requestKey"] == dialog["request_key"]
    assert b'name="stash_review"' in response.content
    with operation(gang, actor=gang.owner) as op:
        op.set_status(model, Status.CRITICAL)
    data = {
        "request_key": panel["requestKey"],
        "revision": panel["revision"],
        "stash_review": "1",
        "to": "model",
        "miniature": str(model.pk),
        "return": sheet(gang),
    }
    refused = client.post(dialog["action"], data, follow=True)
    assert b"Review the roster" in refused.content
    gun.refresh_from_db()
    assert gun.stash == gang.stash
    panel, fresh = question(client, gang, gun, "reassign")
    assert panel["choices"][0]["status"] == "Critically Injured"
    response = client.post(dialog["action"], {**data, **fresh})
    assert response.status_code == 302 and response.url == sheet(gang)
    gun.refresh_from_db()
    assert gun.miniature == model
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
def test_two_sales_of_the_same_item_credit_the_gang_once(client, stash):
    gang, _, gun, _, _ = stash
    _, data = question(client, gang, gun, "sell")
    data.update(accessories="sell")
    owner_id = gang.owner_id
    ready = Barrier(2)

    def sell(_):
        close_old_connections()
        try:
            browser = Client()
            browser.force_login(User.objects.get(pk=owner_id))
            ready.wait(timeout=15)
            response = browser.post(command(gang), data, **JSON)
            assert response.status_code == 200
            return response.json()["replay"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(sell, range(2))) == [False, True]
    gang.refresh_from_db()
    assert (gang.credits, gang.stash_rating) == (315, 10)
    assert_reconciled(gang)


def test_an_unlimited_gang_keeps_the_trade_point_refund(client, stash):
    from n26.core.models import Activity

    gang, model, gun, _, _ = stash
    _, old = question(client, gang, gun, "refund")
    from n26.core.reconcile import trade_points_spent_by

    with operation(gang, actor=gang.owner) as op:
        op.set_budget(None)
        activity = op.open_activity(Activity.Kind.FOUNDING, trade_points=3)
    with operation(gang, actor=gang.owner) as op:
        item = op.buy(
            model,
            thing=create_wargear("Rope", price=10),
            trade_points=1,
            activity=activity,
        )
        op.move(item, gang.stash)
    assert trade_points_spent_by(activity, model) == 1
    assert client.post(command(gang), old, **JSON).status_code == 409
    assert client.get(sheet(gang), {"refund": gun.pk}, **JSON).status_code == 404
    panel, data = question(client, gang, item, "refund")
    assert "1 trade point" in panel["lead"] and "¢" not in panel["lead"]
    assert "original allowance" in panel["lead"]
    assert client.post(command(gang), data, **JSON).status_code == 200
    item.refresh_from_db()
    gang.refresh_from_db()
    assert item.archived and item.ledger_entry.trade_points == 0
    assert trade_points_spent_by(activity, model) == 0
    assert gang.credits_unlimited
    assert_reconciled(gang)


def test_queries_stay_level_for_more_accessories_and_destinations(client, stash):
    gang, model, gun, part, loose = stash
    weapon = gun.assignable
    sight = part.assignable
    profile = model.membership.profile

    def measure(count):
        totals = []
        for item, action in (
            (gun, "sell"),
            (gun, "refund"),
            (gun, "reassign"),
            (loose, "reassign"),
        ):
            question(client, gang, item, action)
            with CaptureQueriesContext(connection) as queries:
                panel, _ = question(client, gang, item, action)
            if action == "reassign":
                assert len(panel["choices"]) == count
            if item == gun:
                assert len(panel["attached"]) == count
            totals.append(len(queries))
        return totals

    before = measure(1)
    with operation(gang, actor=gang.owner) as op:
        for index in range(7):
            extra = op.hire(profile, f"Guard {index}", paid=0)
            op.give_weapon(extra, weapon, paid=10)
            op.buy(gun, thing=sight)
    after = measure(8)
    assert all(b <= a for a, b in zip(before, after, strict=True)), (before, after)
    assert_reconciled(gang)
