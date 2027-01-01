"""Gang sheet layout is shared, owner-edited and independent of game rules."""

import json
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.urls import reverse

from n26.core.card_layout import anchors
from n26.core.operations import operation
from n26.core.render import roster
from n26.core.status import Status
from n26.tests.sandbox.actions import create_weapon, found_gang, give_weapon, hire

pytestmark = pytest.mark.django_db


@pytest.fixture
def cards(client, gang_type, make_profile):
    owner = User.objects.create_user("manager")
    client.force_login(owner)
    gang = found_gang("Station", gang_type, owner=owner, budget=600)
    profile = make_profile("Driver", price=80)
    one, two = [hire(gang, profile, name, paid=80) for name in ("Ash", "Beck")]
    gang.refresh_from_db()
    return gang, one, two


def read(client, gang):
    return client.get(reverse("n26-gang-sheet-data", args=[gang.pk])).json()


def command(layout, **values):
    return dict(
        request_key=str(uuid4()), revision=layout["revision"], layout=json.dumps(values)
    )


def test_save_card_order(client, cards, endpoint_result):
    gang, one, two = cards
    before = read(client, gang)
    layout = before["layout"]
    order = [str(two.pk), str(one.pk)]
    data = command(layout, order=order)
    url = layout["href"]
    assert endpoint_result(client.post(url, data))["replay"] is False
    assert endpoint_result(client.post(url, data))["replay"] is True
    assert client.post(url, {**data, "layout": "{}"}).status_code == 422
    assert client.post(url, command(layout, order=[])).status_code == 409
    after = read(client, gang)
    assert after["figures"] == before["figures"]
    assert [member["card"]["stored"]["id"] for member in after["members"]] == order
    assert [m.pk for m in roster(gang)] == [one.pk, two.pk]
    assert (
        client.get(reverse("n26-gang", args=[gang.pk])).context["sheet"].models[0].id
        == order[0]
    )
    client.force_login(User.objects.create_user("reader"))
    shared = read(client, gang)["layout"]
    assert shared["order"] == order
    assert not shared["href"] and not shared["revision"]
    assert client.post(url, data).status_code == 404
    client.force_login(gang.owner)
    assert client.post(url, command(after["layout"], order=[])).status_code == 200
    assert read(client, gang)["layout"]["order"] == layout["default"]


def test_exact_membership_and_new_arrivals(client, cards, make_profile):
    gang, one, two = cards
    layout = read(client, gang)["layout"]
    url = layout["href"]
    a, b = layout["order"]
    for order in [[a], [a, a], [a, "foreign"], [a, {}], None, ""]:
        assert client.post(url, command(layout, order=order)).status_code == 422
    assert client.post(url, command(layout, order=[b, a])).status_code == 200
    saved = read(client, gang)["layout"]
    other = hire(gang, make_profile("Leader", price=60), "Ada", paid=60)
    assert client.post(url, command(saved, order=[])).status_code == 409
    assert read(client, gang)["layout"]["order"] == [b, a, str(other.pk)]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.DEAD)
    sheet = read(client, gang)
    assert sheet["layout"]["order"] == [b, a, str(other.pk)]
    assert sheet["members"][0]["card"]["stored"]["id"] == b
    page = client.get(reverse("n26-gang", args=[gang.pk]))
    assert [card.id for card in page.context["roster_cards"]] == [b, a, str(other.pk)]
    assert not sheet["layout"]["deadStart"]


def test_layout_reuses_rendered_cards(cards, make_profile, django_assert_num_queries):
    from n26.core.card_layout import arrange_sheet
    from n26.core.render import render_gang

    gang, _, _ = cards
    profile = make_profile("Crew", price=10)
    for count in (2, 12):
        sheet = render_gang(gang)
        with django_assert_num_queries(0):
            assert len(arrange_sheet(gang, sheet, True)["order"]) == count
        if count == 2:
            for n in range(10):
                hire(gang, profile, f"Crew {n}", paid=10)


def test_group_version_tracks_group_settings_only(client, cards):
    gang, _, _ = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    group = {
        "ids": [a, b],
        "name": "Scouts",
        "outline": True,
        "colour": "sky",
        "pin": "",
        "hidden": False,
    }

    def save(groups, **values):
        current = read(client, gang)["layout"]
        data = command(
            current, groups=groups, order=values.pop("order", [a, b]), **values
        )
        assert client.post(current["href"], data).status_code == 200
        return read(client, gang)["layout"]["groupVersion"]

    assert layout["groupVersion"] == 0
    assert save([group]) == 1
    assert (
        save(
            [{**group, "ids": [b, a]}],
            order=[b, a],
            panels=["actions", "stash", "campaign"],
        )
        == 1
    )
    group["hidden"] = True
    assert save([group]) == 1
    for version, (key, value) in enumerate(
        [("name", "Crew"), ("colour", "red"), ("outline", False), ("ids", [a])], start=2
    ):
        group[key] = value
        assert save([group]) == version
    assert save([]) == 6
    assert save([group]) == 7
    client.force_login(User.objects.create_user("reader"))
    assert read(client, gang)["layout"]["groupVersion"] == 7


