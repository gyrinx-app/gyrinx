"""Founding and cloning commit one result, even if the browser misses the reply."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import Assignment, CreationReceipt, Gang, Miniature
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.library.authoring import create_weapon
from n26.library.models import GangType
from n26.tests.sandbox.actions import found_gang, hire
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def roster(client, owner, gang_type, make_profile, make_statline):
    gang = found_gang("Ash", gang_type, owner=owner, budget=500)
    profile = make_profile("Ganger", price=50)
    make_statline(profile)
    source = hire(gang, profile, "Vex", paid=50)
    weapon = create_weapon("Stub gun", price=5)
    with operation(gang, actor=owner) as op:
        op.give_weapon(source, weapon, paid=5)
    client.force_login(owner)
    return gang, source


def founding(client):
    return island_props(client.get(reverse("n26-create-gang")), "create-gang")


def cloning(client, source):
    route = "n26-clone-gang" if isinstance(source, Gang) else "n26-clone-fighter"
    return island_props(client.get(reverse(route, args=[source.pk])), "clone-form")


def command(client, page, body):
    return client.post(page["commandHref"], body, **JSON)


def test_found_once(client, owner, gang_type, endpoint_result, monkeypatch):
    client.force_login(owner)
    page = founding(client)
    body = {
        "request_key": page["requestKey"],
        "name": "Nocturnes",
        "gang_type": str(gang_type.pk),
        "colour": "red",
        "starting_credits": "0",
    }
    events = []
    monkeypatch.setattr("n26.analytics.record", lambda *args, **kw: events.append(args))
    response = command(client, page, body)
    data = endpoint_result(response)
    gang = Gang.objects.get(owner=owner)
    assert gang.name == "Nocturnes" and gang.colour == "red"
    assert gang.starting_credits == gang.credits == 0
    assert data == {
        "outcome": "saved",
        "requestKey": body["request_key"],
        "nextUrl": reverse("n26-gang", args=[gang.pk]),
    }
    retry = command(client, page, body)
    assert retry.json() == data
    assert len(list(get_messages(retry.wsgi_request))) == 1
    assert len(events) == 1
    assert client.post(page["action"], body).url == data["nextUrl"]
    assert len(events) == 1
    assert_reconciled(gang)
    assert Gang.objects.count() == CreationReceipt.objects.count() == 1


def test_shared_gang_copy(client, roster, endpoint_result, monkeypatch):
    gang, source = roster
    reader = User.objects.create_user("reader")
    client.force_login(reader)
    page = cloning(client, gang)
    body = {"request_key": page["requestKey"], "name": "Gold"}
    events = []
    monkeypatch.setattr("n26.analytics.record", lambda *args, **kw: events.append(args))
    saved = endpoint_result(command(client, page, body))
    clone = Gang.objects.get(owner=reader)
    assert saved["nextUrl"] == reverse("n26-gang", args=[clone.pk])
    assert clone.credits == 445 and clone.name == "Gold"
    member = Miniature.objects.get(membership__gang=clone)
    assert member.pk != source.pk and member.name == source.name
    assert (
        Assignment.objects.filter(miniature_root=member, weapon__isnull=False).count()
        == 1
    )
    with operation(gang, actor=gang.owner) as op:
        op.rename(source, "Changed")
    assert command(client, page, body).json() == saved
    assert len(events) == 1
    assert Gang.objects.count() == 2
    member.refresh_from_db()
    assert member.name == "Vex"
    assert_reconciled(clone)
    assert_reconciled(gang)


def test_model_copy(client, roster, endpoint_result, monkeypatch):
    gang, source = roster
    page = cloning(client, source)
    assert page["quote"] == {"price": 55, "available": 445, "count": 1}
    body = {"request_key": page["requestKey"], "name": "Crow"}
    events = []
    monkeypatch.setattr("n26.analytics.record", lambda *args, **kw: events.append(args))
    data = endpoint_result(command(client, page, body))
    copy = Miniature.objects.get(membership__gang=gang, name="Crow")
    assert data["nextUrl"] == reverse("n26-edit-fighter", args=[copy.pk])
    assert (
        Assignment.objects.filter(miniature_root=copy, weapon__isnull=False).count()
        == 1
    )
    with operation(gang, actor=gang.owner) as op:
        op.rename(copy, "Flint")
    assert client.post(page["action"], body).url == data["nextUrl"]
    assert command(client, page, body).json() == data
    assert len(events) == 1
    copy.refresh_from_db()
    gang.refresh_from_db()
    assert copy.name == "Flint" and gang.credits == 390
    assert Miniature.objects.count() == 2
    assert_reconciled(gang)


@pytest.mark.parametrize("change", ["balance", "equipment"])
def test_a_new_price_or_balance_requires_review(client, roster, change):
    gang, source = roster
    page = cloning(client, source)
    body = {"request_key": page["requestKey"], "name": "Rook"}
    with operation(gang, actor=gang.owner) as op:
        if change == "equipment":
            op.give_weapon(source, create_weapon("Knife", price=10), paid=10)
        else:
            op.adjust_credits(-10)
    refusal = command(client, page, body)
    assert refusal.status_code == 422
    facts = refusal.json()
    changed = "price of the copy" if change == "equipment" else "gang’s balance"
    assert f"{changed} has changed" in facts["errors"]["__all__"][0]
    assert facts["quote"] == {
        "price": 65 if change == "equipment" else 55,
        "available": 435,
        "count": 1,
    }
    assert Miniature.objects.count() == 1
    assert command(client, page, body).json() == facts
    assert (
        command(client, page, {**body, "request_key": facts["nextKey"]}).status_code
        == 200
    )
    gang.refresh_from_db()
    assert gang.credits == 435 - facts["quote"]["price"]
    assert_reconciled(gang)


def test_a_refused_clone_cannot_begin_to_succeed_after_a_top_up(client, roster):
    gang, source = roster
    with operation(gang, actor=gang.owner) as op:
        op.adjust_credits(-430)
    page = cloning(client, source)
    body = {"request_key": page["requestKey"], "name": "Flint"}
    refusal = command(client, page, body)
    assert refusal.status_code == 422
    assert "Not enough credits" in refusal.json()["errors"]["__all__"][0]
    with operation(gang, actor=gang.owner) as op:
        op.adjust_credits(100)
    retry = command(client, page, body)
    assert retry.status_code == 422
    assert retry.json()["quote"]["available"] == 115
    assert retry.json()["errors"] == refusal.json()["errors"]
    assert Miniature.objects.count() == 1
    assert_reconciled(gang)


def test_field_errors_rotate_the_key_once_and_preserve_the_input(
    client, owner, gang_type
):
    client.force_login(owner)
    page = founding(client)
    body = {
        "request_key": page["requestKey"],
        "name": " ",
        "gang_type": str(gang_type.pk),
        "colour": "invisible",
        "starting_credits": "2147483648",
    }
    failed = command(client, page, body)
    assert failed.status_code == 422
    data = failed.json()
    assert set(data["errors"]) == {"name", "colour", "starting_credits"}
    assert data["requestKey"] != data["nextKey"]
    assert command(client, page, body).json() == data
    native = island_props(client.post(page["action"], body), "create-gang")
    assert native["requestKey"] == data["nextKey"]
    assert native["startingCredits"]["value"] == "2147483648"
    assert native["name"]["errors"] == data["errors"]["name"]
    valid = {**body, "name": "Ash", "colour": "red", "starting_credits": "100"}
    assert command(client, page, valid).status_code == 409
    assert not Gang.objects.exists()
    assert (
        command(client, page, {**valid, "request_key": data["nextKey"]}).status_code
        == 200
    )
    assert Gang.objects.get().credits == 100


def test_refusal_rolls_back_the_gang_and_all_children(
    client, owner, gang_type, monkeypatch
):
    from n26.core.operations import Operation

    client.force_login(owner)
    page = founding(client)
    body = {
        "request_key": page["requestKey"],
        "gang_type": str(gang_type.pk),
        "name": "Ash",
    }
    original = Operation.found

    def refused(op, kind):
        original(op, kind)
        raise Refusal("Choose another type.")

    monkeypatch.setattr(Operation, "found", refused)
    response = command(client, page, body)
    assert response.status_code == 422
    assert response.json()["errors"] == {"__all__": ["Choose another type."]}
    assert not Gang.objects.exists()
    assert not Assignment.objects.exists()
    assert CreationReceipt.objects.get().errors == response.json()["errors"]


@pytest.mark.parametrize("which", ["new", "gang", "model"])
def test_old_unkeyed_forms_retain_intent_without_writing(client, roster, which):
    gang, source = roster
    page = (
        founding(client)
        if which == "new"
        else cloning(client, gang if which == "gang" else source)
    )
    body = {
        "name": "Planned",
        "gang_type": str(gang.gang_type_id),
        "colour": "red",
        "starting_credits": "0",
    }
    native = island_props(
        client.post(page["action"], body),
        "create-gang" if which == "new" else "clone-form",
    )
    assert native["requestKey"] == ""
    assert native["name"]["value"] == "Planned" and "Reload" in native["errors"][0]
    assert command(client, page, body).status_code == 409
    assert not CreationReceipt.objects.exists()
    assert Gang.objects.count() == Miniature.objects.count() == 1


def test_actor_route_input_and_csrf_checks(client, roster):
    gang, source = roster
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(gang.owner)
    page = cloning(secure, gang)
    body = {"request_key": page["requestKey"], "name": "Ash"}
    assert command(secure, page, body).status_code == 403
    assert secure.get(page["commandHref"]).status_code == 405
    assert command(client, cloning(client, source), body).status_code == 409
    assert command(client, founding(client), body).status_code == 409
    client.force_login(User.objects.create_user("reader"))
    assert command(client, page, body).status_code == 409
    assert not CreationReceipt.objects.exists()
    before = command(secure, page, {**body, "csrfmiddlewaretoken": page["csrfToken"]})
    assert before.status_code == 200
    assert (
        command(
            secure,
            page,
            {**body, "name": "Changed", "csrfmiddlewaretoken": page["csrfToken"]},
        ).status_code
        == 409
    )
    assert command(client, page, body).status_code == 409
    client.logout()
    assert command(client, page, body).status_code == 401
    client.force_login(gang.owner)
    assert command(client, page, body).json() == before.json()
    assert Gang.objects.count() == 2


@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("kind", ["model", "gang"])
def test_removed_source_only_allows_recovery(client, roster, saved, kind):
    gang, model = roster
    source = model if kind == "model" else gang
    page = cloning(client, source)
    body = {"request_key": page["requestKey"], "name": "Ash II"}
    if saved:
        result = command(client, page, body).json()
    with operation(gang, actor=gang.owner) as op:
        if kind == "model":
            op.remove(model.membership)
        else:
            op.archive_gang()
    assert client.get(page["action"]).status_code == 404
    assert client.get(page["action"] + "?recover=1").status_code == 404
    check = island_props(client.get(page["recoveryHref"]), "clone-form")
    assert check["unavailable"] and not check["requestKey"]
    assert check["recoveryKey"] == page["recoveryKey"]
    retry = command(client, check, body)
    if saved:
        assert retry.json() == result
    else:
        assert retry.status_code == 422 and retry.json()["unavailable"]
        assert command(client, check, body).status_code == 422
        assert not CreationReceipt.objects.get().gang_key
    client.force_login(User.objects.create_user("other"))
    assert client.get(page["recoveryHref"]).status_code == 404
    assert command(client, page, body).status_code == 404


def test_removed_result_does_not_create_a_replacement(client, roster):
    gang, source = roster
    page = cloning(client, source)
    body = {"request_key": page["requestKey"], "name": "Crow"}
    command(client, page, body)
    copy = Miniature.objects.get(name="Crow")
    with operation(gang, actor=gang.owner) as op:
        op.remove(copy.membership)
    result = command(client, page, body)
    assert result.json()["nextUrl"] == reverse("n26-gangs")
    assert Miniature.objects.count() == 2
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("kind", ["model", "gang", "new"])
def test_concurrent_delivery_commits_one_creation(client, roster, kind):
    gang, source = roster
    page = (
        founding(client)
        if kind == "new"
        else cloning(client, gang if kind == "gang" else source)
    )
    body = {
        "name": "Gold",
        "request_key": page["requestKey"],
        "gang_type": str(gang.gang_type_id),
    }
    gate = Barrier(2, timeout=30)

    def save(_):
        close_old_connections()
        try:
            browser = Client()
            browser.cookies.update(client.cookies)
            gate.wait()
            response = command(browser, page, body)
            assert response.status_code == 200
            return response.json()
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        one, two = pool.map(save, range(2))
    assert one == two and CreationReceipt.objects.count() == 1
    if kind == "model":
        assert Miniature.objects.filter(name="Gold").count() == 1
        gang.refresh_from_db()
        assert gang.credits == 390
        assert_reconciled(gang)
    else:
        assert_reconciled(Gang.objects.get(name="Gold"))


def test_type_choices_and_clone_prices_use_fixed_query_counts(client, roster):
    gang, source = roster

    def count(load):
        load()
        with CaptureQueriesContext(connection) as recorded:
            load()
        return len(recorded)

    def choose():
        return founding(client)["gangTypes"]

    def price():
        return cloning(client, source)["quote"]

    before = count(choose), count(price)
    for i in range(8):
        GangType.objects.create(name=f"House {i}")
        with operation(gang, actor=gang.owner) as op:
            op.give_weapon(source, create_weapon(f"Blade {i}", price=2), paid=2)
    assert len(choose()) >= 9
    assert price()["price"] == 71
    assert before == (count(choose), count(price))


def test_a_partial_response_cannot_both_confirm_and_question_the_copy(client, roster):
    gang, source = roster
    other = cloning(client, gang)
    page = cloning(client, source)
    body = {"request_key": page["requestKey"], "name": ""}
    refusal = command(client, page, body).json()
    body = {"request_key": refusal["nextKey"], "name": "Crow"}
    saved = command(client, page, body)
    assert saved.status_code == 200
    # Another tab's unrelated confirmation still belongs to the player.
    extra = command(client, other, {"request_key": other["requestKey"], "name": "Gold"})
    assert extra.status_code == 200
    recovery = client.get(refusal["recoveryHref"])
    assert b"Cloned Ash as Gold." in recovery.content
    assert b"Cloned Vex as Crow." not in recovery.content
    assert command(client, page, body).json() == saved.json()
    destination = client.get(saved.json()["nextUrl"])
    assert destination.content.count(b"Your earlier save was confirmed.") == 1
