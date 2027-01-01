"""Go from the gang sheet to a paid alliance and back through the HTTP adapters."""

import json
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group, User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from gyrinx.site.models import Availability, FeatureFlag
from n26 import flags
from n26.core import alliances
from n26.core.choice_workflow import find_slot
from n26.core.models import AllianceCommand, Assignment, LedgerEvent, Miniature
from n26.core.operations import Refusal, operation
from n26.core.reconcile import assert_reconciled
from n26.core.render import build_choice_offers, render_gang
from n26.core.status import Status
from n26.library import authoring as a
from n26.tests.fixtures import island_props
from n26.tests.sandbox.test_alliance_agreement import build_alliance

pytestmark = pytest.mark.django_db


@pytest.fixture
def watch(owner, client, gang_type, person_type, campaign_type):
    client.force_login(owner)
    return build_alliance(owner, gang_type, person_type, campaign_type)


def _page(client, watch):
    response = client.get(reverse("n26-alliances", args=[watch.gang.pk]))
    assert response.status_code == 200
    return island_props(response.content, "alliances")


def _sheet(client, watch):
    response = client.get(reverse("n26-gang", args=[watch.gang.pk]))
    assert response.status_code == 200
    return island_props(response.content, "gang-sheet")


def _choices(page, choices, members):
    return {
        "ally": page["allies"][0]["key"],
        "choices": json.dumps(choices),
        "members": json.dumps(members),
    }


def _preview(client, page, inputs):
    response = client.get(page["href"], {"review": "1", **inputs})
    assert response.status_code == 200, response.content
    return response.json()


