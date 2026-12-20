"""Edit, Equip and Options use the same reviewed fighter commands."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import EquipReceipt, LedgerEvent
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.tests.sandbox.actions import (
    create_weapon,
    found_campaign,
    found_gang,
    give_weapon,
    hire,
)

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def fighter(client, owner, gang_type, make_profile):
    client.force_login(owner)
    gang = found_gang("Night Watch", gang_type, owner=owner, budget=500)
    model = hire(gang, make_profile("Ganger", price=80), "Mara", paid=80)
    gang.refresh_from_db()
    return model


def dialog(client, model, kind):
    address = reverse("n26-edit-fighter", args=[model.pk])
    response = client.get(address, {kind: 1 if kind == "rating" else model.pk}, **JSON)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    page = response.json()["page"]
    assert page["id"] == str(model.pk)
    if kind in {"rename", "rating"}:
        data = page[kind + "Dialog"]
        return data["actionUrl"], {
            "review": data["review"],
            "request_key": str(uuid4()),
        }
    confirmation = page["statusDialog"]
    assert confirmation["kind"] == kind
    return confirmation["action"], {
        "sheet": page["gangId"],
        "revision": confirmation["revision"],
        "request_key": str(uuid4()),
    }


def test_confirmed_name_is_replayed_only_for_the_original_fighter(
    client, fighter, make_profile, endpoint_result
):
    gang = fighter.gang
    other = hire(gang, make_profile("Scout"), "Bex")
    url, data = dialog(client, fighter, "rename")
    other_url, other_data = dialog(client, other, "rename")
    invalid = client.post(url, dict(data, name=" "), **JSON)
    assert invalid.status_code == 422 and invalid.json()["errors"]["name"]
    data["name"] = "Sable"
    assert client.post(other_url, data, **JSON).status_code == 409
    saved = endpoint_result(client.post(url, data, **JSON))
    assert saved["requestKey"] == data["request_key"]
    assert client.post(url, dict(data, name="Changed"), **JSON).status_code == 409
    assert (
        client.post(
            other_url, dict(data, review=other_data["review"]), **JSON
        ).status_code
        == 409
    )
    stale = client.post(url, dict(data, request_key=str(uuid4()), name="Late"), **JSON)
    assert stale.status_code == 409 and stale.json()["code"] == "detail_changed"
    assert "“Sable”" in stale.json()["errors"]["__all__"][0]
    _, later = dialog(client, fighter, "rename")
    endpoint_result(client.post(url, dict(later, name="Flint"), **JSON))
    replay = endpoint_result(client.post(url, data, **JSON))
    assert replay["replay"] and replay["revision"] == saved["revision"]
    fighter.refresh_from_db()
    other.refresh_from_db()
    assert (fighter.name, other.name) == ("Flint", "Bex")
    assert gang.ledger_events.filter(kind=LedgerEvent.Kind.RENAMED).count() == 2
    assert_reconciled(gang)


def test_reviewed_rating_changes_once_and_can_be_reset(
    client, fighter, endpoint_result
):
    gang = fighter.gang
    url, data = dialog(client, fighter, "rating")
    invalid = client.post(url, dict(data, rating=""), **JSON)
    assert invalid.status_code == 422 and invalid.json()["errors"]["rating"]
    data["rating"] = "125"
    result = endpoint_result(client.post(url, data, **JSON))
    assert result["requestKey"] == data["request_key"]
    assert endpoint_result(client.post(url, data, **JSON))["replay"]
    assert (
        client.post(url, dict(data, act="remove-override"), **JSON).status_code == 409
    )
    stale = client.post(url, dict(data, request_key=str(uuid4()), rating="100"), **JSON)
    assert stale.status_code == 409
    assert "125¢" in stale.json()["errors"]["__all__"][0]
    gang.refresh_from_db()
    assert (gang.rating, gang.credits) == (125, 420)
    _, current = dialog(client, fighter, "rating")
    clear = dict(current, act="remove-override")
    endpoint_result(client.post(url, clear, **JSON))
    assert endpoint_result(client.post(url, clear, **JSON))["replay"]
    gang.refresh_from_db()
    assert (gang.rating, gang.credits) == (80, 420)
    assert gang.ledger_events.filter(kind=LedgerEvent.Kind.RATING_SET).count() == 1
    assert gang.ledger_events.filter(kind=LedgerEvent.Kind.RATING_RESET).count() == 1
    assert_reconciled(gang)


@pytest.mark.parametrize("kind", ["rename", "rating"])
def test_replays_and_conflicts_leave_the_gang_untouched(client, fighter, kind):
    gang = fighter.gang
    url, data = dialog(client, fighter, kind)
    data.update(name="Nell", rating="105")
    assert client.post(url, data, **JSON).status_code == 200
    gang.refresh_from_db()
    saved = gang.modified, gang.stash.modified
    assert client.post(url, data, **JSON).json()["replay"]
    gang.refresh_from_db()
    assert (gang.modified, gang.stash.modified) == saved
    stale = client.post(url, dict(data, request_key=str(uuid4())), **JSON)
    assert stale.status_code == 409
    gang.refresh_from_db()
    assert (gang.modified, gang.stash.modified) == saved
    assert_reconciled(gang)


def test_rating_overflow_is_shown_on_the_invalid_control(client, fighter):
    give_weapon(fighter, create_weapon("Lasgun", price=15), paid=15)
    url, data = dialog(client, fighter, "rating")
    result = client.post(url, dict(data, rating=str(2**31 - 1)), **JSON)
    assert result.status_code == 422
    assert "too large" in result.json()["errors"]["rating"][0]
    assert not EquipReceipt.objects.filter(gang=fighter.gang).exists()
    assert_reconciled(fighter.gang)


def test_a_name_changed_outside_the_editor_invalidates_the_review(
    client, fighter, owner
):
    url, data = dialog(client, fighter, "rename")
    with operation(fighter.gang, actor=owner) as op:
        op.rename(fighter, "Kit")
    result = client.post(url, dict(data, name="Late"), **JSON)
    assert result.status_code == 409
    fighter.refresh_from_db()
    assert fighter.name == "Kit"
    assert_reconciled(fighter.gang)


def test_status_uses_the_reviewed_paid_kit(client, fighter, endpoint_result):
    gang = fighter.gang
    url, data = dialog(client, fighter, "status")
    give_weapon(fighter, create_weapon("Lasgun", price=15), paid=15)
    stale = client.post(url, dict(data, status="dead", kit="lost"), **JSON)
    assert stale.status_code == 409 and stale.json()["code"] == "sheet_changed"
    _, latest = dialog(client, fighter, "status")
    latest.update(status="dead", kit="stash")
    for replay in (False, True):
        result = endpoint_result(client.post(url, latest, **JSON))
        assert result["replay"] == replay
        assert result["requestKey"] == latest["request_key"]
    fighter.refresh_from_db()
    gang.refresh_from_db()
    assert (fighter.status, gang.rating, gang.stash_rating) == (Status.DEAD, 0, 15)
    assert_reconciled(gang)


def test_ransom_uses_the_reviewed_recipient_and_funds(
    client, fighter, campaign_type, gang_type, owner, endpoint_result
):
    gang = fighter.gang
    campaign = found_campaign("Bridges", campaign_type, owner=owner)
    other = found_gang("Rivals", gang_type, owner=owner, budget=100)
    with campaign_operation(campaign, actor=owner) as op:
        op.add_gang(gang)
    with operation(gang, actor=owner) as op:
        op.set_status(fighter, Status.RANSOMED)
    url, data = dialog(client, fighter, "ransom")
    payment = {"credits": "30", "to": str(other.pk), "outcome": "paid"}
    with campaign_operation(campaign, actor=owner) as op:
        op.add_gang(other)
    assert client.post(url, {**data, **payment}, **JSON).status_code == 409
    _, stale = dialog(client, fighter, "ransom")
    with operation(gang, actor=owner) as op:
        op.set_budget(400)
    assert client.post(url, {**stale, **payment}, **JSON).status_code == 409
    _, current = dialog(client, fighter, "ransom")
    for replay in (False, True):
        result = endpoint_result(client.post(url, {**current, **payment}, **JSON))
        assert result["requestKey"] == current["request_key"]
        assert result["replay"] == replay
    for item in (gang, other, fighter):
        item.refresh_from_db()
    assert (gang.credits, other.credits, fighter.status) == (290, 130, Status.RECOVERY)
    assert_reconciled(gang)
    assert_reconciled(other)


@pytest.mark.parametrize("kind", ["rename", "rating", "status"])
def test_only_the_owner_can_submit_or_recover_the_original_dialog(
    client, fighter, owner, kind
):
    url, data = dialog(client, fighter, kind)
    data.update(name="Sable", rating="115", status="recovery")
    assert client.post(url, data, **JSON).status_code == 200
    with operation(fighter.gang, actor=owner) as op:
        op.remove(fighter.membership)
    before = LedgerEvent.objects.filter(gang=fighter.gang).count()
    assert client.post(url, data, **JSON).json()["replay"]
    assert (
        client.post(url, dict(data, request_key=str(uuid4())), **JSON).status_code
        == 404
    )
    client.logout()
    assert client.post(url, data, **JSON).status_code == 401
    client.force_login(User.objects.create_user("reader"))
    assert client.post(url, data, **JSON).status_code == 404
    assert LedgerEvent.objects.filter(gang=fighter.gang).count() == before
    assert_reconciled(fighter.gang)


@pytest.mark.django_db(transaction=True)
def test_two_deliveries_of_the_same_rename_have_one_effect(client, fighter, owner):
    url, data = dialog(client, fighter, "rename")
    data["name"] = "Bastion"
    start = Barrier(2)

    def save(_):
        close_old_connections()
        try:
            tab = Client()
            tab.force_login(User.objects.get(pk=owner.pk))
            start.wait(timeout=15)
            response = tab.post(url, data, **JSON)
            assert response.status_code == 200
            return response.json().get("replay", False)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == [False, True]
    assert EquipReceipt.objects.filter(gang=fighter.gang).count() == 1
    assert fighter.gang.ledger_events.filter(kind=LedgerEvent.Kind.RENAMED).count() == 1
    assert_reconciled(fighter.gang)


def test_confirmation_read_cost_is_bounded(client, fighter, make_profile):
    def counts():
        result = []
        for kind in ("status", "rename", "rating"):
            with CaptureQueriesContext(connection) as queries:
                dialog(client, fighter, kind)
            result.append(len(queries))
        return result

    gun = create_weapon("Lasgun", price=5)
    profile = make_profile("Scout", price=10)
    give_weapon(fighter, gun, paid=5)
    hire(fighter.gang, profile, "Scout", paid=10)
    counts()
    before = counts()
    for i in range(8):
        hire(fighter.gang, profile, f"Scout {i}", paid=10)
        give_weapon(fighter, gun, paid=5)
    for initial, repeated in zip(before, counts(), strict=True):
        assert repeated <= initial
