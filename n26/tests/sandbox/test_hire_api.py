"""Hire's HTML and JSON adapters preserve the same acquisition and ledger facts."""

import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import close_old_connections, connections
from django.test import Client
from django.urls import reverse

from n26.core.models import HireReceipt, Miniature
from n26.core.reconcile import assert_reconciled
from n26.library.authoring import offer_option, revise
from n26.tests.sandbox.actions import found_gang

pytestmark = pytest.mark.django_db


@pytest.fixture
def owner():
    return User.objects.create_user("hire-api-owner")


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("Ashen Choir", gang_type, owner=owner, budget=100)


@pytest.fixture
def profile(make_profile):
    return make_profile("Ganger", price=60)


def address(gang, name="n26-hire-command"):
    return reverse(name, args=[gang.pk])


def props(response):
    page = BeautifulSoup(response.content, "html.parser")
    host = page.select_one('[data-react-name="hire"]')
    return json.loads(page.find(id=host["data-react-props"]).string)


def data(profile, **values):
    return {
        "profile": str(profile.pk),
        "selection": "[]",
        "name": "Vex",
        "paid": "",
        "rate": "",
        "request_key": str(uuid4()),
        **values,
    }


class TestEquivalentAdapters:
    @pytest.mark.parametrize("transport", ["html", "json"])
    @pytest.mark.parametrize("paid, expected", [("", 85), ("0", 0), ("40", 40)])
    def test_both_transports_keep_the_same_options_payment_rating_and_destination(
        self, client, owner, gang, profile, transport, paid, expected
    ):
        option = offer_option(profile, "Sword", price=25)
        submitted = data(
            profile,
            selection=json.dumps([str(option.pk)]),
            paid=paid,
            list="all",
            section="Fighters",
        )
        client.force_login(owner)
        name = "n26-hire-fighter" if transport == "html" else "n26-hire-command"
        response = client.post(address(gang, name), submitted)
        next_url = (
            response["Location"] if transport == "html" else response.json()["nextUrl"]
        )
        assert (
            next_url == address(gang, "n26-hire-fighter") + "?list=all&section=Fighters"
        )
        (receipt,) = HireReceipt.objects.filter(gang=gang)
        model = Miniature.objects.get(pk=receipt.miniature_key)
        assert receipt.paid == expected
        assert receipt.payload["selection"] == [str(option.pk)]
        assert model.name == "Vex"
        gang.refresh_from_db()
        assert gang.credits == 100 - expected
        assert gang.rating == 85
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_api_retry_returns_the_committed_hire_after_the_catalogue_changes(
        self, client, owner, gang, profile
    ):
        client.force_login(owner)
        submitted = data(profile, rate="paid")
        first = client.post(address(gang), submitted)
        revise(profile, archived=True)
        replay = client.post(address(gang), submitted)
        assert first.status_code == replay.status_code == 200
        assert first.json() == replay.json()
        assert HireReceipt.objects.filter(gang=gang).count() == 1
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_conflicting_retry_carries_current_figures_without_another_write(
        self, client, owner, gang, profile
    ):
        client.force_login(owner)
        submitted = data(profile, rate="paid")
        assert client.post(address(gang), submitted).status_code == 200
        response = client.post(address(gang), {**submitted, "paid": "0"})
        assert response.status_code == 409
        assert response.json()["errors"]["__all__"]
        figures = {
            item["short"]: item["value"] for item in response.json()["figures"]["items"]
        }
        assert figures["Cr"] == "40¢"
        assert figures["R"] == "60¢"
        assert HireReceipt.objects.filter(gang=gang).count() == 1
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_refused_hire_returns_database_totals_after_rollback(
        self, client, owner, gang, profile
    ):
        client.force_login(owner)
        response = client.post(address(gang), data(profile, paid="101", rate="paid"))
        assert response.status_code == 422
        figures = {
            item["short"]: item["value"] for item in response.json()["figures"]["items"]
        }
        assert figures["Cr"] == "100¢"
        assert figures["R"] == "0¢"
        assert response.json()["figures"]["roster"]["count"] == 0
        assert not HireReceipt.objects.filter(gang=gang).exists()
        gang.refresh_from_db()
        assert_reconciled(gang)

    def test_missing_option_is_a_recoverable_error_with_current_figures(
        self, client, owner, gang, profile
    ):
        client.force_login(owner)
        response = client.post(address(gang), data(profile, selection='["missing"]'))
        assert response.status_code == 422
        assert response.json()["errors"]["selection"]
        assert response.json()["figures"]["roster"]["count"] == 0