@pytest.mark.parametrize("now", [False, True])
def test_forming_and_adding_a_delegation(client, watch, endpoint_result, now):
    sheet = _sheet(client, watch)
    entry = sheet["alliance"]
    assert str(watch.slot.pk) not in json.dumps(sheet["campaign"])
    page = _page(client, watch)
    roster = reverse("n26-gang", args=[watch.gang.pk])
    assert page["gangHref"] == roster + "#alliance"
    assert entry["title"] == "Alliance"
    assert entry["href"] == page["href"]
    assert page["mode"] == "offer"
    assert "figures" not in page
    assert page["credits"] == 500
    (ally,) = page["allies"]
    assert ally["strong"]
    assert not ally["benefits"][0]["timing"]
    assert ally["drawbacks"][0]["timing"]
    defaults = [
        {
            "line": fighter["line"],
            "ordinal": fighter["ordinal"],
            "options": [
                option["key"]
                for group in fighter["groups"]
                for option in group["options"]
                if option["default"] and option["key"]
            ],
        }
        for fighter in ally["fighters"]
    ]
    initial = _preview(client, page, _choices(page, {}, defaults))
    assert not initial["complete"]
    assert initial["questions"][0]["key"] == str(watch.question.pk)
    assert len(initial["profiles"]) == 2
    review = _preview(client, page, _choices(page, watch.choices, watch.members))
    assert review["complete"]
    first, second = review["profiles"]
    assert first["rating"] == second["rating"] == 0
    assert first["statGroups"]
    assert "Harbour rifle" in json.dumps(first)
    assert "Harbour pistol" in json.dumps(second)
    assert not AllianceCommand.objects.filter(gang=watch.gang).exists()
    data = {
        **_choices(page, watch.choices, watch.members if now else []),
        "intent": "form_and_hire" if now else "form",
        "request_key": page["requestKey"],
        "revision": review["revision" if now else "formationRevision"],
    }
    saved = endpoint_result(client.post(page["commandHref"], data))
    assert saved == {
        "outcome": "saved",
        "requestKey": data["request_key"],
        "destination": roster if now else page["href"],
    }
    events = LedgerEvent.objects.filter(gang=watch.gang)
    count = events.count()
    assert endpoint_result(client.post(page["commandHref"], data)) == saved
    if now:
        changed = [watch.members[0] | {"ordinal": True}, watch.members[1]]
        retry = client.post(
            page["commandHref"] + "?recover=1", data | {"members": json.dumps(changed)}
        )
        assert retry.status_code == 422 and "terminal" not in retry.json()
    assert events.count() == count
    page = _page(client, watch)
    assert page["mode"] == "active"
    assert page["active"]["id"] == str(
        AllianceCommand.objects.get(gang=watch.gang).agreement_id
    )
    assert page["active"]["canRecruit"] is not now
    assert page["active"]["choices"] == [watch.relic.name]
    assert page["active"]["consequences"] == [f"Your gang loses {watch.relic.name}."]
    if not now:
        inputs = _choices(page, {}, watch.members)
        review = _preview(client, page, inputs)
        assert review["complete"] and not review["questions"]
        result = endpoint_result(
            client.post(
                page["commandHref"],
                {
                    **inputs,
                    "intent": "hire",
                    "request_key": page["requestKey"],
                    "revision": review["revision"],
                },
            )
        )
        assert result["destination"] == roster
        page = _page(client, watch)
    assert page["credits"] == page["rating"] == 250
    assert len(page["active"]["members"]) == 2
    assert not page["active"]["canRecruit"]
    sheet = _sheet(client, watch)
    assert sheet["alliance"]["title"] == watch.pick.name
    assert sheet["alliance"]["benefits"] == ally["benefits"]
    assert len(sheet["members"]) == 2
    choices = json.dumps([sheet["campaign"], sheet["details"]])
    assert (
        str(watch.slot.pk) not in choices and str(watch.question.slot_id) not in choices
    )
    assert set(link["href"] for link in page["active"]["injuries"]) == {
        row["card"]["stored"]["injuryHref"] for row in sheet["members"]
    }
    assert len(set(page["active"]["members"])) == 2
    delegate = sheet["members"][0]
    edited = island_props(client.get(delegate["editHref"]).content, "fighter-edit")
    assert (
        edited["card"]["stored"]["injuryHref"]
        == delegate["card"]["stored"]["injuryHref"]
    )
    assert "Delegation Lasting Injury" not in json.dumps(edited["card"]["details"])
    result = endpoint_result(
        client.post(
            page["commandHref"],
            {
                **_choices(page, {}, []),
                "intent": "break",
                "request_key": page["requestKey"],
                "revision": page["active"]["revision"],
            },
        )
    )
    assert result["destination"] == page["gangHref"]
    sheet = _sheet(client, watch)
    assert not sheet["members"] and not sheet["stash"]
    assert sheet["figures"]["roster"]["count"] == 0
    page = _page(client, watch)
    assert page["mode"] == "closed"
    assert page["credits"] == page["rating"] == 0
    watch.gang.refresh_from_db()
    assert_reconciled(watch.gang)


def test_replaying_a_payment_keeps_an_open_delegation_review_valid(client, watch):
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, [])
    payment = {
        **inputs,
        "intent": "form",
        "request_key": page["requestKey"],
        "revision": _preview(client, page, inputs)["formationRevision"],
    }
    href = page["commandHref"]
    saved = client.post(href, payment)
    assert saved.status_code == 200
    page = _page(client, watch)
    inputs = _choices(page, {}, watch.members)
    review = _preview(client, page, inputs)
    gang = watch.gang
    gang.refresh_from_db()
    before = gang.modified, gang.stash.modified
    assert client.post(href + "?recover=1", payment).json() == saved.json()
    gang.refresh_from_db()
    assert (gang.modified, gang.stash.modified) == before
    assert _preview(client, page, inputs)["revision"] == review["revision"]
    assert_reconciled(gang)


def test_a_key_used_for_another_gang_command_cannot_pay_for_an_alliance(client, watch):
    gang = watch.gang
    key = uuid4()
    with operation(gang, actor=gang.owner) as op:
        op.record_model_choice_receipt(key, {"action": "options"}, {"outcome": "saved"})
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, [])
    payment = {
        **inputs,
        "intent": "form",
        "request_key": str(key),
        "revision": _preview(client, page, inputs)["formationRevision"],
    }
    response = client.post(page["commandHref"] + "?recover=1", payment)
    assert response.status_code == 422 and "terminal" not in response.json()
    gang.refresh_from_db()
    assert gang.credits == page["credits"]
    assert not AllianceCommand.objects.filter(gang=gang).exists()
    assert_reconciled(gang)


