"""Named model cards are owner-only display preferences, not equipment trades."""

from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core.assignment_sets import equipment_for, save_model_card
from n26.core.models import Assignment, AssignmentSet, LedgerEvent
from n26.core.operations import operation
from n26.core.reconcile import assert_reconciled
from n26.library.authoring import (
    add_rank_threshold,
    add_weapon_profile,
    create_counter,
    create_rank_table,
    create_skill,
    create_subtype,
    create_wargear,
    create_weapon,
    create_weapon_accessory,
    ef_adds,
    modifier,
    targets_model,
)
from n26.tests.sandbox.actions import (
    assign,
    attach,
    buy_weapon_profile,
    found_gang,
    give_weapon,
    hire,
    sell,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def model(client, owner, gang_type, make_profile, default_pack):
    client.force_login(owner)
    gang = found_gang("The Bad Girls", gang_type, owner=owner, budget=1000)
    miniature = hire(gang, make_profile("Escher Ganger"), "Yolanda", paid=55)
    give_weapon(
        miniature,
        create_weapon("Combat shotgun", profiles=[("Salvo", 0)]),
        paid=35,
    )
    give_weapon(
        miniature,
        create_weapon("Stiletto knife", profiles=[("Blade", 0)]),
        paid=20,
    )
    cutter = create_wargear("Cutter")
    modifier(
        "Cutter grants Mounted",
        targets_model(),
        ef_adds(create_subtype("Mounted")),
        attach_to=cutter,
    )
    assign(cutter, miniature=miniature, paid=75)
    assign(create_skill("Nerves of Steel"), miniature=miniature)
    assert_reconciled(gang)
    return miniature


@pytest.fixture
def kit(model):
    return {str(row.weapon or row.wargear): row for row in equipment_for(model)}


@pytest.fixture
def named(model, kit):
    return save_model_card(
        model, name="Long range", assignments=[kit["Combat shotgun"]]
    )


def address(model, suffix=""):
    return f"/n26/gangs/{model.gang.pk}/models/{model.pk}/cards/{suffix}"


def fields(name="Long range", assignments=(), revision=None):
    data = {"name": name, "assignments": [str(row.pk) for row in assignments]}
    if revision is not None:
        data["revision"] = revision
    return data


class TestManagingModelCards:
    """Named selections change display preferences without changing equipment or ledger
    history.
    """

    def test_the_all_equipment_card_shows_all_equipment(self, client, model):
        response = client.get(address(model))
        assert response.status_code == 200
        cards = response.context["cards"]
        assert len(cards) == 1
        assert cards[0].name == "All equipment"
        assert not cards[0].id
        assert not cards[0].note
        assert [weapon.name for weapon in cards[0].card.weapons] == [
            "Combat shotgun",
            "Stiletto knife",
        ]
        assert cards[0].card.type_line == "Fighter (Mounted)"
        props = island_props(response, "model-cards")
        assert props["createHref"] == address(model, "new/")
        assert props["cards"][0]["card"]["typeLine"] == "Fighter (Mounted)"

    def test_new_cards_start_with_all_equipment_selected(self, client, model, kit):
        response = client.get(address(model, "new/"))
        form = response.context["form"]
        assert set(form.initial["assignments"]) == {row.pk for row in kit.values()}
        assert set(form.fields["assignments"].queryset) == set(kit.values())
        props = island_props(response, "model-cards")
        assert props["action"] == "create"
        assert set(props["cards"][0]["selected"]) == {
            str(row.pk) for row in kit.values()
        }

    def test_saving_a_named_card_changes_no_equipment_or_history(
        self, client, model, kit
    ):
        events = LedgerEvent.objects.count()
        equipment = list(Assignment.objects.values_list("pk", flat=True))
        response = client.post(
            address(model, "new/"),
            fields("  Long range  ", [kit["Combat shotgun"]]),
        )
        assert response.status_code == 302
        assert response.url == address(model)
        named = AssignmentSet.objects.get(miniature=model)
        assert named.name == "Long range"
        assert set(named.assignments.all()) == {kit["Combat shotgun"]}
        assert LedgerEvent.objects.count() == events
        assert list(Assignment.objects.values_list("pk", flat=True)) == equipment
        assert_reconciled(model.gang)

    def test_all_equipment_comes_first_and_each_card_rates_its_equipment(
        self, client, model, kit, named
    ):
        save_model_card(
            model,
            name="Riding kit",
            assignments=[kit["Cutter"], kit["Stiletto knife"]],
        )
        response = client.get(address(model))
        cards = response.context["cards"]
        assert [row.name for row in cards] == [
            "All equipment",
            "Long range",
            "Riding kit",
        ]
        assert [row.id for row in cards][0] == ""
        everything, shooting, riding = [row.card for row in cards]
        assert [weapon.name for weapon in everything.weapons] == [
            "Combat shotgun",
            "Stiletto knife",
        ]
        assert shooting.rating == 55 + 35
        assert riding.rating == 55 + 75 + 20
        assert shooting.type_line == "Fighter"
        assert riding.type_line == "Fighter (Mounted)"
        assert [weapon.name for weapon in shooting.weapons] == ["Combat shotgun"]
        assert [weapon.name for weapon in riding.weapons] == ["Stiletto knife"]
        assert [skill.name for skill in shooting.skills] == ["Nerves of Steel"]
        assert [skill.name for skill in riding.skills] == ["Nerves of Steel"]
        assert shooting.id == riding.id == ""
        assert shooting.model_cards_href == riding.model_cards_href == ""

    def test_an_empty_equipment_selection_is_valid(self, client, model):
        response = client.post(address(model, "new/"), fields("No weapons"))
        assert response.status_code == 302
        card = client.get(response.url).context["cards"][1].card
        assert card.weapons == []
        assert card.rating == 55
        assert [skill.name for skill in card.skills] == ["Nerves of Steel"]

    def test_editing_changes_the_name_and_selection(self, client, model, kit, named):
        url = address(model, f"{named.pk}/edit/")
        initial = client.get(url).context["form"].initial
        assert initial["name"] == "Long range"
        assert initial["assignments"] == [kit["Combat shotgun"].pk]
        response = client.post(
            url,
            fields("Close quarters", [kit["Stiletto knife"]], initial["revision"]),
        )
        assert response.status_code == 302
        named.refresh_from_db()
        assert named.name == "Close quarters"
        assert set(named.assignments.all()) == {kit["Stiletto knife"]}
        assert named.modified.isoformat() != initial["revision"]

    def test_names_are_unique_ignoring_case_and_whitespace(
        self, client, model, kit, named
    ):
        response = client.post(
            address(model, "new/"), fields(" LONG RANGE ", [kit["Stiletto knife"]])
        )
        assert response.status_code == 200
        assert "already has a card with that name" in response.content.decode()
        assert "name" in response.context["form"].errors
        draft = island_props(response, "model-cards")["draft"]
        assert draft["selected"] == [str(kit["Stiletto knife"].pk)]
        assert draft["errors"]["name"]
        assert model.assignment_sets.count() == 1

    def test_get_remove_only_asks_the_question(self, client, model, named):
        response = client.get(address(model, f"{named.pk}/remove/"))
        assert response.status_code == 200
        assert AssignmentSet.objects.filter(pk=named.pk).exists()
        props = island_props(response, "model-cards")
        assert props["action"] == "remove"
        assert props["current"] == str(named.pk)
        assert len(props["cards"]) == 2
        assert props["cards"][1]["revision"] == named.modified.isoformat()
        assert props["cards"][1]["removeHref"] == address(model, f"{named.pk}/remove/")

    def test_removing_the_last_card_leaves_all_equipment(self, client, model, named):
        events = LedgerEvent.objects.count()
        response = client.post(
            address(model, f"{named.pk}/remove/"),
            {"revision": named.modified.isoformat()},
        )
        assert response.status_code == 302
        assert not model.assignment_sets.exists()
        cards = client.get(response.url).context["cards"]
        assert [row.name for row in cards] == ["All equipment"]
        assert LedgerEvent.objects.count() == events
        assert equipment_for(model).count() == 3

    def test_removing_one_card_keeps_the_other_card(self, client, model, named):
        other = save_model_card(model, name="Close quarters", assignments=[])
        response = client.post(
            address(model, f"{named.pk}/remove/"),
            {"revision": named.modified.isoformat()},
        )
        assert response.status_code == 302
        assert [row.id for row in client.get(response.url).context["cards"]] == [
            "",
            str(other.pk),
        ]

    def test_more_than_three_weapons_get_a_note_on_all_equipment(
        self, client, model, named
    ):
        for name in ("Autogun", "Laspistol"):
            give_weapon(model, create_weapon(name))
        response = client.get(address(model))
        cards = response.context["cards"]
        assert cards[0].note == (
            "This model has more weapons than one card can hold. Add a model "
            "card to use it in a battle."
        )
        assert cards[0].warning["cta"] == {
            "label": "Add a model card",
            "href": address(model, "new/"),
        }
        assert cards[0].warning["tone"] == "warning"
        assert not cards[1].note
        props = island_props(response, "model-cards")
        assert props["cards"][0]["warning"] == cards[0].warning
        assert props["cards"][1]["warning"] is None

    @pytest.mark.parametrize(
        "slots,warned", [((2, 2), True), ((0, 0, 0), False), ((1,), False)]
    )
    def test_the_note_counts_weapon_slots(self, client, model, slots, warned):
        for number, size in enumerate(slots):
            give_weapon(model, create_weapon(f"Extra {number}", slots=size))
        cards = client.get(address(model)).context["cards"]
        assert bool(cards[0].note) is warned

    def test_a_card_name_is_escaped_in_the_page(self, client, model):
        save_model_card(model, name="<script>alert(1)</script>", assignments=[])
        drawn = client.get(address(model)).content.decode()
        assert r"\u003Cscript\u003Ealert(1)\u003C/script\u003E" in drawn
        assert "<script>alert(1)</script>" not in drawn


class TestStaleAndInvalidSelections:
    """A stale form cannot replace newer preferences or select another model's kit."""

    @pytest.mark.parametrize("suffix", ["edit/", "remove/"])
    def test_a_stale_revision_does_not_overwrite_a_card(
        self, client, model, named, suffix
    ):
        revision = named.modified.isoformat()
        updated = save_model_card(
            model,
            name="Newer name",
            assignments=[],
            assignment_set=named,
            revision=revision,
        )
        response = client.post(
            address(model, f"{named.pk}/{suffix}"),
            fields("Older name", revision=revision),
        )
        assert response.status_code == 200
        assert "This model card changed." in response.content.decode()
        updated.refresh_from_db()
        assert updated.name == "Newer name"
        assert updated.assignments.count() == 0

    @pytest.mark.parametrize("suffix", ["edit/", "remove/"])
    def test_the_revision_is_required(self, client, model, named, suffix):
        response = client.post(
            address(model, f"{named.pk}/{suffix}"), fields("No revision")
        )
        assert response.status_code == 200
        assert "revision" in response.context["form"].errors
        named.refresh_from_db()
        assert named.name == "Long range"

    @pytest.mark.parametrize("kind", ["profile", "skill", "weapon_profile"])
    def test_non_equipment_roots_and_weapon_children_are_not_selectable(
        self, client, model, kind
    ):
        row = Assignment.objects.filter(
            miniature_root=model, **{f"{kind}__isnull": False}
        ).first()
        assert row is not None
        response = client.post(address(model, "new/"), fields(assignments=[row]))
        assert response.status_code == 200
        assert "assignments" in response.context["form"].errors
        assert not model.assignment_sets.exists()

    def test_another_models_equipment_is_not_selectable(
        self, client, model, make_profile
    ):
        other = hire(model.gang, make_profile("Other profile"), "Donna")
        stolen = give_weapon(other, create_weapon("Stub gun", profiles=[("Shot", 0)]))
        response = client.post(address(model, "new/"), fields(assignments=[stolen]))
        assert response.status_code == 200
        assert "assignments" in response.context["form"].errors
        assert not model.assignment_sets.exists()

    def test_equipment_sold_after_form_validation_is_rechecked_under_lock(
        self, model, kit
    ):
        shotgun = kit["Combat shotgun"]
        sell(shotgun)
        with pytest.raises(ValidationError, match="no longer on this model"):
            save_model_card(model, name="Old selection", assignments=[shotgun])
        assert not model.assignment_sets.exists()
        model.gang.refresh_from_db()
        assert_reconciled(model.gang)

    def test_sold_equipment_is_not_offered(self, client, model, kit):
        shotgun = kit["Combat shotgun"]
        sell(shotgun)
        response = client.get(address(model, "new/"))
        assert shotgun not in response.context["form"].fields["assignments"].queryset
        model.gang.refresh_from_db()
        assert_reconciled(model.gang)


class TestModelCardPermissions:
    """Every route requires this live model's owner."""

    @pytest.mark.parametrize("suffix", ["", "new/", "edit/", "remove/"])
    def test_other_players_cannot_read_or_change_cards(
        self, client, model, named, suffix
    ):
        client.force_login(User.objects.create_user("other-player"))
        path = f"{named.pk}/{suffix}" if suffix in {"edit/", "remove/"} else suffix
        for method in (client.get, client.post):
            assert method(address(model, path)).status_code == 404

    def test_anonymous_readers_are_asked_to_sign_in(self, client, model):
        client.logout()
        response = client.get(address(model))
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]

    def test_the_model_must_belong_to_the_addressed_gang(
        self, client, model, gang_type
    ):
        other = found_gang("Other gang", gang_type, owner=model.gang.owner)
        url = address(model).replace(str(model.gang.pk), str(other.pk))
        assert client.get(url).status_code == 404
        assert client.post(f"{url}new/", fields()).status_code == 404

    def test_a_card_must_belong_to_the_addressed_model(
        self, client, model, make_profile, named
    ):
        other = hire(model.gang, make_profile("Other profile"), "Donna")
        for suffix in ("edit/", "remove/"):
            url = address(other, f"{named.pk}/{suffix}")
            assert client.get(url).status_code == 404
            assert client.post(url, fields()).status_code == 404

    @pytest.mark.parametrize("target", ["gang", "model", "card"])
    def test_malformed_ids_return_404(self, client, model, named, target):
        ids = {
            "gang": str(model.gang.pk),
            "model": str(model.pk),
            "card": str(named.pk),
        }
        url = address(model, f"{named.pk}/edit/").replace(ids[target], "bad-id")
        assert client.get(url).status_code == 404

    def test_archived_models_cannot_be_managed(self, client, model):
        model.membership.archive()
        assert client.get(address(model)).status_code == 404
        assert client.post(address(model, "new/"), fields()).status_code == 404

    def test_archived_gangs_cannot_be_managed(self, client, model):
        model.gang.archive()
        assert client.get(address(model)).status_code == 404
        assert client.post(address(model, "new/"), fields()).status_code == 404

    @pytest.mark.parametrize("screen", ["gang", "model"])
    def test_owners_see_the_layers_action(self, client, model, screen):
        url = (
            f"/n26/gangs/{model.gang.pk}/"
            if screen == "gang"
            else f"/n26/fighters/{model.pk}/edit/"
        )
        response = client.get(url)
        if screen == "model":
            page = island_props(response, "fighter-edit")
            assert page["card"]["stored"]["modelCardsHref"] == address(model)
        else:
            drawn = response.content.decode()
            assert f'href="{address(model)}"' in drawn
            assert 'aria-label="Model cards"' in drawn

    def test_other_readers_never_see_card_management(self, client, model):
        client.force_login(User.objects.create_user("visitor"))
        url = f"/n26/gangs/{model.gang.pk}/"
        response = client.get(url)
        assert response.status_code == 200
        assert f'href="{address(model)}"' not in response.content.decode()
        assert 'aria-label="Model cards"' not in response.content.decode()


