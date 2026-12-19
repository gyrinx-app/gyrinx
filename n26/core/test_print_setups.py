"""The live Print setup page and the printed document share the same selections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from django.contrib.auth.models import User
from django.db import close_old_connections, connection, connections
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import Gang, PrintConfig
from n26.core.operations import operation
from n26.tests.fixtures import island_props

pytestmark = pytest.mark.django_db
JSON = {"HTTP_ACCEPT": "application/json"}


@pytest.fixture
def sheet(client, owner, gang_type, make_profile, make_statline):
    from n26.library.authoring import create_weapon

    gang = Gang.objects.create(
        name="Ash", owner=owner, gang_type=gang_type, starting_credits=500, credits=500
    )
    profile = make_profile("Ganger", price=50)
    make_statline(profile, movement=5, weapon_skill=4, toughness=3)
    gun = create_weapon("Stub gun", price=5)
    with operation(gang, actor=owner) as op:
        first = op.hire(profile, "Vale")
        second = op.hire(profile, "Rook")
        weapon = op.give_weapon(first, gun, paid=5)
    client.force_login(owner)
    return gang, first, second, weapon


def at(gang):
    return reverse("n26-print-setup", args=[gang.pk])


def draft(page, first, weapon, **overrides):
    return {
        "intent": "save",
        "name": "Watch",
        "picker": "1",
        "config": page["config"],
        "revision": page["revision"],
        "scratch_revision": page["scratchRevision"],
        "orientation": "landscape",
        "include_header": "on",
        "fighters": [str(first.pk)],
        "weapons": [str(weapon.pk)],
        f"model-{weapon.pk}": str(first.pk),
        **overrides,
    }


def test_save_and_print_share_one_selection(client, sheet, endpoint_result):
    gang, first, second, weapon = sheet
    page = island_props(client.get(at(gang)).content, "print-picker")
    assert page["canSave"] and page["csrfToken"] and not page["config"]
    body = draft(page, first, weapon)
    result = endpoint_result(client.post(page["here"], body, **JSON))
    assert result["outcome"] == "saved"
    assert result["message"] == "Saved Watch."
    chosen = result["setup"]
    assert chosen["name"] == "Watch" and chosen["count"] == 1
    updated = client.get(chosen["href"], **JSON).json()
    assert updated["saved"] == [chosen]
    assert updated["revision"] == chosen["revision"]
    assert updated["values"]["orientation"] == "landscape"
    assert not updated["values"]["include_notes"]
    assert [m["id"] for m in updated["models"] if m["ticked"]] == [str(first.pk)]
    assert client.post(at(gang), body, **JSON).json()["setup"] == chosen
    assert client.get(chosen["printHref"]).status_code == 200
    printing = draft(
        updated,
        first,
        weapon,
        intent="print",
        name="WATCH",
        fighters=[str(second.pk)],
        weapons=[],
    )
    again = client.post(at(gang), printing, **JSON).json()["setup"]
    config = gang.print_configs.get()
    assert again["id"] == chosen["id"] and again["revision"] != chosen["revision"]
    assert list(config.miniatures.all()) == [second]
    assert not config.assignments.exists()
    assert config.name == "Watch"
    stale = client.post(at(gang), draft(updated, first, weapon), **JSON)
    assert stale.status_code == 409 and stale.json()["reviewHref"] == chosen["href"]
    original = client.post(at(gang), body, **JSON)
    assert original.status_code == 409 and "name" in original.json()["errors"]
    assert list(config.miniatures.all()) == [second]


def test_unnamed_print_requires_the_current_scratch_selection(client, sheet):
    gang, first, second, weapon = sheet
    page = client.get(at(gang), **JSON).json()
    body = draft(page, first, weapon, name="", intent="print")
    saved = client.post(at(gang), body, **JSON).json()["setup"]
    current = client.get(at(gang), **JSON).json()
    assert current["scratchRevision"] == saved["revision"]
    assert current["saved"] == []
    new = draft(
        current, first, weapon, name="", intent="print", fighters=[], weapons=[]
    )
    assert client.post(at(gang), new, **JSON).status_code == 200
    assert client.post(at(gang), body, **JSON).status_code == 409
    scratch = gang.print_configs.get()
    assert scratch.is_scratch and not scratch.miniatures.exists()


def test_reviewed_print_does_not_drop_changed_choices_or_make_empty_config(
    client, sheet
):
    gang, first, second, weapon = sheet
    page = client.get(at(gang), **JSON).json()
    body = draft(page, first, weapon)
    for fields, status, field in [
        ({"picker": ""}, 422, "__all__"),
        ({"name": "  "}, 422, "name"),
        ({"orientation": "diagonal"}, 422, "orientation"),
        ({"name": "x" * 201}, 422, "name"),
        ({"fighters": [str(second.pk)]}, 409, "__all__"),
        ({f"model-{weapon.pk}": str(second.pk)}, 409, "__all__"),
        ({"fighters": ["not-a-model"]}, 409, "__all__"),
    ]:
        answer = client.post(at(gang), body | fields, **JSON)
        assert answer.status_code == status and field in answer.json()["errors"]
    with operation(gang, actor=gang.owner) as op:
        op.remove(first.membership)
    assert client.post(at(gang), body, **JSON).status_code == 409
    assert not gang.print_configs.exists()


def test_only_the_owner_has_edit_links_or_can_submit(client, sheet):
    gang, first, second, weapon = sheet
    page = client.get(at(gang), **JSON).json()
    body = draft(page, first, weapon)
    saved = client.post(at(gang), body, **JSON).json()["setup"]
    client.force_login(User.objects.create_user("reader"))
    reader = client.get(at(gang), **JSON).json()
    assert not reader["canSave"] and not reader["csrfToken"]
    assert reader["saved"][0]["href"] == ""
    assert reader["saved"][0]["printHref"] == saved["printHref"]
    assert client.post(at(gang), body, **JSON).status_code == 404
    client.logout()
    assert client.post(at(gang), body, **JSON).status_code == 401


def test_many_saved_setups_use_the_same_number_of_queries(client, sheet):
    gang, first, second, weapon = sheet

    def add(name):
        setup = PrintConfig.objects.create(gang=gang, name=name)
        setup.miniatures.set([first, second])
        setup.assignments.set([weapon])

    def measure(n):
        with CaptureQueriesContext(connection) as queries:
            page = client.get(at(gang), **JSON).json()
        assert len(page["saved"]) == n
        return len(queries)

    add("North")
    measure(1)
    one = measure(1)
    for name in ["South", "East", "West"]:
        add(name)
    assert measure(4) == one


@pytest.mark.django_db(transaction=True)
def test_two_new_selections_cannot_replace_each_other(client, sheet):
    gang, first, second, weapon = sheet
    page = client.get(at(gang), **JSON).json()
    gate = Barrier(2, timeout=30)

    def save(body):
        close_old_connections()
        try:
            browser = Client()
            browser.cookies.update(client.cookies)
            gate.wait()
            return browser.post(
                at(gang), body, HTTP_ACCEPT="application/json"
            ).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                save,
                [
                    draft(page, first, weapon),
                    draft(
                        page,
                        first,
                        weapon,
                        name="watch",
                        fighters=[str(second.pk)],
                        weapons=[],
                    ),
                ],
            )
        )
    assert sorted(results) == [200, 409]
    chosen = gang.print_configs.get()
    expected = first if results[0] == 200 else second
    assert list(chosen.miniatures.all()) == [expected]
    assert chosen.assignments.exists() == (expected == first)


def test_compatible_retry_cannot_overwrite_a_newer_save_from_the_native_form(
    client, sheet
):
    gang, first, second, weapon = sheet
    body = draft(client.get(at(gang), **JSON).json(), first, weapon)
    saved = client.post(at(gang), body, **JSON).json()["setup"]
    page = client.get(saved["href"], **JSON).json()
    newer = draft(page, first, weapon, fighters=[str(second.pk)], weapons=[])
    assert client.post(at(gang), newer).status_code == 302
    # The original signed form in another tab is still usable for a new name.
    stale = draft(page, first, weapon)
    assert client.post(at(gang), stale).status_code == 200
    assert client.post(at(gang), stale, **JSON).status_code == 409
    assert list(gang.print_configs.get().miniatures.all()) == [second]
    copy = client.post(at(gang), stale | {"name": "North"}, **JSON).json()
    assert copy["setup"]["id"] != saved["id"]
    assert list(gang.print_configs.get(name="North").miniatures.all()) == [first]


def test_moving_a_weapon_between_selected_models_requires_review(client, sheet):
    gang, first, second, weapon = sheet
    body = draft(
        client.get(at(gang), **JSON).json(),
        first,
        weapon,
        fighters=[str(first.pk), str(second.pk)],
    )
    saved = client.post(at(gang), body, **JSON).json()["setup"]
    body.update(config=saved["id"], revision=saved["revision"])
    with operation(gang, actor=gang.owner) as op:
        op.reassign(weapon, second)
    response = client.post(at(gang), body, **JSON)
    assert response.status_code == 409
    assert response.json()["reviewHref"] == saved["href"]
    assert response.json()["outcome"] == "conflict"
    assert client.get(saved["href"], **JSON).json()["revision"] == saved["revision"]


def test_json_setup_is_private_and_uses_the_current_csrf_token(client, sheet):
    gang, first, second, weapon = sheet
    secure = Client(enforce_csrf_checks=True)
    secure.force_login(gang.owner)
    response = secure.get(at(gang), HTTP_ACCEPT="application/json")
    assert "no-store" in response["Cache-Control"]
    assert "Accept" in response["Vary"]
    body = draft(response.json(), first, weapon)
    assert (
        secure.post(at(gang), body, HTTP_ACCEPT="application/json").status_code == 403
    )
    assert not gang.print_configs.exists()
    assert (
        secure.post(
            at(gang),
            body,
            HTTP_ACCEPT="application/json",
            HTTP_X_CSRFTOKEN=response.json()["csrfToken"],
        ).status_code
        == 200
    )


def test_more_models_with_weapons_do_not_add_queries_to_setup(
    client, sheet, make_profile, make_statline
):
    gang, _, _, weapon = sheet

    def measure():
        with CaptureQueriesContext(connection) as queries:
            page = client.get(at(gang), **JSON).json()
        return len(queries), len(page["models"])

    measure()
    queries, models = measure()
    assert models == 2
    profile = make_profile("Hunter", price=15)
    make_statline(profile, movement=5, weapon_skill=4, toughness=3)
    with operation(gang, actor=gang.owner) as op:
        for name in ["Pax", "Moss", "Silt", "Rill"]:
            model = op.hire(profile, name)
            op.give_weapon(model, weapon.weapon, paid=5)
    assert measure() == (queries, 6)