def test_group_follows_visibility_and_pins(client, cards, make_profile):
    gang, one, two = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    group = {
        "ids": [a, b],
        "name": "Enforcers",
        "outline": True,
        "colour": "sky",
        "pin": "bottom",
        "hidden": True,
    }
    url = layout["href"]

    def save(**values):
        return client.post(url, command(layout, order=[a, b], **values))

    for invalid in (
        {"ids": [a, a]},
        {"ids": [b, a]},
        {"name": " "},
        {"colour": "url(bad)"},
        {"pin": []},
        {"hidden": "yes"},
    ):
        assert save(groups=[{**group, **invalid}]).status_code == 422
    assert save(groups=[group, group]).status_code == 422
    assert save(panels=["stash", "actions", "actions"]).status_code == 422
    assert save(hidden=["foreign"]).status_code == 422
    assert (
        save(
            groups=[group], hidden=[b], panels=["actions", "stash", "campaign"]
        ).status_code
        == 200
    )
    saved = read(client, gang)["layout"]
    assert set(saved["masked"]) == {a, b}
    assert saved["hidden"] == [b]
    reader = User.objects.create_user("reader")
    client.force_login(reader)
    assert read(client, gang)["layout"]["masked"] == saved["masked"]
    response = client.get(reverse("n26-gang", args=[gang.pk]))
    assert not response.context["sheet"].models
    other = hire(gang, make_profile("Rider", price=40), "Zed", paid=40)
    assert read(client, gang)["layout"]["order"] == [str(other.pk), a, b]


def test_living_pet_follows_reordered_owner(client, cards, make_profile):
    from n26.tests.sandbox.actions import (
        assign,
        create_wargear,
        modifier,
        op_adds_model,
        targets_model,
    )

    gang, owner, other = cards
    gear = create_wargear("Mastiff")
    modifier(
        "Grants a mastiff",
        targets_model(),
        op_adds_model(make_profile("Mastiff", price=50)),
        carried_by=gear,
    )
    assign(gear, miniature=owner, paid=50)
    pet = next(m for m in roster(gang) if m.owned_by == owner)
    a, b, c = str(owner.pk), str(other.pk), str(pet.pk)
    layout = read(client, gang)["layout"]
    assert layout["order"] == [a, b]
    assert layout["roots"][c] == a
    assert (
        client.post(layout["href"], command(layout, order=[b, a, c])).status_code == 422
    )
    assert client.post(layout["href"], command(layout, order=[b, a])).status_code == 200
    after = read(client, gang)
    assert [m["card"]["stored"]["id"] for m in after["members"]] == [b, a, c]
    layout = after["layout"]
    assert (
        client.post(
            layout["href"], command(layout, order=[b, a], hidden=[a])
        ).status_code
        == 200
    )
    assert set(read(client, gang)["layout"]["masked"]) == {a, c}
    with operation(gang, actor=gang.owner) as op:
        op.set_status(pet, Status.DEAD)
    detached = read(client, gang)["layout"]
    assert detached["roots"][c] == c
    assert detached["masked"] == [a]
    assert detached["order"] == [b, a, c]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(pet, Status.ACTIVE)
    with operation(gang, actor=gang.owner) as op:
        op.set_status(owner, Status.DEAD)
    layout = read(client, gang)["layout"]
    assert layout["order"] == [b, a]
    assert set(layout["masked"]) == {a, c}
    assert layout["roots"][c] == a
    assert "error" in client.get(layout["previewHref"], {"refund": c}).json()
    assert (
        client.post(
            layout["href"], {**command(layout, order=[b, a]), "delete": c}
        ).status_code
        == 422
    )
    assert client.post(layout["href"], command(layout, order=[b, a])).status_code == 200


def test_dependants_move_as_one():
    assert anchors({"a": "", "b": "a", "c": "b", "d": "missing"}) == {
        "a": "a",
        "b": "a",
        "c": "a",
        "d": "d",
    }


def reviewed(client, layout, **actions):
    preview = client.get(layout["previewHref"], actions).json()
    assert "error" not in preview, preview
    return {
        **command(layout, order=layout["order"]),
        **actions,
        "confirmation": preview["confirmation"],
    }


