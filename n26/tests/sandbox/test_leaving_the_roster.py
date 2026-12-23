"""Verify fighter deletion and refunds, including the option to stash paid equipment first.
Deletion retains spending; refunds return recorded payments. Stashed equipment keeps its
recorded rating, while free equipment is removed with the fighter.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import Assignment, LedgerEvent, Miniature, ModelChoiceReceipt
from n26.core.operations import Operation, Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.render import render_gang
from n26.tests.sandbox.actions import (
    create_weapon,
    found_gang,
    give_weapon,
    hire,
)
from n26.tests.test_react_helpers import fighter_edit_props, island_props

pytestmark = pytest.mark.django_db

HIRE_PRICE = 55
GUN_PRICE = 30


@pytest.fixture
def owner(db):

    return User.objects.create_user("player")


@pytest.fixture
def gang(gang_type, owner):
    return found_gang("The Ashen Choir", gang_type, owner=owner, budget=1000)


@pytest.fixture
def vex(gang, make_profile, make_statline):
    profile = make_profile("Ganger", price=HIRE_PRICE)
    make_statline(profile)
    return hire(gang, profile, "Vex", paid=HIRE_PRICE)


@pytest.fixture
def armed(vex, default_pack):
    """Fighter with a paid gun and a free knife to distinguish salvage and refund
    eligibility.
    """
    give_weapon(vex, create_weapon("Autogun", price=GUN_PRICE), paid=GUN_PRICE)
    give_weapon(vex, create_weapon("Knife", price=0), paid=0)
    return vex


def delete_url(miniature):
    return reverse("n26-delete-fighter", args=[miniature.pk])


def refund_url(miniature):
    return reverse("n26-refund-fighter", args=[miniature.pk])


def roster(gang):
    return list(
        Miniature.objects.filter(membership__gang=gang, membership__archived=False)
    )


class TestTheDialogs:
    """Represent dialog state in the URL and display the refund calculation."""

    def test_the_edit_menu_offers_both_ways_out(self, client, owner, gang, armed):
        client.force_login(owner)
        response = client.get(reverse("n26-edit-fighter", args=[armed.pk]))
        hrefs = {item["href"] for item in fighter_edit_props(response)["menu"]}
        gang_url = reverse("n26-gang", args=[gang.pk])
        assert f"{gang_url}?refund={armed.pk}" in hrefs
        assert f"{gang_url}?delete={armed.pk}" in hrefs

    def test_only_the_owner_gets_edit_and_leaving_controls(
        self, client, owner, gang, armed
    ):
        path = reverse("n26-gang", args=[gang.pk])
        public = client.get(path).content.decode()
        assert f"?refund={armed.pk}" not in public
        assert f"?delete={armed.pk}" not in public

        client.force_login(owner)
        (member,) = island_props(client.get(path), "gang-sheet")["members"]
        assert member["editHref"] == reverse("n26-edit-fighter", args=[armed.pk])
        links = [item["href"] for item in member["menu"]["items"]]
        assert f"{path}?refund={armed.pk}" in links
        assert f"{path}?delete={armed.pk}" in links

    def test_the_refund_dialog_quotes_paid_not_worth(self, client, owner, gang, armed):
        """The full refund includes 55 credits for hiring and 30 for the gun; stashing the
        gun returns only the hire payment.
        """
        client.force_login(owner)
        url = reverse("n26-gang", args=[gang.pk])
        body = client.get(f"{url}?refund={armed.pk}").content.decode()
        assert f"Refund {HIRE_PRICE + GUN_PRICE}¢" in body
        assert f"Stash kit, refund {HIRE_PRICE}¢" in body

    def test_a_fighter_with_nothing_bought_gets_no_stash_button(
        self, client, owner, gang, vex
    ):
        client.force_login(owner)
        url = reverse("n26-gang", args=[gang.pk])
        body = client.get(f"{url}?delete={vex.pk}").content.decode()
        assert "Delete everything" in body
        assert "Stash their kit" not in body

    def test_get_on_the_act_reopens_the_question(self, client, owner, gang, vex):
        client.force_login(owner)
        response = client.get(delete_url(vex))
        assert response.status_code == 302
        assert f"?delete={vex.pk}" in response.url


class TestDeleting:
    def test_everything_goes_and_the_money_stays_spent(
        self, client, owner, gang, armed
    ):
        client.force_login(owner)
        credits_before = gang.credits
        response = client.post(delete_url(armed))
        assert response.status_code == 302
        gang.refresh_from_db()
        assert roster(gang) == []
        assert gang.credits == credits_before
        assert gang.rating == 0
        assert render_gang(gang).stash == []
        assert_reconciled(gang)

    def test_stashing_the_kit_keeps_only_what_was_bought(
        self, client, owner, gang, armed
    ):
        """Keep the paid gun at its recorded rating and remove the free knife with the
        fighter.
        """
        client.force_login(owner)
        client.post(delete_url(armed), {"kit": "stash"})
        gang.refresh_from_db()
        assert roster(gang) == []
        sheet = render_gang(gang)
        assert [(line.name, line.rating) for line in sheet.stash] == [
            ("Autogun", GUN_PRICE)
        ]
        assert gang.rating == 0
        assert gang.stash_rating == GUN_PRICE
        assert_reconciled(gang)

    def test_a_stranger_gets_a_404(self, client, gang, armed):
        client.force_login(User.objects.create_user("someone-else"))
        assert client.post(delete_url(armed)).status_code == 404
        assert len(roster(gang)) == 1


class TestRefunding:
    def test_what_was_paid_comes_back_every_credit_and_no_more(
        self, client, owner, gang, armed
    ):
        """Return the recorded hire and gun payments; the free knife contributes no refund."""
        client.force_login(owner)
        client.post(refund_url(armed))
        gang.refresh_from_db()
        assert roster(gang) == []
        assert gang.credits == 1000
        assert gang.rating == 0
        assert_reconciled(gang)

    def test_stashing_the_kit_refunds_the_fighter_alone(
        self, client, owner, gang, armed
    ):
        client.force_login(owner)
        client.post(refund_url(armed), {"kit": "stash"})
        gang.refresh_from_db()
        assert roster(gang) == []
        # Keep the gun's payment spent and transfer its rating to the stash; refund only
        # the hire payment.
        assert gang.credits == 1000 - GUN_PRICE
        assert gang.stash_rating == GUN_PRICE
        assert gang.rating == 0
        assert_reconciled(gang)


class TestAGangWithNoBudget:
    """Unlimited-credit gangs expose deletion without refunds. A direct refund request must
    follow deletion behaviour without returning credits.
    """

    @pytest.fixture
    def unbudgeted(self, gang):
        gang.starting_credits = None
        gang.save(update_fields=["starting_credits"])
        return gang

    def test_the_edit_menu_offers_no_refund(self, client, owner, unbudgeted, armed):
        client.force_login(owner)
        body = client.get(reverse("n26-edit-fighter", args=[armed.pk])).content.decode()
        assert f"?delete={armed.pk}" in body
        assert f"?refund={armed.pk}" not in body

    def test_a_refund_address_asks_the_delete_question(
        self, client, owner, unbudgeted, armed
    ):
        """Show deletion choices when the gang has no finite credit budget."""
        client.force_login(owner)
        url = reverse("n26-gang", args=[unbudgeted.pk])
        body = client.get(f"{url}?refund={armed.pk}").content.decode()
        assert "Delete everything" in body
        assert "Stash their kit, then delete" in body
        assert "Refund everything" not in body

    def test_a_refund_post_deletes_and_returns_nothing(
        self, client, owner, unbudgeted, armed
    ):
        client.force_login(owner)
        credits_before = unbudgeted.credits
        client.post(refund_url(armed))
        unbudgeted.refresh_from_db()
        assert roster(unbudgeted) == []
        assert unbudgeted.credits == credits_before
        assert unbudgeted.rating == 0
        assert_reconciled(unbudgeted)


class TestTheSameRefundArrivingTwice:
    """Repeated refund, sale or removal requests can hold independently loaded stale
    assignments. Recheck under the gang lock so only the first request changes money or
    history.
    """

    @pytest.fixture
    def loaded_twice(self, vex):
        from n26.core.models import Assignment

        gun = give_weapon(
            vex, create_weapon("Autogun", price=GUN_PRICE), paid=GUN_PRICE
        )
        as_loaded = Assignment.objects.select_related("ledger_entry")
        return as_loaded.get(pk=gun.pk), as_loaded.get(pk=gun.pk)

    def test_a_second_refund_of_the_same_line_returns_nothing(self, gang, loaded_twice):
        from n26.core.models import LedgerEvent
        from n26.tests.sandbox.actions import refund

        first, second = loaded_twice
        refund(first)
        assert refund(second) is None

        gang.refresh_from_db()
        assert_reconciled(gang)
        assert gang.credits == 1000 - HIRE_PRICE
        assert first.ledger_events.filter(kind=LedgerEvent.Kind.REFUNDED).count() == 1

    def test_a_second_sale_of_the_same_line_pays_nothing(self, gang, loaded_twice):
        from n26.core.models import LedgerEvent
        from n26.tests.sandbox.actions import sell

        first, second = loaded_twice
        proceeds = sell(first)
        assert sell(second) is None

        gang.refresh_from_db()
        assert_reconciled(gang)
        assert gang.credits == 1000 - HIRE_PRICE - GUN_PRICE + proceeds
        assert first.ledger_events.filter(kind=LedgerEvent.Kind.SOLD).count() == 1

    def test_a_second_removal_of_the_same_line_writes_nothing(self, gang, loaded_twice):
        from n26.core.models import LedgerEvent
        from n26.tests.sandbox.actions import remove

        first, second = loaded_twice
        remove(first)
        assert remove(second) is None

        gang.refresh_from_db()
        assert_reconciled(gang)
        assert first.ledger_events.filter(kind=LedgerEvent.Kind.REMOVED).count() == 1


def _dialog(client, model, kind="refund", *, editor=False):
    if editor:
        url = reverse("n26-edit-fighter", args=[model.pk])
        return client.get(
            url, {"departure": kind}, HTTP_ACCEPT="application/json"
        ).json()["page"]["departureDialog"]
    response = client.get(reverse(f"n26-{kind}-fighter", args=[model.pk]), follow=True)
    return island_props(response, "model-departure")


def _confirm(client, dialog, kit="with", **kwargs):
    return client.post(
        dialog["commandHref"],
        {"kit": kit, "request_key": dialog["offer"]["requestKey"], **kwargs},
        HTTP_ACCEPT="application/json",
    )


@pytest.mark.parametrize("editor", [True, False])
@pytest.mark.parametrize("kind", ["refund", "delete"])
@pytest.mark.parametrize("kit", ["with", "stash"])
def test_confirm_departure(client, gang, armed, editor, kind, kit, endpoint_result):
    client.force_login(gang.owner)
    page = _dialog(client, armed, kind, editor=editor)
    offer = page["offer"]
    assert offer["models"] == ["Vex"]
    assert offer["kind"] == kind
    assert offer["gear"] == ["Autogun"] and offer["fixed"] == ["Knife"]
    assert offer["full"] == ("85¢" if kind == "refund" else "")
    assert offer["partial"] == ("55¢" if kind == "refund" else "")
    receipt = endpoint_result(_confirm(client, page, kit))
    assert receipt == {
        "nextUrl": reverse("n26-gang", args=[gang.pk]),
        "outcome": "saved",
        "requestKey": offer["requestKey"],
    }
    events = LedgerEvent.objects.filter(gang=gang).count()
    replay = _confirm(client, page, kit)
    assert replay.json() == receipt
    assert len(list(get_messages(replay.wsgi_request))) == 1
    assert LedgerEvent.objects.filter(gang=gang).count() == events
    assert ModelChoiceReceipt.objects.filter(gang=gang).count() == 1
    assert (
        _confirm(client, page, "with" if kit == "stash" else "stash").status_code == 404
    )
    gang.refresh_from_db()
    assert roster(gang) == []
    assert gang.rating == 0
    assert gang.stash_rating == (GUN_PRICE if kit == "stash" else 0)
    assert gang.credits == (915 if kind == "delete" else 1000 - gang.stash_rating)
    assert_reconciled(gang)


@pytest.mark.parametrize("kind", ["delete", "refund"])
def test_recover_only_an_owned_departure(client, gang, armed, kind):
    client.force_login(gang.owner)
    edit = reverse("n26-edit-fighter", args=[armed.pk])
    link = f"{edit}?departure={kind}"
    page = fighter_edit_props(client.get(link))["departureDialog"]
    assert _confirm(client, page).status_code == 200
    assert client.get(edit).status_code == 404
    response = client.get(link, follow=True)
    assert response.redirect_chain == [(f"{page['sheetHref']}?{kind}={armed.pk}", 302)]
    assert client.get(edit, {"departure": "other"}).status_code == 404
    recovery = island_props(response, "model-departure")
    assert recovery["offer"] is None
    assert recovery["recoveryKey"] == page["recoveryKey"]
    assert recovery["commandHref"] == page["commandHref"]
    assert _confirm(client, page).status_code == 200
    client.force_login(User.objects.create_user("reader"))
    assert client.get(link).status_code == 404
    assert (
        b'data-react-name="model-departure"'
        not in client.get(page["sheetHref"], {kind: str(armed.pk)}).content
    )
    assert _confirm(client, page).status_code == 404
    client.force_login(gang.owner)
    with operation(gang, actor=gang.owner) as op:
        op.archive_gang()
    assert _confirm(client, page).status_code == 404


def test_protected_confirmation(gang, armed):
    client = Client(enforce_csrf_checks=True)
    url = reverse("n26-model-departure-command", args=[armed.pk])
    assert client.get(url).status_code == 405
    viewer = Client()
    assert viewer.post(url, {}).status_code == 401
    client.force_login(gang.owner)
    dialog = _dialog(client, armed, "delete")
    assert _confirm(client, dialog).status_code == 403
    csrf = {"csrfmiddlewaretoken": dialog["csrfToken"]}
    assert _confirm(client, dialog, request_key="", **csrf).status_code == 404
    assert (
        client.post(delete_url(armed), csrf, HTTP_ACCEPT="application/json").status_code
        == 404
    )
    assert (
        _confirm(
            client, dialog, request_key=[dialog["offer"]["requestKey"]] * 2, **csrf
        ).status_code
        == 404
    )
    assert (
        _confirm(
            client,
            {**dialog, "commandHref": url.replace(str(armed.pk), str(gang.pk))},
            **csrf,
        ).status_code
        == 404
    )
    assert (
        client.post(
            refund_url(armed), {**csrf, "request_key": dialog["offer"]["requestKey"]}
        ).status_code
        == 404
    )
    viewer.force_login(User.objects.create_user("next-player"))
    assert _confirm(viewer, dialog).status_code == 404
    assert len(roster(gang)) == 1
    assert not ModelChoiceReceipt.objects.exists()
    assert _confirm(client, dialog, **csrf).status_code == 200
    gang.refresh_from_db()
    assert gang.rating == 0 and gang.credits == 915
    assert_reconciled(gang)


@pytest.mark.parametrize("kind", ["delete", "refund"])
def test_native_confirmations_share_the_signed_review(client, gang, armed, kind):
    client.force_login(gang.owner)
    page = _dialog(client, armed, kind)
    invalid = _confirm(client, page, "")
    assert invalid.status_code == 422 and invalid.json()["errors"]["kit"]
    key = invalid.json()["offer"]["requestKey"]
    assert key and key != page["offer"]["requestKey"]
    url = reverse(f"n26-{kind}-fighter", args=[armed.pk])
    response = client.post(url, {"request_key": key})
    assert response.status_code == 302 and response.url == page["sheetHref"]
    assert (
        _confirm(client, {**page, "offer": invalid.json()["offer"]}).status_code == 200
    )
    gang.refresh_from_db()
    assert gang.credits == (1000 if kind == "refund" else 915)
    assert_reconciled(gang)


def test_same_price_replacement_requires_review(client, gang, armed):
    from n26.tests.sandbox.actions import refund

    client.force_login(gang.owner)
    page = _dialog(client, armed)
    gun = Assignment.objects.get(miniature=armed, weapon__name="Autogun")
    refund(gun)
    give_weapon(armed, gun.weapon, paid=GUN_PRICE)
    before = LedgerEvent.objects.count()
    refused = _confirm(client, page, "stash")
    assert refused.status_code == 409
    replacement = refused.json()["offer"]
    assert replacement["gear"] == page["offer"]["gear"]
    assert replacement["full"] == "85¢"
    assert _confirm(client, page, "stash").status_code == 409
    assert (
        client.post(
            refund_url(armed),
            {"request_key": page["offer"]["requestKey"], "kit": "stash"},
        ).status_code
        == 302
    )
    assert LedgerEvent.objects.count() == before and len(roster(gang)) == 1
    assert _confirm(client, {**page, "offer": replacement}, "stash").status_code == 200
    gang.refresh_from_db()
    assert gang.credits == 970 and gang.stash_rating == 30
    assert_reconciled(gang)


def test_a_refused_move_is_atomic_and_terminal(client, gang, armed, monkeypatch):
    client.force_login(gang.owner)
    page = _dialog(client, armed)
    original = Operation.move

    def refused(*args, **kwargs):
        original(*args, **kwargs)
        raise Refusal("The stash cannot accept this equipment.")

    before = LedgerEvent.objects.count()
    with monkeypatch.context() as patch:
        patch.setattr(Operation, "move", refused)
        response = _confirm(client, page, "stash")
    assert response.status_code == 409
    assert "stash cannot accept" in response.json()["errors"]["__all__"][0]
    assert _confirm(client, page, "stash").status_code == 409
    assert LedgerEvent.objects.count() == before and len(roster(gang)) == 1
    gang.refresh_from_db()
    assert gang.stash_rating == 0 and gang.credits == 915
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("same", [True, False])
def test_two_submissions_lose_one_model(client, gang, armed, same):
    client.force_login(gang.owner)
    original = _dialog(client, armed)
    other = original if same else _dialog(client, armed, "delete", editor=True)
    barrier = Barrier(2, timeout=30)

    def confirm(page):
        close_old_connections()
        try:
            browser = Client()
            browser.cookies.update(client.cookies)
            barrier.wait()
            return _confirm(browser, page, "stash").status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = list(pool.map(confirm, [original, other]))
    assert sorted(statuses) == ([200, 200] if same else [200, 409])
    assert (
        LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.MOVED).count() == 1
    )
    assert ModelChoiceReceipt.objects.filter(gang=gang).count() == (1 if same else 2)
    gang.refresh_from_db()
    assert not roster(gang) and gang.stash_rating == 30
    assert gang.credits == (970 if statuses[0] == 200 else 915)
    assert_reconciled(gang)


def test_loading_a_kit_review_uses_constant_queries(client, gang, armed):
    client.force_login(gang.owner)

    def count():
        with CaptureQueriesContext(connection) as queries:
            page = _dialog(client, armed, editor=True)
        return len(queries), len(page["offer"]["gear"])

    count()
    initial, size = count()
    for name in range(7):
        give_weapon(armed, create_weapon(f"Rifle {name}", price=5), paid=5)
    assert count() == (initial, size + 7)


def test_recovery_hides_only_its_own_confirmation(client, gang, armed, make_profile):
    client.force_login(gang.owner)
    other = hire(gang, make_profile("Companion", price=5), "Sable", paid=5)
    page = _dialog(client, armed)
    extra = _dialog(client, other, "delete")
    assert _confirm(client, page, "stash").status_code == 200
    assert _confirm(client, extra).status_code == 200
    response = client.get(page["sheetHref"], {"refund": str(armed.pk)})
    assert b"Deleted Sable." in response.content
    assert b"Refunded Vex" not in response.content
    assert _confirm(client, page, "stash").status_code == 200
    assert client.get(page["sheetHref"]).content.count(b"Refunded Vex") == 1


def test_another_tabs_removal_cannot_be_claimed_as_this_refund(client, gang, armed):
    client.force_login(gang.owner)
    refund = _dialog(client, armed)
    delete = _dialog(client, armed, "delete")
    assert _confirm(client, delete).status_code == 200
    response = _confirm(client, refund)
    assert response.status_code == 409
    assert response.json()["offer"] is None
    assert response.json()["requestKey"] == refund["offer"]["requestKey"]
    assert _confirm(client, refund).json() == response.json()
    gang.refresh_from_db()
    assert gang.credits == 915
    assert_reconciled(gang)


def test_guest_never_gets_a_departure_offer_for_an_ownerless_gang(
    rf, gang_type, make_profile, make_statline
):
    from django.contrib.auth.models import AnonymousUser
    from django.contrib.sessions.backends.db import SessionStore

    from n26.core.views.gangs import gang_sheet

    gang = found_gang("The Drifters", gang_type, owner=None, budget=1000)
    profile = make_profile("Ganger", price=HIRE_PRICE)
    make_statline(profile)
    model = hire(gang, profile, "Vex", paid=HIRE_PRICE)
    request = rf.get(reverse("n26-gang", args=[gang.pk]), {"refund": str(model.pk)})
    request.user = AnonymousUser()
    request.session = SessionStore()
    context = gang_sheet(request, gang.pk).context_data
    assert context["leaving"] is None
    assert context["yours"] is False