class TestAccessAndProjection:
    def test_anonymous_json_calls_do_not_redirect_to_html(self, client, gang, profile):
        assert client.post(address(gang), data(profile)).status_code == 401
        preview = reverse("n26-hire-preview", args=[gang.pk, profile.pk])
        assert client.get(preview).status_code == 401

    def test_another_owner_cannot_read_preview_or_hire(self, client, gang, profile):
        client.force_login(User.objects.create_user("other-hirer"))
        assert client.post(address(gang), data(profile)).status_code == 404
        assert (
            client.get(
                reverse("n26-hire-preview", args=[gang.pk, profile.pk])
            ).status_code
            == 404
        )

    def test_json_hire_requires_csrf(self, owner, gang, profile):
        client = Client(enforce_csrf_checks=True)
        client.force_login(owner)
        response = client.post(
            address(gang), data(profile), HTTP_ACCEPT="application/json"
        )
        assert response.status_code == 403
        assert response["Content-Type"].startswith("application/json")
        assert not HireReceipt.objects.filter(gang=gang).exists()

    def test_page_contains_one_owner_and_no_alpine_inside_it(
        self, client, owner, gang, profile
    ):
        client.force_login(owner)
        response = client.get(
            address(gang, "n26-hire-fighter"), {"hire": str(profile.pk)}
        )
        delivered = props(response)
        assert delivered["confirmation"]
        assert delivered["values"]["selection"] == "[]"
        assert delivered["values"]["rate"] == "paid"
        assert delivered["commandHref"] == address(gang)
        page = BeautifulSoup(response.content, "html.parser")
        root = page.select_one('[data-react-name="hire"]')
        assert not root.select("[x-data], [hx-get], [data-react-name]")
        assert "no-store" in response["Cache-Control"]

    def test_lazy_preview_uses_stable_option_keys_and_is_privately_cached(
        self, client, owner, gang, profile
    ):
        option = offer_option(profile, "Sword", price=25)
        client.force_login(owner)
        response = client.get(
            reverse("n26-hire-preview", args=[gang.pk, profile.pk]),
            {"selection": json.dumps([str(option.pk)])},
        )
        assert response.status_code == 200
        assert "private" in response["Cache-Control"]
        assert "max-age=300" in response["Cache-Control"]
        assert response.json()["preview"]["name"] == "Ganger"
        assert "library_author_help" not in response.content.decode()


@pytest.mark.parametrize("transport", ["html", "json"])
def test_an_untouched_confirmation_keeps_its_displayed_payment_after_a_price_change(
    client, owner, gang, profile, transport
):
    client.force_login(owner)
    confirmation = props(
        client.get(address(gang, "n26-hire-fighter"), {"hire": str(profile.pk)})
    )
    assert confirmation["values"]["paid"] == confirmation["values"]["quoted"] == "60"
    revise(profile, price=80)
    name = "n26-hire-fighter" if transport == "html" else "n26-hire-command"
    response = client.post(address(gang, name), confirmation["values"])
    assert response.status_code == (302 if transport == "html" else 200)
    receipt = HireReceipt.objects.get(gang=gang)
    assert receipt.paid == 60
    gang.refresh_from_db()
    assert gang.credits == 40
    assert gang.rating == 60
    assert_reconciled(gang)


def live_offer(client, gang, profile, **query):
    path = address(gang, "n26-hire-fighter")
    response = client.get(
        path,
        {"hire": str(profile.pk), "selection": "[]", **query},
        HTTP_ACCEPT="application/json",
    )
    assert response.status_code == 200
    assert {"no-store", "private"} <= set(response["Cache-Control"].split(", "))
    assert "Accept" in response["Vary"]
    offer = response.json()
    assert "sections" not in offer and offer["csrfToken"]
    assert offer["commandHref"] == address(gang)
    assert offer["values"]["review"]
    return offer