def test_recovered_refusal_stops_a_late_payment_even_if_the_balance_returns(
    client, watch
):
    gang = watch.gang
    page = _page(client, watch)
    href = page["commandHref"]
    inputs = _choices(page, watch.choices, [])
    payment = {
        **inputs,
        "intent": "form",
        "request_key": page["requestKey"],
        "revision": _preview(client, page, inputs)["formationRevision"],
    }
    with operation(gang, actor=gang.owner) as op:
        op.receive_credits(100, "Income in another tab")
    stale = client.post(href, payment)
    assert stale.status_code == 409
    gang.refresh_from_db()
    before = gang.modified, gang.stash.modified
    retry = client.post(href + "?recover=1", payment)
    assert retry.status_code == 409
    assert retry.json() == {
        "errors": stale.json()["errors"],
        "terminal": True,
        "requestKey": payment["request_key"],
    }
    gang.refresh_from_db()
    assert (gang.modified, gang.stash.modified) == before
    with operation(gang, actor=gang.owner) as op:
        op.receive_credits(-100, "Correction")
    assert _preview(client, page, inputs)["formationRevision"] == payment["revision"]
    late = client.post(href, payment)
    assert late.status_code == 409 and late.json() == retry.json()
    reused = client.post(href + "?recover=1", payment | {"revision": "different"})
    assert reused.status_code == 422 and "terminal" not in reused.json()
    gang.refresh_from_db()
    assert gang.credits == page["credits"]
    assert not AllianceCommand.objects.filter(gang=gang).exists()
    assert_reconciled(gang)


def test_legacy_picks_without_an_agreement_remain_on_the_gang_sheet(watch):
    gang = watch.gang
    a.stage(watch.offer)
    a.stage(watch.terms)
    rendered = render_gang(gang, for_owner=True)
    assert any(str(watch.slot.pk) in line.key for line in rendered.campaign.choices)
    with operation(gang, actor=gang.owner) as op:
        op.choose(watch.anchor, watch.pick, slot=watch.slot)
    a.put_live(watch.terms)
    a.put_live(watch.offer)
    rendered = render_gang(gang, for_owner=True)
    assert any(line.chosen == watch.pick.name for line in rendered.campaign.choices)
    assert any(str(watch.question.slot_id) in line.key for line in rendered.questions)
    assert not alliances.sheet(gang, gang.owner, offer_slots=rendered.alliance_slots)


@pytest.fixture
def staged_ally(watch):
    # Foundations adds staged members to the existing live Territory list.
    # The old free pick must stay available until the paid offer goes live.
    a.stage(watch.offer)
    a.stage(watch.terms)
    ally = a.create_pickable("Draft ally", watch.slot.slot_type)
    a.add_picklist_member(watch.slot.picklist, ally, staged=True)
    a.create_alliance_terms(ally, 200)
    ordinary = a.create_pickable("Ordinary preview", watch.slot.slot_type)
    a.add_picklist_member(watch.slot.picklist, ordinary, staged=True)
    FeatureFlag.objects.filter(slug=flags.ALLIANCES).update(
        availability=Availability.OFF
    )
    return ally


