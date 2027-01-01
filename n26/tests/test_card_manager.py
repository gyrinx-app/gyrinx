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
    assert sheet["layout"]["order"] == [a, str(other.pk), b]
    assert sheet["members"][-1]["card"]["stored"]["id"] == b
    page = client.get(reverse("n26-gang", args=[gang.pk]))
    assert [card.id for card in page.context["roster_cards"]] == [a, str(other.pk), b]
    assert sheet["layout"]["deadStart"] == b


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


def test_casualties_leave_their_group_and_return(client, cards, make_profile):
    gang, one, two = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    url = layout["href"]
    crew = dict(
        ids=[a, b],
        name="Dead/Destroyed",
        colour="sky",
        outline=True,
        hidden=False,
        pin="top",
    )
    assert (
        client.post(url, command(layout, order=[a, b], groups=[crew])).status_code
        == 200
    )
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
    layout = read(client, gang)["layout"]
    assert layout["order"] == [b, a]
    regular, dead = layout["groups"]
    assert regular == {**crew, "ids": [b]}
    assert dead["casualties"] and dead["pin"] == "bottom"
    dead.update(name="Memorial", hidden=True)
    assert (
        client.post(
            url, command(layout, order=[b, a], groups=[regular, dead])
        ).status_code
        == 200
    )
    other = hire(gang, make_profile("Scout", price=20), "Sal", paid=20)
    c = str(other.pk)
    assert read(client, gang)["layout"]["order"] == [b, c, a]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(other, Status.DEAD)
    layout = read(client, gang)["layout"]
    assert set(layout["masked"]) == {a, c}
    assert layout["groups"][-1] == {**dead, "ids": [a, c]}
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.RECOVERY)
        op.set_status(other, Status.ACTIVE)
    layout = read(client, gang)["layout"]
    assert layout["groups"] == [crew]
    assert layout["order"] == [a, b, c]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.DEAD)
    assert read(client, gang)["layout"]["masked"] == [b]


def test_casualty_override_reset_and_next_death(client, cards):
    gang, one, two = cards
    a, b = str(one.pk), str(two.pk)
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
    layout = read(client, gang)["layout"]
    url = layout["href"]
    (automatic,) = layout["groups"]
    assert automatic["casualties"] and automatic["ids"] == [a]
    assert (
        client.post(
            url, command(layout, order=[a, b], groups=[{**automatic, "ids": [b]}])
        ).status_code
        == 422
    )
    assert client.post(url, command(layout, order=[a, b])).status_code == 200
    moved = read(client, gang)["layout"]
    assert moved["order"] == [a, b] and not moved["groups"]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.ACTIVE)
        op.set_status(one, Status.DEAD)
    assert read(client, gang)["layout"]["groups"] == [automatic]
    latest = read(client, gang)["layout"]
    assert client.post(url, command(latest, order=[a, b])).status_code == 200
    assert (
        client.post(url, command(read(client, gang)["layout"], order=[])).status_code
        == 200
    )
    assert read(client, gang)["layout"]["groups"] == [automatic]