def test_another_hire_returns_the_updated_roster(
    client, owner, gang, profile, endpoint_result
):
    client.force_login(owner)
    offer = offer_option(profile, "Sword", price=25)
    choice = json.dumps([str(offer.pk)])
    first = live_offer(
        client, gang, profile, list="all", section="Soldiers", selection=choice
    )
    assert (
        first["back"]
        == address(gang, "n26-hire-fighter") + "?list=all&section=Soldiers"
    )
    deep_link = client.get(
        address(gang, "n26-hire-fighter"),
        {
            "list": "all",
            "section": "Soldiers",
            "hire": str(profile.pk),
            "selection": choice,
        },
    )
    initial = props(deep_link)
    assert initial["initialSelection"] == {str(profile.pk): [str(offer.pk)]}
    form = first["values"]
    assert initial["values"]["review"] == form["review"]
    assert form["selection"] == choice
    assert form["quoted"] == form["paid"] == "85"
    assert json.loads(form["choice_names"]) == []
    data = {**form, "name": "Axiom", "after": "another", "paid": "40", "rate": ""}
    outcome = endpoint_result(client.post(first["commandHref"], data))
    assert outcome["nextUrl"] == "" and outcome["requestKey"] == form["request_key"]
    assert "Axiom" in outcome["message"] and "40¢" in outcome["message"]
    assert outcome["figures"]["roster"]["models"] == [{"name": "Axiom", "rating": 85}]
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (60, 85)
    stamp = gang.modified
    repeat = client.post(address(gang), data).json()
    assert (
        repeat["figures"] == outcome["figures"] and "already hired" in repeat["message"]
    )
    gang.refresh_from_db()
    assert gang.modified == stamp
    fresh = live_offer(client, gang, profile, selection=choice)["values"]
    assert fresh["request_key"] != form["request_key"]
    second = client.post(
        address(gang), {**fresh, "name": "Lumen", "paid": "0", "after": "another"}
    )
    assert second.json()["figures"]["roster"]["count"] == 2
    assert HireReceipt.objects.filter(gang=gang).count() == 2
    page = props(client.get(address(gang, "n26-hire-fighter")))
    assert not page["messages"]
    assert page["figures"] == second.json()["figures"]
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (60, 85)
    assert_reconciled(gang)


def test_a_live_retry_recognises_a_receipt_saved_before_deployment(
    client, owner, gang, profile
):
    client.force_login(owner)
    offer = live_offer(client, gang, profile)["values"]
    previous = {key: value for key, value in offer.items() if key != "review"}
    assert client.post(address(gang), previous).status_code == 200
    original = HireReceipt.objects.get(gang=gang)
    assert "review" not in original.payload
    gang.refresh_from_db()
    before = gang.modified
    retry = client.post(address(gang), {**offer, "after": "equip"})
    assert retry.status_code == 200
    assert retry.json()["nextUrl"] == reverse(
        "n26-equip", args=[original.miniature_key]
    )
    assert "already hired" in retry.json()["message"]
    changed = client.post(address(gang), {**offer, "after": "equip", "paid": "1"})
    assert changed.status_code == 409
    gang.refresh_from_db()
    assert gang.credits == 40
    assert gang.modified == before
    assert HireReceipt.objects.filter(gang=gang).count() == 1
    assert_reconciled(gang)