@pytest.mark.parametrize("staff", [False, True])
def test_the_legacy_picker_does_not_offer_a_staged_ally_for_free(
    client, owner, watch, staged_ally, staff
):
    if staff:
        owner.is_staff = True
        owner.save(update_fields=["is_staff"])
    else:
        FeatureFlag.objects.update_or_create(
            slug=flags.STAGED_CONTENT, defaults={"availability": Availability.EVERYONE}
        )
    rendered = render_gang(watch.gang, for_owner=True)
    key = next(
        line.key for line in rendered.campaign.choices if str(watch.slot.pk) in line.key
    )
    picker = reverse("n26-choose", args=[watch.gang.pk, key])
    page = island_props(client.get(picker).content, "choice-workflow")
    choices = {
        option["name"]
        for group in page["offer"]["groups"]
        for option in group["options"]
    }
    found = find_slot(watch.gang, key)
    (batched,) = build_choice_offers([found.slot], found.computed, include_staged=True)
    assert choices == {
        option.name for group in batched.groups for option in group.options
    }
    assert watch.pick.name in choices
    assert "Ordinary preview" in choices
    assert staged_ally.name not in choices
    response = client.post(
        page["commandHref"],
        {**page["values"], "thing": f"library.pickable:{staged_ally.pk}"},
    )
    assert response.status_code == 422
    assert not Assignment.objects.filter(gang=watch.gang, pickable=staged_ally).exists()
    assert_reconciled(watch.gang)


def test_a_staged_alliance_member_needs_the_paid_route(watch, staged_ally, owner):
    with (
        pytest.raises(Refusal, match="alliance"),
        operation(watch.gang, actor=owner) as op,
    ):
        op.choose(watch.anchor, staged_ally, slot=watch.slot)
    assert not Assignment.objects.filter(gang=watch.gang, pickable=staged_ally).exists()
    assert_reconciled(watch.gang)


def test_the_sheet_reuses_campaign_slots_without_rebuilding_a_roster(watch):
    gang = watch.gang
    rendered = render_gang(gang, for_owner=True)
    assert watch.slot.pk in rendered.alliance_slots
    with CaptureQueriesContext(connection) as full:
        expected = alliances.sheet(gang, gang.owner)
    with CaptureQueriesContext(connection) as link:
        visible = alliances.sheet(gang, gang.owner, offer_slots=rendered.alliance_slots)
    assert visible == expected and visible["action"] == "Form an alliance"
    assert len(link) < len(full)
    with CaptureQueriesContext(connection) as empty:
        assert not alliances.sheet(gang, gang.owner, offer_slots=())
    assert len(empty) < len(link)


@pytest.mark.parametrize("active", [False, True])
def test_the_alliances_flag_closes_links_and_open_forms(client, watch, active):
    gang = watch.gang
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, watch.members)
    command = {
        **inputs,
        "request_key": page["requestKey"],
        "intent": "form_and_hire",
        "revision": _preview(client, page, inputs)["revision"],
    }
    if active:
        assert client.post(page["commandHref"], command).status_code == 200
        page = _page(client, watch)
        command = {
            **_choices(page, {}, []),
            "request_key": page["requestKey"],
            "intent": "break",
            "revision": page["active"]["revision"],
        }
    assert _sheet(client, watch)["alliance"]["href"] == page["href"]
    flag = FeatureFlag.objects.get(slug=flags.ALLIANCES)
    flag.availability = Availability.OFF
    flag.save()
    assert _sheet(client, watch)["alliance"] is None
    assert client.get(page["href"]).status_code == 404
    assert client.get(page["href"], {"review": "1", **inputs}).status_code == 404
    assert client.post(page["commandHref"], command).status_code == 404
    if active:
        injury = page["active"]["injuries"][0]["href"]
        assert client.get(injury).status_code == 404
        assert client.post(injury, {"intent": "roll"}).status_code == 404
        assert injury not in json.dumps(_sheet(client, watch))
    assert not AllianceCommand.objects.filter(
        request_key=command["request_key"]
    ).exists()
    gang.refresh_from_db()
    assert gang.credits == page["credits"]
    assert_reconciled(gang)

    group = Group.objects.create(name="Alliance testers")
    flag.availability = Availability.ALLOWLIST
    flag.group = group
    flag.save()
    assert _sheet(client, watch)["alliance"] is None
    assert client.get(page["href"]).status_code == 404
    group.user_set.add(gang.owner)
    assert _sheet(client, watch)["alliance"]["href"] == page["href"]
    assert _page(client, watch)["mode"] == page["mode"]
    if active:
        client.force_login(User.objects.create_user("outside"))
        assert _sheet(client, watch)["alliance"] is None


