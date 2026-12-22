"""The roster reviewed by the gang owner stays the boundary of each change."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connections
from django.http import Http404
from django.urls import reverse

from n26.core import gang_sheet_changes as changes
from n26.core.campaigns import campaign_operation
from n26.core.models import Gang, LedgerEvent
from n26.core.operations import NotEnoughCredits, Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.status import Status
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import (
    create_weapon,
    found_campaign,
    found_gang,
    give_weapon,
    hire,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def crew(campaign_type, gang_type, make_profile):
    owner = User.objects.create_user("crew")
    campaign = found_campaign("Canal Ward", campaign_type, owner=owner)
    gang = found_gang("Engineers", gang_type, owner=owner)
    profile = make_profile("Driver", price=80)
    one = hire(gang, profile, "Kitt", paid=80)
    two = hire(gang, profile, "Sal", paid=80)
    with campaign_operation(campaign, actor=owner) as op:
        op.add_gang(gang)
        op.set_budget(400)
    with operation(gang, actor=owner) as op:
        op.set_status(one, Status.RECOVERY)
        op.set_status(two, Status.RECOVERY)
    gang.refresh_from_db()
    return owner, gang, one, two, campaign


def reviewed(gang, change):
    if change == changes.clean_house:
        revision = changes.recovery_review(gang)["revision"]
    else:
        membership = changes.active_campaign_membership(gang)
        revision = changes.budget_revision(
            gang, changes.budget_signature(gang, membership)
        )
    return changes.Review(uuid4(), revision)


@pytest.mark.parametrize("change", [changes.clean_house, changes.use_campaign_budget])
@pytest.mark.django_db(transaction=True)
def test_only_the_original_request_takes_effect_on_concurrent_retry(crew, change):
    owner, gang, one, two, _ = crew
    review = reviewed(gang, change)
    ready = Barrier(2)

    def save(_):
        close_old_connections()
        try:
            subject = Gang.objects.get(pk=gang.pk)
            actor = User.objects.get(pk=owner.pk)
            ready.wait(timeout=10)
            return change(subject, actor, review).replay
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == [False, True]
    event = LedgerEvent.objects.get(gang=gang, request_key=review.key)
    assert event.actor == owner
    gang.refresh_from_db()
    one.refresh_from_db()
    two.refresh_from_db()
    if change == changes.clean_house:
        assert event.kind == LedgerEvent.Kind.STATUS_SET
        assert LedgerEvent.objects.filter(gang=gang, batch=event.batch).count() == 2
        assert (one.status, two.status) == (Status.ACTIVE, Status.ACTIVE)
        assert gang.credits_unlimited
    else:
        assert event.kind == LedgerEvent.Kind.BUDGET_SET
        assert gang.credits == 240
        assert (one.status, two.status) == (Status.RECOVERY, Status.RECOVERY)
    with pytest.raises(Refusal, match="different change"):
        change(gang, owner, replace(review, revision="other"))
    assert_reconciled(gang)


@pytest.mark.parametrize("change", [changes.clean_house, changes.use_campaign_budget])
def test_access_is_checked_again_after_locking_even_for_a_retry(crew, change):
    owner, gang, *_ = crew
    review = reviewed(gang, change)
    change(gang, owner, review)
    with pytest.raises(Http404):
        change(gang, User.objects.create_user("reader"), review)
    assert_reconciled(gang)


def test_a_new_spell_in_recovery_is_a_new_decision(crew):
    owner, gang, one, two, _ = crew
    review = reviewed(gang, changes.clean_house)
    with operation(gang, actor=owner) as op:
        op.set_status(one, Status.ACTIVE)
        op.set_status(one, Status.RECOVERY)
    with pytest.raises(changes.SheetChanged, match="models in Recovery"):
        changes.clean_house(gang, owner, review)
    one.refresh_from_db()
    two.refresh_from_db()
    assert (one.status, two.status) == (Status.RECOVERY, Status.RECOVERY)
    assert not LedgerEvent.objects.filter(gang=gang, request_key=review.key).exists()

    latest = reviewed(gang, changes.clean_house)
    assert changes.clean_house(gang, owner, latest).cleared == 2
    with operation(gang, actor=owner) as op:
        op.set_status(two, Status.RECOVERY)
    assert changes.clean_house(gang, owner, latest).replay
    two.refresh_from_db()
    assert two.status == Status.RECOVERY
    assert_reconciled(gang)


@pytest.mark.parametrize("change", ["amount", "rejoin", "value", "finite"])
def test_applying_a_budget_requires_the_reviewed_membership_and_figures(crew, change):
    owner, gang, one, _, campaign = crew
    review = reviewed(gang, changes.use_campaign_budget)
    if change == "amount":
        with campaign_operation(campaign, actor=owner) as op:
            op.set_budget(500)
    elif change == "rejoin":
        with campaign_operation(campaign, actor=owner) as op:
            op.remove_gang(changes.active_campaign_membership(gang))
            op.set_budget(None)
            op.add_gang(gang)
            op.set_budget(400)
    elif change == "value":
        with operation(gang, actor=owner) as op:
            op.set_status(one, Status.DEAD)
    else:
        with operation(gang, actor=owner) as op:
            op.set_budget(800)
    with pytest.raises(changes.SheetChanged):
        changes.use_campaign_budget(gang, owner, review)
    gang.refresh_from_db()
    assert gang.starting_credits == (800 if change == "finite" else None)
    assert not LedgerEvent.objects.filter(gang=gang, request_key=review.key).exists()
    assert_reconciled(gang)


def test_budget_settlement_and_receipt_roll_back_together(crew):
    owner, gang, _, _, campaign = crew
    with campaign_operation(campaign, actor=owner) as op:
        op.set_budget(100)
    review = reviewed(gang, changes.use_campaign_budget)
    with pytest.raises(NotEnoughCredits):
        changes.use_campaign_budget(gang, owner, review)
    gang.refresh_from_db()
    assert gang.credits_unlimited
    assert not LedgerEvent.objects.filter(gang=gang, request_key=review.key).exists()
    assert_reconciled(gang)


def test_a_settled_budget_can_be_confirmed_after_leaving(crew):
    owner, gang, _, _, campaign = crew
    review = reviewed(gang, changes.use_campaign_budget)
    changes.use_campaign_budget(gang, owner, review)
    with campaign_operation(campaign, actor=owner) as op:
        op.remove_gang(changes.active_campaign_membership(gang))
    assert changes.use_campaign_budget(gang, owner, review).replay
    gang.refresh_from_db()
    assert gang.credits == 240
    assert_reconciled(gang)


JSON = {"HTTP_ACCEPT": "application/json"}


def read_sheet(client, gang):
    response = client.get(reverse("n26-gang-sheet-data", args=[gang.pk]), **JSON)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    return response.json()


def open_status(client, gang, model, kind="status"):
    response = client.get(reverse("n26-gang", args=[gang.pk]), {kind: model.pk}, **JSON)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    data = response.json()["data"]
    return data["action"], {
        "sheet": str(gang.pk),
        "request_key": str(uuid4()),
        "revision": data["revision"],
    }


def test_a_single_sheet_mount_and_the_live_read_agree(client, crew):
    owner, gang, *_ = crew
    client.force_login(owner)
    response = client.get(reverse("n26-gang", args=[gang.pk]))
    data = island_props(response.content, "gang-sheet")
    current = read_sheet(client, gang)
    assert data["csrfToken"] and current["csrfToken"]
    for key in [
        "viewer",
        "gangId",
        "href",
        "readHref",
        "name",
        "figures",
        "budget",
        "campaign",
        "members",
        "commands",
        "activities",
        "menu",
        "links",
        "stash",
    ]:
        assert data[key] == current[key], key
    assert data["viewer"] == str(owner.pk)
    assert data["budget"]["remaining"] == 240
    assert data["activities"]["recovery"]["names"] == ["Kitt", "Sal"]
    assert client.post(data["readHref"], {}, **JSON).status_code == 405


def test_an_ownerless_gang_is_readable_without_management_controls(
    client, gang_type, make_profile
):
    gang = found_gang("Drifters", gang_type, owner=None, budget=300)
    model = hire(gang, make_profile("Scout", price=40), "Torch", paid=40)
    page = client.get(reverse("n26-gang", args=[gang.pk]), {"status": model.pk})
    assert page.status_code == 200
    for sheet in (island_props(page.content, "gang-sheet"), read_sheet(client, gang)):
        assert sheet["owner"] is sheet["activities"] is sheet["commands"] is None
        assert sheet["confirmation"] is None
        assert not sheet["links"]["edit"]
        assert not sheet["members"][0]["card"]["stored"]["statusHref"]
    assert_reconciled(gang)


def test_a_confirmed_status_can_be_recalled_after_the_model_leaves(client, crew):
    owner, gang, model, *_ = crew
    client.force_login(owner)
    url, data = open_status(client, gang, model)
    data["status"] = "active"
    assert client.post(url, data, **JSON).json()["replay"] is False
    with operation(gang, actor=owner) as op:
        op.remove(model.membership)
    before = LedgerEvent.objects.filter(gang=gang).count()
    assert client.post(url, data, **JSON).json()["replay"] is True
    assert client.post(url, {**data, "status": "dead"}, **JSON).status_code == 404
    client.force_login(User.objects.create_user("another-owner"))
    assert client.post(url, data, **JSON).status_code == 404
    assert LedgerEvent.objects.filter(gang=gang).count() == before
    assert_reconciled(gang)


def test_sheet_and_paid_kit_review_keep_queries_bounded(
    client, gang_type, make_profile
):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    owner = User.objects.create_user("patrol")
    gang = found_gang("Signal", gang_type, owner=owner)
    profile = make_profile("Runner", price=60)
    model = hire(gang, profile, "Scout", paid=60)
    weapon = create_weapon("Carbine", price=10)
    give_weapon(model, weapon, paid=10)
    client.force_login(owner)
    url = reverse("n26-gang", args=[gang.pk])
    live = reverse("n26-gang-sheet-data", args=[gang.pk])

    def measure(count):
        totals = []
        for path, args, headers in (
            (url, {}, {}),
            (live, {}, JSON),
            (url, {"status": model.pk}, JSON),
        ):
            assert client.get(path, args, **headers).status_code == 200
            with CaptureQueriesContext(connection) as queries:
                response = client.get(path, args, **headers)
            assert response.status_code == 200
            if args:
                assert response.json()["data"]["revision"]
            else:
                sheet = (
                    response.json()
                    if headers
                    else island_props(response.content, "gang-sheet")
                )
                assert len(sheet["members"]) == count
            totals.append(len(queries))
        return totals

    small = measure(1)
    for i in range(1, 8):
        extra = hire(gang, profile, f"Scout {i}", paid=60)
        give_weapon(extra, weapon, paid=10)
        give_weapon(model, weapon, paid=10)
    large = measure(8)
    assert all(after <= before for before, after in zip(small, large, strict=True)), (
        small,
        large,
    )
    assert_reconciled(gang)


def test_clean_house_updates_the_whole_roster_once(client, crew, endpoint_result):
    owner, gang, one, two, _ = crew
    client.force_login(owner)
    sheet = read_sheet(client, gang)
    url = sheet["commands"]["clean"]
    data = {
        "revision": sheet["activities"]["recovery"]["revision"],
        "request_key": str(uuid4()),
    }
    assert client.post(url, {}, **JSON).status_code == 422
    first = endpoint_result(client.post(url, data, **JSON))
    assert first["requestKey"] == data["request_key"]
    assert not first["replay"]
    assert "2 models" in first["message"]
    changed = read_sheet(client, gang)
    assert changed["activities"]["recovery"] is None
    assert all(
        row["card"]["stored"]["status"] == "active" for row in changed["members"]
    )
    with operation(gang, actor=owner) as op:
        op.set_status(two, Status.RECOVERY)
    retry = endpoint_result(client.post(url, data, **JSON))
    assert retry["replay"]
    stale = client.post(url, {**data, "request_key": str(uuid4())}, **JSON)
    assert stale.status_code == 409
    assert stale.json()["code"] == "sheet_changed"
    assert read_sheet(client, gang)["activities"]["recovery"]["names"] == ["Sal"]
    one.refresh_from_db()
    two.refresh_from_db()
    assert (one.status, two.status) == (Status.ACTIVE, Status.RECOVERY)
    assert_reconciled(gang)


def test_campaign_budget_replaces_the_prompt_with_credits(
    client, crew, endpoint_result
):
    owner, gang, _, _, campaign = crew
    client.force_login(owner)
    previous = read_sheet(client, gang)["budget"]
    url = previous["useHref"]
    key = str(uuid4())
    with campaign_operation(campaign, actor=owner) as op:
        op.set_budget(500)
    attempt = {"revision": previous["revision"], "request_key": key}
    stale = client.post(url, attempt, **JSON)
    assert stale.status_code == 409 and stale.json()["code"] == "sheet_changed"
    gang.refresh_from_db()
    assert gang.credits_unlimited
    current = read_sheet(client, gang)["budget"]
    assert current["remaining"] == 340
    data = {"revision": current["revision"], "request_key": str(uuid4())}
    for replay in (False, True):
        result = endpoint_result(client.post(url, data, **JSON))
        assert result["requestKey"] == data["request_key"]
        assert result["replay"] == replay
    saved = read_sheet(client, gang)
    assert saved["budget"] is None
    assert saved["credits"] == current["remaining"]
    gang.refresh_from_db()
    assert (gang.starting_credits, gang.credits) == (500, 340)
    assert_reconciled(gang)


def test_dismissal_applies_only_to_the_reviewed_session_and_budget(
    client, crew, endpoint_result
):
    owner, gang, _, _, campaign = crew
    client.force_login(owner)
    previous = read_sheet(client, gang)["budget"]
    url = previous["dismissHref"]
    data = {"notice_signature": previous["signature"]}
    assert endpoint_result(client.post(url, data, **JSON))["message"]
    assert read_sheet(client, gang)["budget"] is None
    with campaign_operation(campaign, actor=owner) as op:
        op.set_budget(500)
    assert client.post(url, data, **JSON).status_code == 409
    assert read_sheet(client, gang)["budget"]["amount"] == 500
    assert_reconciled(gang)


@pytest.mark.parametrize("signed_in", [False, True])
def test_public_reads_hide_management_and_reject_writes(client, crew, signed_in):
    owner, gang, one, *_ = crew
    client.force_login(owner)
    private = read_sheet(client, gang)
    client.logout()
    if signed_in:
        client.force_login(User.objects.create_user("reader"))
    public = read_sheet(client, gang)
    assert public["name"] == private["name"]
    assert public["activities"] is public["budget"] is public["commands"] is None
    assert not public["links"]["edit"] and not public["csrfToken"]
    assert all(
        not row["editHref"] and not row["card"]["stored"]["statusHref"]
        for row in public["members"]
    )
    assert client.get(private["href"], {"status": one.pk}, **JSON).status_code == 404
    for url in [
        *private["commands"].values(),
        private["budget"]["dismissHref"],
        reverse("n26-mark-fighter", args=[one.pk]),
        reverse("n26-pay-ransom", args=[one.pk]),
    ]:
        assert client.post(url, {}, **JSON).status_code == (404 if signed_in else 401)
    assert_reconciled(gang)


def test_status_moves_a_model_and_its_paid_kit_once(client, crew, endpoint_result):
    owner, gang, one, *_ = crew
    client.force_login(owner)
    url, data = open_status(client, gang, one)
    give_weapon(one, create_weapon("Lasgun", price=15), paid=15)
    stale = client.post(url, {**data, "status": "dead", "kit": "stash"}, **JSON)
    assert stale.status_code == 409 and stale.json()["code"] == "sheet_changed"
    url, data = open_status(client, gang, one)
    for field, invalid in [
        ("status", {"status": "unknown"}),
        ("kit", {"status": "dead"}),
        ("kit", {"status": "dead", "kit": "unknown"}),
    ]:
        refused = client.post(url, {**data, **invalid}, **JSON)
        assert refused.status_code == 422 and refused.json()["field"] == field
    data.update(status="dead", kit="stash")
    for replay in (False, True):
        result = endpoint_result(client.post(url, data, **JSON))
        assert result["requestKey"] == data["request_key"]
        assert result["replay"] == replay
    assert client.post(url, {**data, "kit": "lost"}, **JSON).status_code == 422
    one.refresh_from_db()
    gang.refresh_from_db()
    assert one.status == Status.DEAD
    assert (gang.rating, gang.stash_rating) == (80, 15)
    sheet = read_sheet(client, gang)
    assert sheet["members"][-1]["card"]["stored"]["status"] == "dead"
    assert sheet["activities"]["recovery"]["names"] == ["Sal"]
    assert sheet["stash"][0]["lines"][0]["rating"] == 15
    assert_reconciled(gang)


def test_keeping_paid_kit_is_an_explicit_choice(client, crew):
    owner, gang, one, *_ = crew
    give_weapon(one, create_weapon("Lasgun", price=15), paid=15)
    client.force_login(owner)
    url, data = open_status(client, gang, one)
    saved = client.post(url, {**data, "status": "dead", "kit": ""}, **JSON)
    assert saved.status_code == 200
    assert read_sheet(client, gang)["stash"] == []
    with operation(gang, actor=owner) as op:
        op.set_status(one, Status.ACTIVE)
    gang.refresh_from_db()
    assert gang.rating == 175
    assert_reconciled(gang)


@pytest.mark.django_db(transaction=True)
def test_concurrent_ransom_retry_transfers_once_and_does_not_touch_the_saved_gang(
    client, crew, gang_type
):
    from django.test import Client

    owner, gang, model, _, campaign = crew
    other = found_gang("Rivals", gang_type, owner=owner, budget=500)
    with campaign_operation(campaign, actor=owner) as op:
        op.add_gang(other)
    with operation(gang, actor=owner) as op:
        op.set_budget(400)
        op.set_status(model, Status.RANSOMED)
    client.force_login(owner)
    url, data = open_status(client, gang, model, "ransom")
    data.update(outcome="paid", credits="20", to=str(other.pk))
    ready = Barrier(2)

    def pay(_):
        close_old_connections()
        try:
            submission = Client()
            submission.force_login(User.objects.get(pk=owner.pk))
            ready.wait(timeout=10)
            response = submission.post(url, data, **JSON)
            assert response.status_code == 200
            return response.json()["replay"]
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(pay, range(2))) == [False, True]
    gang.refresh_from_db()
    other.refresh_from_db()
    model.refresh_from_db()
    assert (gang.credits, other.credits, model.status) == (220, 520, Status.RECOVERY)
    touched = gang.modified
    assert client.post(url, data, **JSON).json()["replay"] is True
    gang.refresh_from_db()
    assert gang.modified == touched
    assert_reconciled(gang)
    assert_reconciled(other)


def test_ransom_errors_and_the_saved_transfer(client, crew, gang_type, endpoint_result):
    owner, gang, one, _, campaign = crew
    other = found_gang("Rivals", gang_type, owner=owner, budget=500)
    with campaign_operation(campaign, actor=owner) as op:
        op.add_gang(other)
    with operation(gang, actor=owner) as op:
        op.set_budget(400)
        op.set_status(one, Status.RANSOMED)
    client.force_login(owner)
    url, data = open_status(client, gang, one, "ransom")
    data.update(outcome="paid", to=str(other.pk))
    for field, invalid in [
        ("credits", {"credits": "11"}),
        ("to", {"credits": "20", "to": str(gang.pk)}),
    ]:
        refused = client.post(url, {**data, **invalid}, **JSON)
        assert refused.status_code == 422 and refused.json()["field"] == field
    data["credits"] = "20"
    for replay in (False, True):
        result = endpoint_result(client.post(url, data, **JSON))
        assert result["requestKey"] == data["request_key"]
        assert result["replay"] == replay
    for item in [one, gang, other]:
        item.refresh_from_db()
    assert (one.status, gang.credits, other.credits) == (Status.RECOVERY, 220, 520)
    assert not any(
        step["verb"] == "Pay ransom"
        for step in read_sheet(client, gang)["activities"]["steps"]
    )
    assert_reconciled(gang)
    assert_reconciled(other)