def test_equip_uses_the_saved_fighter_until_it_leaves(
    client, owner, gang, profile, endpoint_result
):
    from n26.tests.sandbox.actions import remove

    client.force_login(owner)
    data = {
        **live_offer(client, gang, profile)["values"],
        "after": "equip",
        "name": "Night",
    }
    outcome = endpoint_result(client.post(address(gang), data))
    receipt = HireReceipt.objects.get(gang=gang)
    model = Miniature.objects.get(pk=receipt.miniature_key)
    assert outcome["nextUrl"] == reverse("n26-equip", args=[model.pk])
    assert outcome["figures"] is None
    assert client.post(address(gang), data).json()["nextUrl"] == outcome["nextUrl"]
    remove(model.membership)
    replay = client.post(address(gang), data).json()
    assert replay["nextUrl"] == "" and "no longer on the roster" in replay["message"]
    assert replay["figures"]["roster"]["count"] == 0
    assert HireReceipt.objects.filter(gang=gang).count() == 1
    gang.refresh_from_db()
    assert_reconciled(gang)


@pytest.mark.parametrize("after", ["another", "equip"])
def test_arrival_questions_precede_the_chosen_destination(
    client, owner, gang, profile, after
):
    from urllib.parse import parse_qs, urlsplit

    from n26.library.authoring import (
        add_built_in,
        create_interstitial,
        create_pickable,
        create_picklist,
        create_slot,
        create_slot_type,
    )

    slot_type = create_slot_type("Specialisation")
    pick = create_pickable("Scout", slot_type)
    picklist = create_picklist("Specialisations", slot_type, members=[pick])
    slot = create_slot("Specialisation", slot_type, picklist)
    add_built_in(profile, slot)
    create_interstitial(
        "Specialisation", title="Choose a specialisation", slots=[slot], staged=False
    )
    client.force_login(owner)
    decision = live_offer(client, gang, profile, list="all", section="Showcase")
    data = {**decision["values"], "after": after}
    next_url = client.post(address(gang), data).json()["nextUrl"]
    receipt = HireReceipt.objects.get(gang=gang)
    expected = (
        reverse("n26-equip", args=[receipt.miniature_key])
        if after == "equip"
        else decision["back"]
    )
    assert urlsplit(next_url).path == reverse("n26-next", args=[gang.pk])
    params = parse_qs(urlsplit(next_url).query)
    assert params["ask"] and params["next"] == [expected]
    assert client.post(address(gang), data).json()["nextUrl"] == next_url
    native = client.post(address(gang, "n26-hire-fighter"), data)
    assert native.status_code == 302 and native.url == next_url
    assert HireReceipt.objects.filter(gang=gang).count() == 1
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_reviewed_payment_and_roster_survive_a_rejection(client, owner, gang, profile):
    client.force_login(owner)
    data = {
        **live_offer(client, gang, profile)["values"],
        "after": "another",
        "name": "Brass",
        "paid": "105",
    }
    for amount in ("105", "6.5", "-1", "abc"):
        response = client.post(address(gang), {**data, "paid": amount})
        assert response.status_code == 422 and response.json()["errors"]["paid"]
        assert response.json()["rejectedKey"] == data["request_key"]
        if amount != "105":
            assert response.json()["errors"]["paid"] == [
                "Enter a whole number from 0 to 100,000."
            ]
        assert response.json()["figures"]["roster"]["count"] == 0
    assert not HireReceipt.objects.filter(gang=gang).exists()
    assert client.post(address(gang), {**data, "paid": "45"}).status_code == 200
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (55, 45)
    assert_reconciled(gang)


def test_an_expired_offer_cannot_charge_a_new_price_or_use_an_old_roster(
    client, owner, gang, profile
):
    client.force_login(owner)
    offer = live_offer(client, gang, profile)
    data = {
        **offer["values"],
        "after": "another",
        "name": "Glow",
        "paid": "",
        "rate": "",
    }
    revise(profile, price=65)
    response = client.post(address(gang), data)
    assert response.status_code == 409 and response.json()["errors"]["__all__"]
    assert not HireReceipt.objects.filter(gang=gang).exists()
    refreshed = live_offer(client, gang, profile)["values"]
    assert refreshed["paid"] == "65"
    another = live_offer(client, gang, profile)["values"]
    assert (
        client.post(
            address(gang), {**refreshed, "after": "another", "paid": "10"}
        ).status_code
        == 200
    )
    expired = client.post(address(gang), {**another, "after": "another"})
    assert (
        expired.status_code == 409 and expired.json()["figures"]["roster"]["count"] == 1
    )
    assert HireReceipt.objects.filter(gang=gang).count() == 1
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (90, 10)
    assert_reconciled(gang)