def test_only_the_owner_can_see_choices_and_write(client, watch):
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, [])
    quote = _preview(client, page, inputs)
    data = {
        **inputs,
        "request_key": page["requestKey"],
        "intent": "form",
        "revision": quote["formationRevision"],
    }
    client.logout()
    assert client.get(page["href"]).status_code == 302
    assert client.get(page["href"], {"review": "1", **inputs}).status_code == 401
    assert client.post(page["commandHref"], data).status_code == 401
    visitor = User.objects.create_user("reader")
    client.force_login(visitor)
    assert client.get(page["href"]).status_code == 404
    assert client.post(page["commandHref"], data).status_code == 404
    assert not AllianceCommand.objects.filter(gang=watch.gang).exists()
    client.force_login(watch.gang.owner)
    assert client.post(page["commandHref"], data).status_code == 200
    client.force_login(visitor)
    assert client.post(page["commandHref"], data).status_code == 404
    public = _sheet(client, watch)["alliance"]
    assert public["title"] == watch.pick.name
    assert public["benefits"] and public["drawbacks"]
    assert not public["href"] and not public["action"]


@pytest.mark.parametrize("intent", ["form", "form_and_hire", "break"])
def test_payment_needs_the_balance_the_owner_reviewed(client, watch, intent):
    gang = watch.gang
    page = _page(client, watch)
    inputs = _choices(
        page, watch.choices, watch.members if intent == "form_and_hire" else []
    )
    data = {
        **inputs,
        "request_key": page["requestKey"],
        "intent": "form" if intent == "break" else intent,
        "revision": _preview(client, page, inputs)["revision"],
    }
    if intent == "break":
        assert client.post(page["commandHref"], data).status_code == 200
        page = _page(client, watch)
        data = {
            **_choices(page, {}, []),
            "request_key": page["requestKey"],
            "intent": intent,
            "revision": page["active"]["revision"],
        }
    with operation(gang, actor=gang.owner) as op:
        op.receive_credits(100, "Income in another tab")
    assert client.post(page["commandHref"], data).status_code == 409
    gang.refresh_from_db()
    assert gang.credits == page["credits"] + 100
    assert not AllianceCommand.objects.filter(request_key=data["request_key"]).exists()
    assert_reconciled(gang)


def test_changing_the_tithe_invalidates_the_offer_when_a_relic_is_selected(
    client, watch
):
    page = _page(client, watch)
    original = _preview(client, page, _choices(page, {}, []))
    a.replace_alliance_terms(
        watch.terms,
        tithe=300,
        group=watch.group,
        strong_with=[watch.gang.gang_type],
        strong_markers=[],
    )
    selected = _preview(client, page, _choices(page, watch.choices, []))
    assert original["displayRevision"] == page["allies"][0]["displayRevision"]
    assert selected["displayRevision"] != original["displayRevision"]
    updated = _page(client, watch)["allies"][0]
    assert updated["tithe"] == 300
    assert selected["displayRevision"] == updated["displayRevision"]


def test_invalid_and_stale_reviews_do_not_charge_the_gang(client, watch):
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, watch.members)
    quote = _preview(client, page, inputs)
    data = {
        **inputs,
        "request_key": page["requestKey"],
        "intent": "form_and_hire",
        "revision": quote["revision"],
    }
    for change in [
        {"choices": "[]"},
        {"choices": "{}"},
        {"members": "{"},
        {"request_key": "invalid"},
        {"request_key": [page["requestKey"]] * 2},
        {
            "members": json.dumps(
                [watch.members[0] | {"ordinal": True}, watch.members[1]]
            )
        },
        {"members": json.dumps(watch.members[:1])},
    ]:
        response = client.post(page["commandHref"], data | change)
        assert response.status_code == 422 and response.json()["errors"]
    response = client.post(page["commandHref"], data | {"revision": "stale"})
    assert response.status_code == 409 and response.json()["errors"]
    assert not AllianceCommand.objects.filter(gang=watch.gang).exists()
    watch.gang.refresh_from_db()
    assert watch.gang.credits == 500
    assert_reconciled(watch.gang)