def cards_json(client, model):
    response = client.get(address(model), HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    return response.json()


def command(page, action, *, name="", selected=(), card=None):
    return {
        "action": action,
        "request_key": page["requestKey"],
        "card": card["id"] if card else "",
        "name": name,
        "assignments": [str(item.pk) for item in selected],
        "revision": card["revision"] if card else "",
        "equipment_revision": page["equipmentRevision"],
        "last": "1" if len(page["cards"]) == 2 else "0",
    }


def preview(client, model, data):
    return client.get(
        address(model),
        {
            "preview": "1",
            "equipment_revision": data["equipment_revision"],
            "assignments": data["assignments"],
        },
        HTTP_ACCEPT="application/json",
    )


def test_a_draft_leaves_the_saved_cards_and_their_weapon_children_intact(
    client, model, named, kit
):
    shotgun = kit["Combat shotgun"]
    attach(shotgun, create_weapon_accessory("Telescopic sight", price=25))
    buy_weapon_profile(
        shotgun, add_weapon_profile(shotgun.weapon, "Firestorm", price=30)
    )
    page = cards_json(client, model)
    edit = command(
        page, "edit", card=page["cards"][1], selected=[kit["Stiletto knife"]]
    )
    draft = preview(client, model, edit).json()["card"]
    assert draft["rating"] == 55 + 20
    assert [weapon["name"] for weapon in draft["weapons"]] == ["Stiletto knife"]

    everything, saved = cards_json(client, model)["cards"]
    assert everything["card"]["rating"] == 55 + 35 + 20 + 75 + 25 + 30
    assert saved["id"] == str(named.pk)
    assert saved["card"]["rating"] == 55 + 35 + 25 + 30
    (gun,) = saved["card"]["weapons"]
    assert gun["name"] == "Combat shotgun"
    assert [item["text"] for item in gun["accessories"]] == ["Telescopic sight"]
    assert "Firestorm" in [profile["name"] for profile in gun["profiles"]]


def test_manage_model_cards(client, model, kit, endpoint_result):
    events = LedgerEvent.objects.count()
    equipment = set(Assignment.objects.values_list("pk", flat=True))
    page = cards_json(client, model)
    create = command(
        page,
        "create",
        name="Riding kit",
        selected=[kit["Cutter"], kit["Stiletto knife"]],
    )
    draft = preview(client, model, create)
    assert draft.status_code == 200
    projected = draft.json()["card"]
    assert projected["rating"] == 150
    assert projected["typeLine"] == "Fighter (Mounted)"
    assert [weapon["name"] for weapon in projected["weapons"]] == ["Stiletto knife"]
    assert not model.assignment_sets.exists()
    created = endpoint_result(
        client.post(address(model), create, HTTP_ACCEPT="application/json")
    )
    page = created["page"]
    assert created["requestKey"] == create["request_key"] != page["requestKey"]
    assert created["recorded"] and not created["replayed"]
    assert page["cards"][1]["card"] == projected
    assert page["cards"][1]["selected"] == sorted(create["assignments"])
    assert page["cards"][1]["id"] == created["card"]
    assert client.post(address(model), create).json()["replayed"]
    assert model.assignment_sets.count() == 1

    edit = command(page, "edit", name="Close range", card=page["cards"][1])
    edited = endpoint_result(
        client.post(address(model), edit, HTTP_ACCEPT="application/json")
    )
    page = edited["page"]
    row = page["cards"][1]
    assert row["name"] == "Close range"
    assert row["card"]["rating"] == 55
    assert row["card"]["typeLine"] == "Fighter"
    assert row["revision"] != edit["revision"]
    earlier = client.post(address(model), create).json()
    assert earlier["replayed"] and earlier["warning"]
    assert earlier["page"]["cards"] == page["cards"]

    remove = command(page, "remove", card=row)
    removed = endpoint_result(
        client.post(address(model), remove, HTTP_ACCEPT="application/json")
    )
    assert [item["name"] for item in removed["page"]["cards"]] == ["All equipment"]
    assert client.post(address(model), remove).json()["replayed"]
    assert client.post(address(model), edit).json()["warning"]
    assert not model.assignment_sets.exists()
    assert set(Assignment.objects.values_list("pk", flat=True)) == equipment
    assert LedgerEvent.objects.count() == events
    assert_reconciled(model.gang)


def test_card_refusals_keep_field_names_and_cannot_be_reused(
    client, model, named, kit, make_profile
):
    page = cards_json(client, model)
    duplicate = command(page, "create", name=" LONG RANGE ", selected=[kit["Cutter"]])
    failed = client.post(address(model), duplicate)
    assert failed.status_code == 422
    assert failed.json()["errors"]["name"]
    assert failed.json()["recorded"]
    assert client.post(address(model), duplicate).json()["replayed"]
    changed = client.post(address(model), {**duplicate, "name": "Other name"})
    assert changed.status_code == 409
    assert not changed.json().get("recorded")
    assert changed.json()["code"] == "key_used"

    other = hire(model.gang, make_profile("Other profile"), "Donna")
    foreign = give_weapon(other, create_weapon("Stub gun", profiles=[("Shot", 0)]))
    invalid = command(failed.json()["page"], "create", name="", selected=[foreign])
    assert preview(client, model, invalid).status_code == 409
    failed = client.post(address(model), invalid)
    assert failed.status_code == 422
    assert set(failed.json()["errors"]) == {"name", "assignments"}
    assert model.assignment_sets.count() == 1


def test_card_changes_and_last_removal_need_review(client, model, named, kit):
    old = cards_json(client, model)
    row = old["cards"][1]
    removal = command(old, "remove", card=row)
    other = save_model_card(model, name="Other card", assignments=[])
    refused = client.post(address(model), removal)
    assert refused.status_code == 409 and refused.json()["recorded"]
    assert len(refused.json()["page"]["cards"]) == 3
    other.delete()
    replay = client.post(address(model), removal)
    assert replay.status_code == 409 and replay.json()["replayed"]
    assert len(replay.json()["page"]["cards"]) == 2
    save_model_card(
        model,
        name="New name",
        assignments=[kit["Cutter"]],
        assignment_set=named,
        revision=row["revision"],
    )
    for action in ["edit", "remove"]:
        request = command(old, action, name="Stale", card=row)
        request["request_key"] = str(uuid4())
        response = client.post(address(model), request)
        assert response.status_code == 409
        assert response.json()["page"]["cards"][1]["name"] == "New name"
    named.refresh_from_db()
    assert list(named.assignments.all()) == [kit["Cutter"]]


def test_an_attachment_changes_the_preview_without_changing_the_weapon(
    client, model, named, kit
):
    shotgun = kit["Combat shotgun"]
    page = cards_json(client, model)
    row = page["cards"][1]
    data = command(page, "edit", name="Stale", selected=[shotgun], card=row)
    modified = shotgun.modified
    attach(shotgun, create_weapon_accessory("Telescopic sight", price=25))
    shotgun.refresh_from_db()
    assert shotgun.modified == modified
    stale = preview(client, model, data)
    assert stale.status_code == 409
    fresh = stale.json()["page"]
    assert fresh["equipment"] == page["equipment"]
    assert fresh["equipmentRevision"] != page["equipmentRevision"]
    assert fresh["cards"][1]["card"]["rating"] == row["card"]["rating"] + 25
    response = client.post(address(model), data)
    assert response.status_code == 409
    assert response.json()["page"]["equipmentRevision"] == fresh["equipmentRevision"]
    named.refresh_from_db()
    assert named.name == row["name"]
    model.gang.refresh_from_db()
    assert_reconciled(model.gang)


def test_no_preview_or_save_against_sold_equipment(client, model, named, kit):
    page = cards_json(client, model)
    data = command(
        page,
        "edit",
        name="Old selection",
        selected=[kit["Combat shotgun"]],
        card=page["cards"][1],
    )
    sell(kit["Combat shotgun"])
    stale = preview(client, model, data)
    assert stale.status_code == 409
    assert stale.json()["page"]["cards"][1]["selected"] == []
    confirmation = command(page, "remove", card=page["cards"][1])
    confirmation["request_key"] = str(uuid4())
    assert client.post(address(model), confirmation).status_code == 409
    response = client.post(address(model), data)
    assert response.json()["code"] == "cards_changed"
    assert response.status_code == 409
    fresh = response.json()["page"]
    assert fresh["equipmentRevision"] != page["equipmentRevision"]
    assert fresh["cards"][1]["selected"] == []
    assert fresh["cards"][1]["name"] == named.name
    assert fresh["cards"][1]["card"]["rating"] == 55


def test_receipts_and_previews_still_require_the_live_owner(client, model, named, kit):
    page = cards_json(client, model)
    data = command(page, "create", name="New card", selected=[kit["Cutter"]])
    assert client.post(address(model), data).status_code == 200
    client.logout()
    assert client.post(address(model), data).status_code == 401
    client.force_login(User.objects.create_user("other-player"))
    assert preview(client, model, data).status_code == 404
    assert client.post(address(model), data).status_code == 404


def test_unknown_and_malformed_commands_do_not_write(client, model):
    page = cards_json(client, model)
    data = command(page, "create", name="Unknown")
    for invalid in [
        {"action": "sell"},
        {"request_key": ""},
        {"card": "bogus"},
        {"action": "edit", "card": "bogus"},
    ]:
        assert client.post(address(model), {**data, **invalid}).status_code == 400
    assert not model.assignment_sets.exists()


@pytest.mark.django_db(transaction=True)
def test_two_saves_of_the_same_card_run_once(client, model, kit):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections
    from django.http import QueryDict

    from n26.core.assignment_sets import change_model_card
    from n26.core.models import Miniature, ModelChoiceReceipt

    page = cards_json(client, model)
    fields = command(page, "create", name="Both tabs", selected=[kit["Cutter"]])
    barrier = Barrier(2)
    actor = model.gang.owner

    def save(_):
        close_old_connections()
        try:
            data = QueryDict(mutable=True)
            data.update(fields)
            data.setlist("assignments", fields["assignments"])
            instance = Miniature.objects.get(pk=model.pk)
            barrier.wait(timeout=15)
            return change_model_card(
                instance,
                actor=actor,
                action="create",
                card_id=None,
                request_key=fields["request_key"],
                data=data,
            )
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(save, range(2)))
    assert all(result["status"] == 200 for result in results)
    assert sum(result["replayed"] for result in results) == 1
    assert results[0]["card"] == results[1]["card"]
    assert (
        model.assignment_sets.count()
        == ModelChoiceReceipt.objects.filter(gang=model.gang).count()
        == 1
    )


class TestModelCardQueryGrowth:
    """More named cards reuse the hydrated equipment and modifier index."""

    def test_more_cards_do_not_add_queries(self, client, model, named, kit):
        xp = create_counter("XP")
        ranks = create_rank_table("Fighter ranks", xp, initial_title="Rookie")
        add_rank_threshold(ranks, 4, title="Rookie")
        with operation(model.gang, actor=model.gang.owner) as op:
            op.assign(ranks, miniature=model)
            counter = op.assign(xp, miniature=model)
            op.open_counter(counter, 0)
        # Hold content shape constant: the Cutter's modifier needs hydration
        # that a shotgun-only card does not. Only the number of cards grows.
        save_model_card(
            model,
            name=named.name,
            assignments=list(kit.values()),
            assignment_set=named,
            revision=named.modified.isoformat(),
        )

        def count():
            client.get(address(model))
            with CaptureQueriesContext(connection) as captured:
                response = client.get(address(model))
                assert response.status_code == 200
            return len(captured)

        small = count()
        for number in range(6):
            save_model_card(
                model,
                name=f"Selection {number}",
                assignments=list(kit.values()),
            )
        assert count() <= small
        assert len(client.get(address(model)).context["cards"]) == 8