def test_a_review_is_scoped_to_the_owner_and_selected_options(
    client, owner, gang, profile
):
    left = offer_option(profile, "Left", price=10)
    right = offer_option(profile, "Right", price=10)
    client.force_login(owner)
    data = {
        **live_offer(client, gang, profile, selection=json.dumps([str(left.pk)]))[
            "values"
        ],
        "after": "another",
    }
    wrong = {**data, "selection": json.dumps([str(right.pk)])}
    for body in (wrong, {**data, "review": ""}):
        assert client.post(address(gang), body).status_code == 409
    client.force_login(User.objects.create_user("another-hirer"))
    assert (
        client.get(
            address(gang, "n26-hire-fighter"),
            {"hire": profile.pk},
            HTTP_ACCEPT="application/json",
        ).status_code
        == 404
    )
    assert client.post(address(gang), data).status_code == 404
    assert not HireReceipt.objects.filter(gang=gang).exists()
    assert_reconciled(gang)


def test_a_new_required_option_needs_review_even_at_the_same_price(
    client, owner, gang, profile
):
    client.force_login(owner)
    offer = live_offer(client, gang, profile)["values"]
    required = offer_option(profile, "With a respirator", price=0)
    current = live_offer(client, gang, profile)["values"]
    assert current["quoted"] == offer["quoted"]
    assert json.loads(current["selection"]) == [str(required.pk)]
    response = client.post(address(gang), {**offer, "after": "another"})
    assert response.status_code == 409
    assert not HireReceipt.objects.filter(gang=gang).exists()
    assert_reconciled(gang)


def test_an_unavailable_selection_can_be_reviewed_after_a_lost_response(
    client, owner, gang, profile
):
    client.force_login(owner)
    option = offer_option(profile, "Standard")
    offer = live_offer(client, gang, profile)["values"]
    data = {**offer, "after": "another"}
    option.delete()
    for _ in range(2):
        response = client.post(address(gang), data)
        assert response.status_code == 409 and response.json()["errors"]["selection"]
    assert not HireReceipt.objects.filter(gang=gang).exists()
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("retry", [False, True])
def test_simultaneous_hires_check_the_review_inside_the_lock(
    owner, gang, profile, retry
):
    clients = (Client(), Client())
    for client in clients:
        client.force_login(owner)
    forms = [live_offer(client, gang, profile)["values"] for client in clients]
    if retry:
        forms[1] = forms[0]
    ready = Barrier(2)

    def save(index):
        close_old_connections()
        try:
            ready.wait(timeout=10)
            response = clients[index].post(
                address(gang), {**forms[index], "paid": "30", "after": "another"}
            )
            return response.status_code, response.json()["figures"]["roster"]["count"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        saved = list(pool.map(save, range(2)))
    assert sorted(saved) == [(200, 1), (200 if retry else 409, 1)]
    assert HireReceipt.objects.filter(gang=gang).count() == 1
    gang.refresh_from_db()
    assert (gang.credits, gang.rating) == (70, 30)
    assert_reconciled(gang)


def test_loading_a_confirmation_does_not_scale_with_options_or_roster(
    client, owner, gang, profile, monkeypatch
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from n26.tests.sandbox.actions import hire

    def no_catalogue(*args, **kwargs):
        raise AssertionError("A confirmation should not draw all profiles")

    monkeypatch.setattr("n26.core.views.hire.catalogue_data", no_catalogue)
    client.force_login(owner)
    offer_option(profile, "Standard")
    hire(gang, profile, "A", paid=0)

    def measure():
        live_offer(client, gang, profile)
        with CaptureQueriesContext(connection) as queries:
            live_offer(client, gang, profile)
        return len(queries)

    first = measure()
    for n in range(7):
        offer_option(profile, f"Option {n}")
        hire(gang, profile, f"Model {n}", paid=0)
    assert measure() <= first
    gang.refresh_from_db()
    assert_reconciled(gang)