@pytest.mark.parametrize("reverse_order", [True, False])
def test_whole_group_can_return_in_either_order(client, cards, reverse_order):
    gang, one, two = cards
    layout = read(client, gang)["layout"]
    a, b = layout["order"]
    crew = dict(ids=[a, b], name="Crew", colour="", outline=True, hidden=False, pin="")
    data = command(layout, order=[a, b], groups=[crew], pins={a: "top"})
    assert client.post(layout["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
        op.set_status(two, Status.DEAD)
    fallen = read(client, gang)["layout"]
    assert len(fallen["groups"]) == 1
    assert fallen["groups"][0]["casualties"]
    assert not fallen["pins"]
    for fighter in (two, one) if reverse_order else (one, two):
        with operation(gang, actor=gang.owner) as op:
            op.set_status(fighter, Status.ACTIVE)
    restored = read(client, gang)["layout"]
    assert restored["groups"] == [crew]
    assert restored["order"] == [a, b]
    assert restored["pins"] == {a: "top"}


def test_saved_dead_cards_keep_their_position_until_reset():
    from n26.core.card_layout import current_layout

    saved = {"order": ["b", "a"], "hidden": ["b"], "pins": {"b": "top"}}
    layout = current_layout(saved, ["a", "b"], {"b"})
    assert layout["order"] == ["b", "a"]
    assert layout["hidden"] == ["b"]
    assert layout["pins"] == {"b": "top"}
    assert not layout["groups"]


def test_hiding_the_only_casualty_group_survives_a_revival(client, cards):
    gang, one, two = cards
    a, b = str(one.pk), str(two.pk)
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
    first = read(client, gang)["layout"]
    hidden = {**first["groups"][0], "hidden": True}
    data = command(first, order=[b, a], groups=[hidden], hidden=[a])
    assert client.post(first["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.ACTIVE)
    restored = read(client, gang)["layout"]
    assert not restored["groups"]
    assert restored["hidden"] == [a]
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.DEAD)
    assert set(read(client, gang)["layout"]["masked"]) == {a, b}


@pytest.mark.parametrize("reset", [False, True])
def test_visibility_save_retains_default_return_order(client, cards, reset):
    gang, one, two = cards
    initial = read(client, gang)["layout"]
    a, b = initial["order"]
    url = initial["href"]
    if reset:
        crew = dict(
            ids=[b, a], name="Crew", colour="", outline=True, hidden=False, pin="top"
        )
        assert (
            client.post(
                url, command(initial, order=[b, a], groups=[crew], pins={a: "bottom"})
            ).status_code
            == 200
        )
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
        if reset:
            op.set_status(two, Status.DEAD)
    layout = read(client, gang)["layout"]
    hidden = {**layout["defaultGroups"][0], "hidden": True}
    data = command(layout, order=layout["default"], groups=[hidden], reset=reset)
    assert client.post(url, data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.ACTIVE)
        if reset:
            op.set_status(two, Status.ACTIVE)
    restored = read(client, gang)["layout"]
    assert not restored["groups"]
    assert not restored["pins"]
    assert restored["order"] == [a, b]


@pytest.mark.parametrize("revivals", ["ab", "ba"])
def test_moved_casualties_do_not_count_twice(revivals):
    from n26.core.casualties import change_status

    layout: dict = {"order": list("abc")}
    change_status(layout, "a", True)
    layout["groups"][0]["pin"] = "top"
    layout["order"] = list("abc")
    change_status(layout, "b", True)
    for key in revivals:
        change_status(layout, key, False)
    assert layout["order"] == list("abc")


@pytest.mark.parametrize("grouped", [True, False])
def test_return_skips_departed_cards(client, cards, make_profile, grouped):
    gang, one, two = cards
    other = hire(gang, make_profile("Scout", price=20), "Sal", paid=20)
    a, b, c = [str(m.pk) for m in (one, two, other)]
    layout = read(client, gang)["layout"]
    crew = dict(
        ids=[a, b, c], name="Crew", colour="", outline=True, hidden=False, pin=""
    )
    data = command(layout, order=[a, b, c], groups=[crew] if grouped else [])
    assert client.post(layout["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.DEAD)
        op.remove(one.membership)
    layout = read(client, gang)["layout"]
    data = command(layout, order=layout["order"], groups=layout["groups"])
    assert client.post(layout["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.ACTIVE)
    restored = read(client, gang)["layout"]
    assert restored["order"] == [b, c]
    if grouped:
        assert restored["groups"] == [{**crew, "ids": [b, c]}]


def test_return_follows_original_group_when_a_peer_moves():
    from n26.core.casualties import change_status

    crew = dict(
        ids=list("abc"), name="Crew", colour="", outline=True, hidden=False, pin=""
    )
    layout = {"order": list("dabc"), "groups": [crew]}
    change_status(layout, "b", True)
    crew["ids"] = ["c"]
    layout["groups"].insert(0, {**crew, "name": "Scouts", "ids": ["d", "a"]})
    change_status(layout, "b", False)
    assert crew["ids"] == ["b", "c"]
    assert layout["order"] == list("dabc")


def test_deleted_casualty_keeps_group_preferences(client, cards):
    gang, one, two = cards
    with operation(gang, actor=gang.owner) as op:
        op.set_status(one, Status.DEAD)
    layout = read(client, gang)["layout"]
    memorial = {**layout["groups"][0], "name": "Memorial", "hidden": True, "pin": "top"}
    data = command(layout, order=[str(one.pk), str(two.pk)], groups=[memorial])
    assert client.post(layout["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.remove(one.membership)
    layout = read(client, gang)["layout"]
    assert not layout["groups"]
    data = command(layout, order=layout["order"])
    assert client.post(layout["href"], data).status_code == 200
    with operation(gang, actor=gang.owner) as op:
        op.set_status(two, Status.DEAD)
    assert read(client, gang)["layout"]["groups"] == [
        {**memorial, "ids": [str(two.pk)]}
    ]


def test_recreated_unpinned_casualties_respect_bottom_pins():
    from n26.core.casualties import change_status

    layout: dict = {"order": ["a", "b"], "pins": {"b": "bottom"}}
    change_status(layout, "a", True)
    layout["groups"][0]["pin"] = ""
    layout["order"] = ["a", "b"]
    change_status(layout, "a", False)
    change_status(layout, "a", True)
    assert layout["order"] == ["a", "b"]
    assert layout["groups"][0]["pin"] == ""


@pytest.mark.parametrize("revivals", ["ab", "ba"])
def test_return_uses_latest_group_preferences(revivals):
    from n26.core.casualties import change_status, save_returns

    crew = dict(
        ids=list("ab"), name="Crew", colour="", outline=True, hidden=False, pin=""
    )
    layout = {"order": list("ab"), "groups": [crew]}
    change_status(layout, "a", True)
    crew.update(name="Veterans", hidden=True)
    save_returns(layout, layout, list("ab"), {"a"})
    change_status(layout, "b", True)
    for key in revivals:
        change_status(layout, key, False)
    assert layout["groups"] == [{**crew, "ids": list("ab")}]


def test_return_keeps_bottom_group_after_new_hires():
    from n26.core.card_layout import current_layout
    from n26.core.casualties import change_status, save_returns

    crew = dict(
        ids=["b"], name="Crew", colour="", outline=True, hidden=False, pin="bottom"
    )
    saved = {"order": list("ab"), "groups": [crew]}
    change_status(saved, "b", True)
    layout = current_layout(saved, list("abc"), {"b"})
    save_returns(layout, saved, list("abc"), {"b"})
    change_status(layout, "b", False)
    assert layout["order"] == list("acb")