def test_recording_and_correcting_an_injury(client, watch, endpoint_result):
    page = _page(client, watch)
    inputs = _choices(page, watch.choices, watch.members)
    review = _preview(client, page, inputs)
    formed = client.post(
        page["commandHref"],
        {
            **inputs,
            "request_key": page["requestKey"],
            "intent": "form_and_hire",
            "revision": review["revision"],
        },
    )
    assert formed.status_code == 200
    fighters = Miniature.objects.filter(
        membership__gang=watch.gang, membership__archived=False
    )
    link = _page(client, watch)["active"]["injuries"][0]
    href = link["href"]
    member = fighters.get(pk=href.split("/")[-3])
    injury = island_props(client.get(href).content, "alliance-injury")
    assert injury["gangHref"] == page["gangHref"]
    assert injury["name"] == link["name"]
    assert "Harbour guard 1" in injury["name"] and "rifle" in injury["name"]
    assert injury["available"] and not injury["last"]
    assert injury["canRecord"] and not injury["receipt"]
    roll = {"intent": "roll", "revision": injury["revision"], "correction": ""}
    client.force_login(User.objects.create_user("visitor"))
    assert client.get(href).status_code == 404
    assert client.post(href, roll).status_code == 404
    client.force_login(watch.gang.owner)
    rolled = endpoint_result(client.post(href, roll))
    assert rolled["outcome"] == "rolled" and rolled["face"] in range(1, 7)
    assert not island_props(client.get(href).content, "alliance-injury")["receipt"]
    data = {
        **roll,
        "intent": "save",
        "request_key": injury["requestKey"],
        "face": 6,
        "decision": "",
    }
    assert client.post(href, data).status_code == 422
    incomplete = data | {"request_key": str(uuid4())}
    confirmed = client.post(href + "?recover=1", incomplete)
    assert confirmed.status_code == 409 and confirmed.json()["terminal"]
    assert confirmed.json()["requestKey"] == incomplete["request_key"]
    data["decision"] = "accept"
    saved = endpoint_result(client.post(href, data))
    assert saved["requestKey"] == data["request_key"]
    assert endpoint_result(client.post(href, data)) == saved
    mismatched = client.post(href + "?recover=1", data | {"decision": "decline"})
    assert mismatched.status_code == 422 and "terminal" not in mismatched.json()
    member.refresh_from_db()
    assert member.status == Status.LEFT
    assert fighters.count() == 3
    replacement = next(
        item
        for item in _page(client, watch)["active"]["injuries"]
        if "Replacement" in item["name"]
    )
    receipt_page = island_props(
        client.get(replacement["href"]).content, "alliance-injury"
    )
    assert receipt_page["name"] == replacement["name"]
    updated = island_props(client.get(saved["destination"]).content, "alliance-injury")
    receipt = updated["receipt"]
    assert receipt["decision"] == "accept" and receipt["face"] == 6
    correction = island_props(
        client.get(href, {"correct": receipt["key"]}).content, "alliance-injury"
    )
    assert correction["face"] == 6 and correction["canRecord"]
    corrected = {
        "intent": "save",
        "request_key": correction["requestKey"],
        "revision": correction["revision"],
        "correction": receipt["key"],
        "face": 4,
        "decision": "",
    }
    result = endpoint_result(client.post(href, corrected))
    assert endpoint_result(client.post(href, corrected)) == result
    member.refresh_from_db()
    assert member.status == Status.RECOVERY
    assert fighters.count() == 2
    assert (
        island_props(client.get(href).content, "alliance-injury")["receipt"]["face"]
        == 4
    )
    watch.gang.refresh_from_db()
    assert (watch.gang.credits, watch.gang.rating) == (250, 250)
    assert_reconciled(watch.gang)