def test_combined_refund_and_delete_only_once(client, cards):
    from n26.core.reconcile import assert_reconciled

    gang, one, two = cards
    give_weapon(one, create_weapon("Carbine", price=20), paid=20)
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    data = reviewed(client, layout, refund=a, delete=b)
    data["stash"] = a
    url = layout["href"]
    assert client.post(url, data).status_code == 200
    result = read(client, gang)
    assert not result["members"]
    assert result["stashRating"] == 20
    assert result["credits"] == 500
    assert client.post(url, data).json()["replay"]
    assert client.post(url, {**data, "stash": b}).status_code == 422
    gang.refresh_from_db()
    assert_reconciled(gang)


def test_review_is_bound_to_the_gang_selection_and_equipment(client, cards):
    gang, one, two = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    url = layout["href"]
    data = reviewed(client, layout, refund=a, delete=b)
    assert client.post(url, {**data, "confirmation": ""}).status_code == 409
    assert client.post(url, {**data, "delete": a}).status_code == 422
    assert client.post(url, {**data, "refund": "other"}).status_code == 422
    assert client.post(url, {**data, "delete": a, "refund": b}).status_code == 409
    assert client.post(url, {**data, "stash": b}).status_code == 422
    give_weapon(two, create_weapon("Carbine", price=15), paid=15)
    assert client.post(url, data).status_code == 409
    assert len(roster(gang)) == 2
    client.force_login(User.objects.create_user("intruder"))
    assert client.get(layout["previewHref"], {"delete": b}).status_code == 404
    assert client.post(url, data).status_code == 404


def test_lost_stash_choice_requires_a_fresh_review(client, cards):
    gang, one, _ = cards
    weapon = give_weapon(one, create_weapon("Carbine", price=20), paid=20)
    layout = read(client, gang)["layout"]
    data = reviewed(client, layout, refund=str(one.pk))
    data["stash"] = str(one.pk)
    with operation(gang, actor=gang.owner) as op:
        op.move(weapon, gang.stash)
    for _ in range(2):
        response = client.post(layout["href"], data)
        assert response.status_code == 409
        assert response.json()["code"] == "sheet_changed"
    assert len(roster(gang)) == 2


def test_second_refusal_rolls_back_the_entire_batch(client, cards, monkeypatch):
    from n26.core import card_departures
    from n26.core.operations import Refusal

    gang, one, two = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    data = reviewed(client, layout, refund=a, delete=b)
    original = card_departures.apply_departure
    called = []

    def fail_second(op, model, *args):
        called.append(model.name)
        if len(called) > 1:
            raise Refusal("Cannot remove this model.")
        return original(op, model, *args)

    monkeypatch.setattr(card_departures, "apply_departure", fail_second)
    assert client.post(layout["href"], data).status_code == 422
    assert len(called) == 2
    gang.refresh_from_db()
    assert gang.credits == 440
    assert not gang.card_layout
    assert len(roster(gang)) == 2


def test_batch_review_reads_the_purchase_graph_once(
    client, cards, django_assert_num_queries
):
    from n26.core.card_departures import review_selection

    gang, one, two = cards
    gun = create_weapon("Carbine", price=20)
    for model in [one, two]:
        give_weapon(model, gun, paid=20)
    for batch in [[one], [one, two]]:
        choices = [(str(m.pk), "refund", "with") for m in batch]
        with django_assert_num_queries(4):
            preview, _ = review_selection(gang, roster(gang), choices)
        assert len(preview["rows"]) == len(batch)


def test_manage_dead_card_and_restore_status(client, cards):
    gang, one, two = cards
    a, b = str(one.pk), str(two.pk)
    before = read(client, gang)["layout"]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
    layout = read(client, gang)["layout"]
    assert layout["order"] == layout["default"] == [b, a]
    assert layout["deadStart"] == a
    assert a not in layout["refundable"]
    url = layout["href"]
    assert client.post(url, command(before, order=[a, b])).status_code == 409
    for action in ("delete", "refund"):
        assert "error" in client.get(layout["previewHref"], {action: a}).json()
    assert (
        client.post(url, command(layout, order=[a, b], hidden=[a])).status_code == 200
    )
    saved = read(client, gang)["layout"]
    assert saved["masked"] == [a]
    assert not client.get(reverse("n26-gang", args=[gang.pk])).context["sheet"].dead
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.ACTIVE)
    restored = read(client, gang)["layout"]
    assert restored["order"] == [a, b]
    assert restored["hidden"] == [a]
