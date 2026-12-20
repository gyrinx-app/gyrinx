"""Commands on the same model card must leave the enclosing workflow intact."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.models import (
    CounterValue,
    DismissedOffer,
    EquipReceipt,
    LedgerEvent,
    ModelChoiceReceipt,
)
from n26.core.reconcile import assert_reconciled
from n26.library.authoring import (
    create_counter,
    create_pickable,
    create_picklist,
    create_slot,
    create_slot_type,
    revise,
)
from n26.tests.sandbox.actions import assign, found_gang, hire, remove
from n26.tests.test_react_helpers import fighter_edit_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def gang(client, owner, gang_type):
    client.force_login(owner)
    return found_gang("Card tests", gang_type, owner=owner)


@pytest.fixture
def model(gang, make_profile):
    return hire(gang, make_profile("Ganger"), "Rook")


@pytest.fixture
def choice(model):
    kind = create_slot_type("Custom choice")
    pick = create_pickable("First option", kind)
    picks = create_picklist("Options", kind, members=[pick])
    return assign(create_slot("Pick a skill", kind, picks), miniature=model)


def screen(client, model, page="n26-fighter-options"):
    return fighter_edit_props(client.get(reverse(page, args=[model.pk])))


def control(card, label):
    return next(
        part["control"]
        for row in card["details"]
        for part in row["parts"]
        if part.get("control")
        and label in {part["control"].get("name"), part["control"].get("label")}
    )


def command(page, model):
    return {
        "request_key": str(uuid4()),
        "source": "model",
        "card_key": f"{page['navigationKey']}:card:{model.pk}",
    }


def send(client, url, body):
    return client.post(url, body, HTTP_ACCEPT="application/json")


def test_a_model_step_has_one_receipt_and_keeps_the_options_quote(
    client, gang, model, endpoint_result
):
    counter = assign(create_counter("Marks"), miniature=model)
    page = screen(client, model)
    url = control(page["card"], "Marks")["href"]
    data = dict(
        command(page, model), model=str(model.pk), gang=str(gang.pk), change="1"
    )
    saved = endpoint_result(send(client, url, data))
    assert saved == {
        "requestKey": data["request_key"],
        "cardKey": data["card_key"],
        "notice": "Marks saved.",
    }
    replay = endpoint_result(send(client, url, data))
    assert replay["notice"] == "This change was already saved."
    assert CounterValue.objects.get(assignment=counter).value == 1
    assert EquipReceipt.objects.filter(gang=gang).count() == 1
    assert (
        LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.TALLIED).count()
        == 1
    )
    current = screen(client, model)
    assert current["messages"] == []
    assert control(current["card"], "Marks")["tallied"] == 1
    assert current["values"]["selection"] == page["values"]["selection"]
    assert send(client, url, dict(data, change="-1")).status_code == 409
    remove(counter)
    assert endpoint_result(send(client, url, data)) == replay
    rejected = dict(data, request_key=str(uuid4()))
    first = send(client, url, rejected)
    assert first.status_code == 409
    assert first.json()["terminal"] and first.json()["cardKey"] == data["card_key"]
    assert first.json() == send(client, url, rejected).json()
    assert_reconciled(gang)


def test_counter_steps_require_the_same_owner_gang_model_and_assignment(
    client, gang, model, make_profile
):
    other = hire(gang, make_profile("Scout"), "Sparrow")
    counter = assign(create_counter("Marks"), miniature=model)
    url = reverse("n26-tally", args=[counter.pk])
    page = screen(client, model)
    data = dict(
        command(page, model), model=str(model.pk), gang=str(gang.pk), change="1"
    )
    assert client.post(url, data).status_code == 404
    for bad in [{"card_key": "changed"}, {"model": str(other.pk)}, {"gang": "invalid"}]:
        assert send(client, url, {**data, **bad}).status_code == 404
    for bad in [{"request_key": ""}, {"change": "2"}, {"change": "0"}]:
        assert send(client, url, {**data, **bad}).status_code == 422
    assert not EquipReceipt.objects.filter(gang=gang).exists()
    other_model = {**data, **command(page, other), "model": str(other.pk)}
    mismatch = send(client, url, other_model)
    assert mismatch.status_code == 409 and mismatch.json()["terminal"]
    client.logout()
    assert send(client, url, data).status_code == 401
    client.force_login(User.objects.create_user("reader"))
    assert send(client, url, data).status_code == 404
    assert not LedgerEvent.objects.filter(
        gang=gang, kind=LedgerEvent.Kind.TALLIED
    ).exists()
    assert_reconciled(gang)


@pytest.mark.parametrize("route", ["n26-fighter-options", "n26-equip"])
def test_dismiss_on_either_card_then_restore_on_edit(
    client, gang, model, choice, route, endpoint_result
):
    page = screen(client, model, route)
    item = control(page.get("model", page)["card"], "Pick a skill")
    url = item["dismissHref"]
    data = dict(command(page, model), back=item["back"])
    saved = endpoint_result(send(client, url, data))
    assert (
        saved["cardKey"] == data["card_key"]
        and saved["requestKey"] == data["request_key"]
    )
    assert "Dismissed" in saved["notice"]
    assert DismissedOffer.objects.get(gang=gang).slot_key == item["key"]
    response = client.get(reverse("n26-edit-fighter", args=[model.pk]))
    assert not list(response.context["messages"])
    edit = fighter_edit_props(response)
    restore = next(c for c in edit["dismissed"] if c["key"] == item["key"])
    restored = endpoint_result(
        send(client, restore["restoreHref"], {"back": edit["here"]})
    )
    assert restored["outcome"] == "completed"
    replay = endpoint_result(send(client, url, data))
    assert replay["notice"] == "This change was already saved."
    assert not DismissedOffer.objects.filter(gang=gang).exists()
    assert ModelChoiceReceipt.objects.filter(gang=gang).count() == 2
    assert_reconciled(gang)


def test_dismissal_checks_the_card_before_applying_or_recalling_a_change(
    client, gang, model, choice, make_profile
):
    page = screen(client, model)
    item = control(page["card"], "Pick a skill")
    url = item["dismissHref"]
    other = hire(gang, make_profile("Scout"), "Sparrow")
    assert send(client, url, command(page, other)).status_code == 404
    data = command(page, model)
    assert send(client, url, {**data, "card_key": "old-login"}).status_code == 404
    revise(choice.assignable, allow_dismissal=False)
    refused = send(client, url, data)
    assert refused.status_code == 422 and refused.json()["errors"]
    assert not ModelChoiceReceipt.objects.filter(gang=gang).exists()
    remove(choice)
    gone = send(client, url, data)
    assert gone.status_code == 409 and gone.json()["terminal"]
    assert gone.json()["cardKey"] == data["card_key"]
    assert gone.json() == send(client, url, data).json()
    client.logout()
    assert send(client, url, data).status_code == 401
    assert client.post(url, data).status_code == 302
    client.force_login(User.objects.create_user("reader"))
    assert send(client, url, data).status_code == 404
    assert not DismissedOffer.objects.filter(gang=gang).exists()
    assert_reconciled(gang)
