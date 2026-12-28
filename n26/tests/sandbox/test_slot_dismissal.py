"""Authors decide whether a slot's empty choice can be hidden."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import DismissedOffer, ModelChoiceReceipt
from n26.core.render import render_gang
from n26.core.views.choose import find_slot, link_slots, settle_dismissed
from n26.library.authoring import (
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
def gang(gang_type, owner):
    return found_gang("Choice keepers", gang_type, owner=owner)


@pytest.fixture(params=["model", "gang"])
def choice(request, gang, make_profile):
    kind = create_slot_type("Custom choice")
    pick = create_pickable("First option", kind)
    picks = create_picklist("Options", kind, members=[pick])
    slot = create_slot("Available choice", kind, picks)
    miniature = None
    if request.param == "model":
        miniature = hire(gang, make_profile("Ganger"), "Rook")
        assignment = assign(slot, miniature=miniature)
        edit = reverse("n26-edit-fighter", args=[miniature.pk])
    else:
        assignment = assign(slot, gang=gang)
        edit = reverse("n26-edit-gang", args=[gang.pk]) + "?tab=dismissed"
    sheet = render_gang(gang)
    holder = sheet.models[0] if miniature else sheet
    link_slots(gang, holder)
    line = next(line for line in holder.questions if line.kind_label == slot.name)
    return SimpleNamespace(
        slot=slot,
        kind=kind,
        pick=pick,
        line=line,
        miniature=miniature,
        assignment=assignment,
        edit=edit,
    )


def dismiss_url(gang, choice):
    return reverse("n26-dismiss-offer", args=[gang.pk, choice.line.key])


def restore_url(gang, choice):
    return reverse("n26-restore-offer", args=[gang.pk, choice.line.key])


def test_native_dismissal_returns_to_the_selected_card(client, owner, gang, choice):
    client.force_login(owner)
    at = reverse("n26-gang", args=[gang.pk])
    page = BeautifulSoup(client.get(at).content, "html.parser")
    form = page.select_one(f'form[action^="{dismiss_url(gang, choice)}"]')
    back = form.select_one('input[name="back"]')["value"]
    assert back == (at if choice.miniature else at + "#info")
    picker = page.select_one(f'a[href^="{choice.line.href}"]')
    assert client.get(picker["href"]).context["back"] == back
    response = client.post(form["action"], {"back": back})
    assert response.url == back


class TestChoicesThatStayAvailable:
    def test_the_choice_link_stays_without_a_dismiss_button(
        self, client, owner, gang, choice
    ):
        client.force_login(owner)
        revise(choice.slot, allow_dismissal=False)
        addresses = [reverse("n26-gang", args=[gang.pk])]
        if choice.miniature:
            addresses.append(choice.edit)
        for address in addresses:
            body = client.get(address).content.decode()
            assert choice.line.href in body
            assert dismiss_url(gang, choice) not in body

    def test_a_stale_dismiss_request_is_refused(self, client, owner, gang, choice):
        client.force_login(owner)
        revise(choice.slot, allow_dismissal=False)
        response = client.post(
            dismiss_url(gang, choice),
            {"request_key": str(uuid4()), "back": choice.edit},
            follow=True,
        )
        assert response.status_code == 200
        assert "This choice must stay available." in response.content.decode()
        assert not DismissedOffer.objects.filter(gang=gang).exists()

    def test_a_removed_choice_dismissal_replays_its_terminal_result(
        self, client, owner, gang, choice
    ):
        client.force_login(owner)
        remove(choice.assignment)
        payload = {"request_key": str(uuid4()), "back": choice.edit}
        url = dismiss_url(gang, choice)
        first = client.post(url, payload, HTTP_ACCEPT="application/json")
        assert first.status_code == 409
        assert first.json() == {
            "code": "choice_unavailable",
            "terminal": True,
            "requestKey": payload["request_key"],
            "errors": {
                "__all__": [
                    "This choice was removed before the save was applied. This save was not applied."
                ]
            },
        }
        receipt = ModelChoiceReceipt.objects.get(
            gang=gang, request_key=payload["request_key"]
        )
        assert receipt.result["outcome"] == "unavailable"
        retry = client.post(url, payload, HTTP_ACCEPT="application/json")
        assert retry.status_code == 409
        assert retry.json() == first.json()
        assert not DismissedOffer.objects.filter(gang=gang).exists()

    def test_a_previously_dismissed_choice_becomes_available_again(
        self, client, owner, gang, choice
    ):
        client.force_login(owner)
        client.post(dismiss_url(gang, choice), {"request_key": str(uuid4())})
        assert DismissedOffer.objects.filter(gang=gang).exists()
        revise(choice.slot, allow_dismissal=False)

        sheet = render_gang(gang)
        settle_dismissed(gang, hide_only=(sheet, *sheet.models))
        holder = sheet.models[0] if choice.miniature else sheet
        line = next(line for line in holder.questions if line.key == choice.line.key)
        assert line.dismissed is False
        assert line.allow_dismissal is False

        body = client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
        assert choice.line.href in body
        edit = client.get(choice.edit).content.decode()
        assert restore_url(gang, choice) not in edit
        assert dismiss_url(gang, choice) not in edit
        if choice.miniature:
            assert choice.line.href in edit

    def test_players_can_still_make_the_choice(self, client, owner, gang, choice):
        client.force_login(owner)
        revise(choice.slot, allow_dismissal=False)
        response = client.post(
            choice.line.href,
            {
                "request_key": str(uuid4()),
                "thing": f"library.pickable:{choice.pick.pk}",
            },
        )
        assert response.status_code == 302
        assert find_slot(gang, choice.line.key).slot.chosen_name == choice.pick.name

    def test_allowing_dismissal_again_restores_the_normal_controls(
        self, client, owner, gang, choice
    ):
        client.force_login(owner)
        revise(choice.slot, allow_dismissal=False)
        revise(choice.slot, allow_dismissal=True)
        client.post(dismiss_url(gang, choice), {"request_key": str(uuid4())})
        assert DismissedOffer.objects.filter(gang=gang).exists()
        body = client.get(choice.edit).content.decode()
        assert restore_url(gang, choice) in body
        client.post(restore_url(gang, choice), {"request_key": str(uuid4())})
        assert not DismissedOffer.objects.filter(gang=gang).exists()


def test_protected_choices_do_not_add_queries_per_model(gang, make_profile):
    kind = create_slot_type("Custom choice")
    picks = create_picklist("Options", kind)
    slot = create_slot("Available choice", kind, picks, allow_dismissal=False)
    profile = make_profile("Ganger")

    def add_model(name):
        miniature = hire(gang, profile, name)
        assign(slot, miniature=miniature)

    def draw():
        sheet = render_gang(gang)
        settle_dismissed(gang, hide_only=(sheet, *sheet.models))
        link_slots(gang, sheet, *sheet.models)
        assert all(
            not line.allow_dismissal
            for card in sheet.models
            for line in card.questions
            if line.kind_label == slot.name
        )

    add_model("Rook")
    with CaptureQueriesContext(connection) as one:
        draw()
    for name in ("Finch", "Wren", "Jay", "Crow"):
        add_model(name)
    with CaptureQueriesContext(connection) as five:
        draw()
    assert len(five) == len(one)


def test_an_earlier_dismissal_cannot_hide_a_protected_injury_control(
    client, owner, gang, make_profile
):
    kind = create_slot_type("Custom injury", is_lasting_effect=True)
    picks = create_picklist("Custom injury table", kind)
    slot = create_slot("Record injuries", kind, picks)
    miniature = hire(gang, make_profile("Ganger"), "Rook")
    assign(slot, miniature=miniature)
    edit_url = reverse("n26-edit-fighter", args=[miniature.pk])
    client.force_login(owner)

    def injury_control():
        props = fighter_edit_props(client.get(edit_url))
        return next(
            part["control"]
            for row in props["card"]["details"]
            for part in row["parts"]
            if part["kind"] == "choice"
            and part["control"]["label"] == "Record injuries"
        )

    dismiss = injury_control()["dismissHref"]
    assert dismiss
    client.post(dismiss)
    assert DismissedOffer.objects.filter(gang=gang).exists()
    revise(slot, allow_dismissal=False)

    control = injury_control()
    assert "/choose/" in control["href"]
    assert not control["dismissHref"]
    assert (
        "Record injuries"
        not in client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
    )


def test_dismissed_panel_queries_stay_flat_as_choices_grow(client, owner, gang):
    client.force_login(owner)
    kind = create_slot_type("Canal")
    pick = create_pickable("Harbour", kind)
    picks = create_picklist("Docks", kind, members=[pick])
    at = reverse("n26-edit-gang", args=[gang.pk]) + "?tab=dismissed"

    def dismiss_more(start, stop):
        labels = [f"Lock {n}" for n in range(start, stop)]
        for label in labels:
            assign(create_slot(label, kind, picks), gang=gang)
        sheet = render_gang(gang)
        link_slots(gang, sheet)
        for line in sheet.questions:
            if line.kind_label in labels:
                response = client.post(
                    reverse("n26-dismiss-offer", args=[gang.pk, line.key]),
                    {"request_key": str(uuid4())},
                    HTTP_ACCEPT="application/json",
                )
                assert response.status_code == 200

    def query_count(size):
        with CaptureQueriesContext(connection) as queries:
            response = client.get(at, HTTP_ACCEPT="application/json")
        assert response.status_code == 200
        choices = response.json()["choices"]
        assert len(choices) == size
        assert len({choice["requestKey"] for choice in choices}) == size
        assert len({choice["restoreHref"] for choice in choices}) == size
        return len(queries)

    dismiss_more(0, 1)
    query_count(1)
    one = query_count(1)
    dismiss_more(1, 7)
    assert query_count(7) == one
