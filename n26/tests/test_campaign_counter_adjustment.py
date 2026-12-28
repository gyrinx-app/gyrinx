"""One deliberate campaign counter change, retaining existing tally permissions."""

import json

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import Assignment, CampaignParticipant, LedgerEvent
from n26.core.render import render_gang
from n26.tests.fixtures import island_props, library_setup
from n26.tests.sandbox.actions import (
    assign,
    create_counter,
    ef_contributes_to_counter,
    found_campaign,
    found_gang,
    modifier,
    targets_gang_alone,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(client, campaign_type, gang_type):
    arbitrator = User.objects.create_user("arbitrator")
    player = User.objects.create_user("player")
    campaign = found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    CampaignParticipant.objects.create(
        campaign=campaign, user=player, state=CampaignParticipant.State.ACCEPTED
    )
    with campaign_operation(campaign, actor=arbitrator) as op:
        counter = op.add_counter("Meat", opening=2)
        op.add_label("Allegiance", ["Loyal", "Rebel"])
    modifier(
        "Rules add three Meat",
        targets_gang_alone(),
        ef_contributes_to_counter(counter, 3),
        carried_by=campaign.additions,
    )
    gang = found_gang("Rust Kings", gang_type, owner=player)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.add_gang(gang)
    held = Assignment.objects.get(gang_root=gang, counter=counter, archived=False)
    client.force_login(arbitrator)
    return arbitrator, player, campaign, gang, held


def address(held):
    return reverse("n26-tally", args=[held.pk])


def events(held):
    return LedgerEvent.objects.filter(assignment=held, kind=LedgerEvent.Kind.TALLIED)


def reading(gang):
    return next(
        line for line in render_gang(gang).campaign.counters if line.name == "Meat"
    )


def test_the_full_page_mounts_the_counter_adjustment_island(client, setup):
    _, _, _, gang, held = setup
    response = client.get(address(held))
    props = response.context["counter_preview"]
    assert props["page"]["title"] == "Edit Meat"
    assert props["page"]["action"] == address(held)
    assert props["page"]["submitLabel"] == "Save"
    assert props["page"]["cancelUrl"] == reverse("n26-gang", args=[gang.pk])
    assert props["page"]["back"] == props["page"]["cancelUrl"]
    assert props["page"]["csrfToken"]
    assert [crumb["label"] for crumb in props["page"]["breadcrumbs"]] == [
        gang.name,
        "Edit Meat",
    ]
    assert island_props(response.content, "counter-adjustment")["page"]["title"] == (
        "Edit Meat"
    )
    dialog = client.get(address(held), HTTP_HX_REQUEST="true")
    assert "page" not in dialog.context["counter_preview"]


def test_amount_form_is_read_only_and_separates_recorded_from_contributed_values(
    client, setup
):
    _, _, _, gang, held = setup
    before = events(held).count()
    response = client.get(address(held))
    assert response.status_code == 200
    html = response.content.decode()
    soup = BeautifulSoup(html, "html.parser")
    props = response.context["counter_preview"]
    assert props in [
        json.loads(script.string)
        for script in soup.find_all("script", {"type": "application/json"})
    ]
    assert (props["value"], props["recorded"]) == (5, 2)
    assert props["change"] == ""
    assert events(held).count() == before
    assert (reading(gang).value, reading(gang).tallied) == (5, 2)


@pytest.mark.parametrize("actor", ["arbitrator", "player"])
def test_one_amount_records_one_change_with_the_actor_and_preserves_contributions(
    client, setup, actor
):
    arbitrator, player, campaign, gang, held = setup
    person = arbitrator if actor == "arbitrator" else player
    client.force_login(person)
    before = events(held).count()
    back = reverse("n26-campaign", args=[campaign.pk]) + "#gangs"
    response = client.post(address(held), {"adjust": 1, "change": 15, "back": back})
    assert response.status_code == 302
    assert response.url == back
    assert events(held).count() == before + 1
    event = events(held).latest("created")
    assert event.actor == person
    assert event.note == "+15 → 17"
    assert (reading(gang).value, reading(gang).tallied) == (20, 17)


def test_removing_an_amount_floors_the_recorded_value_without_removing_contributions(
    client, setup
):
    _, _, _, gang, held = setup
    assert client.post(address(held), {"adjust": 1, "change": -15}).status_code == 302
    assert (reading(gang).value, reading(gang).tallied) == (3, 0)
    assert events(held).latest("created").note == "-2 → 0"


@pytest.mark.parametrize("value", ["", "0", "words", "1001", "-1001"])
def test_invalid_amount_redraws_errors_without_a_change(client, setup, value):
    _, _, _, _, held = setup
    before = events(held).count()
    response = client.post(address(held), {"adjust": 1, "change": value})
    assert response.status_code == 200
    assert response.context["form"].errors["change"]
    assert events(held).count() == before


def test_unrelated_readers_and_arbitrator_of_personal_counter_are_refused(
    client, setup
):
    arbitrator, _, _, gang, held = setup
    client.force_login(User.objects.create_user("stranger"))
    assert client.get(address(held)).status_code == 404
    assert client.post(address(held), {"adjust": 1, "change": 15}).status_code == 404
    client.force_login(arbitrator)
    personal = assign(create_counter("Personal counter"), gang=gang)
    assert client.get(address(personal)).status_code == 404
    assert (
        client.post(address(personal), {"adjust": 1, "change": 15}).status_code == 404
    )


def test_return_target_is_validated_for_cancel_and_submit(client, setup):
    _, _, _, gang, held = setup
    target = "https://example.com/outside"
    response = client.get(address(held), {"back": target})
    assert response.context["back"] == reverse("n26-gang", args=[gang.pk])
    assert target not in response.content.decode()
    assert client.post(
        address(held), {"adjust": 1, "change": 1, "back": target}
    ).url == reverse("n26-gang", args=[gang.pk])


def test_campaign_and_owner_roster_offer_amount_links_but_readers_do_not(client, setup):
    _, player, campaign, gang, held = setup
    page = reverse("n26-campaign", args=[campaign.pk])
    props = island_props(client.get(page).content, "campaign-gangs")
    assert props["gangs"][0]["counters"][0]["adjustHref"].startswith(address(held))
    client.force_login(player)
    assert (
        "Edit Meat" in client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
    )
    client.force_login(User.objects.create_user("reader"))
    props = island_props(client.get(page).content, "campaign-gangs")
    assert not props["gangs"][0]["counters"][0]["adjustHref"]
    assert not props["gangs"][0]["removeHref"]
    assert (
        "Edit Meat"
        not in client.get(reverse("n26-gang", args=[gang.pk])).content.decode()
    )


def test_removing_from_zero_shows_an_error_without_recording_an_empty_change(
    client, setup
):
    _, _, _, gang, held = setup
    assert client.post(address(held), {"adjust": 1, "change": -2}).status_code == 302
    before = events(held).count()
    response = client.post(address(held), {"adjust": 1, "change": -5})
    assert response.status_code == 200
    assert "already 0" in response.context["form"].errors["change"][0]
    assert events(held).count() == before
    assert (reading(gang).value, reading(gang).tallied) == (3, 0)


@pytest.mark.parametrize("actor", ["arbitrator", "player"])
@pytest.mark.parametrize("origin", ["n26-campaign", "n26-gang"])
def test_one_point_updates_just_the_counter_and_sends_a_toast(
    client, setup, actor, origin
):
    arbitrator, player, campaign, gang, held = setup
    client.force_login(arbitrator if actor == "arbitrator" else player)
    back = reverse(origin, args=[campaign.pk if origin == "n26-campaign" else gang.pk])
    response = client.post(
        address(held), {"change": 1, "back": back}, HTTP_HX_REQUEST="true"
    )
    assert response.status_code == 200
    soup = BeautifulSoup(response.content, "html.parser")
    if origin == "n26-campaign":
        host = soup.find(id="n26-campaign-gangs")
        props = island_props(response.content, "campaign-gangs")
        assert props["gangs"][0]["counters"][0]["value"] == 6
        assert not host.select('[data-react-name="income-tooltip"]')
    else:
        host = soup.find(id=f"n26-counter-{held.pk}")
        assert host.select_one("[data-counter-value]").get_text(strip=True) == "6"
        assert not soup.find(id="n26-campaign-gangs")
    assert host["hx-swap-oob"] == "true"
    assert not soup.find("html")
    assert "HX-Replace-Url" not in response
    assert (
        json.loads(response["HX-Trigger"])["n26-toasts"][0]["message"]
        == "Meat is now 6."
    )
    assert (reading(gang).value, reading(gang).tallied) == (6, 3)
    if origin == "n26-gang":
        pencil = host.find("a", {"aria-label": "Edit Meat"})
        assert pencil["hx-get"] == pencil["href"]
        assert host.find("form")


def test_the_owner_sheets_use_async_counter_controls(client, setup):
    _, player, campaign, gang, held = setup
    client.force_login(player)
    for route, pk in [("n26-campaign", campaign.pk), ("n26-gang", gang.pk)]:
        soup = BeautifulSoup(
            client.get(reverse(route, args=[pk])).content, "html.parser"
        )
        if route == "n26-campaign":
            props = island_props(str(soup), "campaign-gangs")
            assert props["gangs"][0]["counters"][0]["adjustHref"].startswith(
                address(held)
            )
            assert not soup.find(id=f"n26-counter-{held.pk}")
            continue
        props = island_props(str(soup), "gang-sheet")
        counter = next(
            part
            for row in props["campaign"]["rows"]
            for part in row["parts"]
            if part["kind"] == "counter" and part["assignment"] == str(held.pk)
        )
        assert counter["href"] == address(held)
        host = soup.find(id=f"n26-counter-{held.pk}")
        pencil = host.find("a", {"aria-label": "Edit Meat"})
        assert pencil["href"] == counter["adjustHref"]
        assert "hx-swap" not in pencil
        assert len(host.find_all("form")) == 2
        for form in host.find_all("form"):
            assert form["method"] == "post"
            assert form["action"] == address(held)
            assert "hx-post" not in form


@pytest.mark.parametrize("json_command", [True, False])
@pytest.mark.parametrize("preferences", ["", "?sort=-counter-0&group="])
def test_the_async_counter_update_adds_no_queries_as_campaign_gangs_grow(
    client, setup, gang_type, preferences, json_command
):
    arbitrator, player, campaign, _, held = setup
    payload = {
        "change": 1,
        "back": reverse("n26-campaign", args=[campaign.pk]) + preferences,
    }

    def save():
        from uuid import uuid4

        if json_command:
            return client.post(
                address(held),
                {**payload, "adjust": 1, "table": 1, "request_key": str(uuid4())},
                HTTP_ACCEPT="application/json",
            )
        return client.post(address(held), payload, HTTP_HX_REQUEST="true")

    save()
    with CaptureQueriesContext(connection) as few:
        assert save().status_code == 200
    for number in range(6):
        other = found_gang(f"Other gang {number}", gang_type, owner=player)
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.add_gang(other)
    with CaptureQueriesContext(connection) as many:
        assert save().status_code == 200
    assert len(many) <= len(few)


@pytest.mark.parametrize("actor", ["arbitrator", "player"])
@pytest.mark.parametrize("origin", ["n26-campaign", "n26-gang"])
def test_pencil_dialog_validates_and_saves_without_reloading_the_page(
    client, setup, actor, origin
):
    arbitrator, player, campaign, gang, held = setup
    client.force_login(arbitrator if actor == "arbitrator" else player)
    back = reverse(origin, args=[campaign.pk if origin == "n26-campaign" else gang.pk])
    response = client.get(address(held), {"back": back}, HTTP_HX_REQUEST="true")
    soup = BeautifulSoup(response.content, "html.parser")
    dialog = soup.find(id="n26-campaign-state-dialog")
    assert dialog.find("form")["hx-post"] == address(held)
    assert dialog.find("input", {"name": "back"})["value"] == back
    before = events(held).count()
    response = client.post(
        address(held), {"adjust": 1, "change": 0, "back": back}, HTTP_HX_REQUEST="true"
    )
    assert response.context["form"].errors["change"]
    assert BeautifulSoup(response.content, "html.parser").find(
        id="n26-campaign-state-dialog"
    )
    assert events(held).count() == before
    response = client.post(
        address(held), {"adjust": 1, "change": 15, "back": back}, HTTP_HX_REQUEST="true"
    )
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("html")
    assert not soup.find(id="n26-gang-sheet")
    if origin == "n26-campaign":
        assert (
            island_props(response.content, "campaign-gangs")["gangs"][0]["counters"][0][
                "value"
            ]
            == 20
        )
    else:
        assert (
            soup.find(id=f"n26-counter-{held.pk}")
            .select_one("[data-counter-value]")
            .get_text(strip=True)
            == "20"
        )
    assert not soup.find(id="n26-campaign-state-dialog-host").get_text(strip=True)
    assert response["HX-Replace-Url"] == back
    assert events(held).count() == before + 1


@pytest.fixture
def campaign_label(setup):
    return setup[2]


def label_control(client, gang):
    soup = BeautifulSoup(
        client.get(reverse("n26-gang", args=[gang.pk])).content, "html.parser"
    )
    state = soup.find(id="n26-campaign-state")
    return state, state.find("a", {"aria-label": "Edit Allegiance"})


def test_campaign_state_has_its_own_management_card_and_every_label_has_a_pencil(
    client, setup, campaign_label
):
    _, player, _, gang, _ = setup
    client.force_login(player)
    state, pencil = label_control(client, gang)
    assert state.find("h2").get_text(" ", strip=True) == "Campaign · Dust Falls"
    management = state.find_parent("aside", class_="n26-sheet-management")
    assert state.parent == management.find(
        "div", attrs={"data-section": "campaign"}, recursive=False
    )
    assert management.find_previous_sibling("section", id="roster")
    assert management.find(id="roster-stash")
    assert not state.find(id="n26-activities")
    props = island_props(str(state.find_parent("html")), "gang-sheet")
    label = next(
        part["control"]
        for row in props["campaign"]["rows"]
        for part in row["parts"]
        if part["kind"] == "choice" and part["control"]["label"] == "Allegiance"
    )
    assert pencil["href"] == label["href"]
    assert "hx-get" not in pencil
    assert "dialog=campaign" in pencil["href"]
    assert state.find("button", {"aria-label": "Add one to Meat"})
    assert state.find("button", {"aria-label": "Take one off Meat"})
    client.force_login(User.objects.create_user("reader"))
    state, pencil = label_control(client, gang)
    assert pencil is None
    assert "Meat" in state.get_text()


def test_campaign_label_dialog_saves_and_redraws_all_affected_gang_facts(
    client, setup, campaign_label
):
    _, player, _, gang, _ = setup
    client.force_login(player)
    _, pencil = label_control(client, gang)
    url = pencil["href"]
    response = client.get(url, HTTP_HX_REQUEST="true")
    props = island_props(response.content, "choice-workflow")
    assert props["dialog"] is True
    assert props["action"] == url
    assert not BeautifulSoup(response.content, "html.parser").find("html")
    choice = props["offer"]["groups"][0]["options"][0]["key"]
    response = client.post(
        props["commandHref"],
        {**props["values"], "thing": "invalid"},
        HTTP_ACCEPT="application/json",
    )
    assert response.status_code == 422
    assert response.json()["errors"]["thing"]
    props = island_props(
        client.get(url, HTTP_HX_REQUEST="true").content, "choice-workflow"
    )
    response = client.post(url, {**props["values"], "thing": choice})
    assert response.status_code == 302
    assert response.url == reverse("n26-gang", args=[gang.pk]) + "#campaign"
    refreshed = client.get(response.url)
    soup = BeautifulSoup(refreshed.content, "html.parser")
    assert soup.find("html")
    assert soup.find(id="n26-gang-sheet")
    assert len(soup.find_all(id="n26-campaign-state-dialog-host")) == 1
    assert not soup.find(id="n26-campaign-state-dialog-host").get_text(strip=True)
    _, pencil = label_control(client, gang)
    response = client.get(pencil["href"], HTTP_HX_REQUEST="true")
    saved = island_props(response.content, "choice-workflow")
    assert saved["values"]["thing"] == choice
    assert next(
        option
        for group in saved["offer"]["groups"]
        for option in group["options"]
        if option["key"] == choice
    )["current"]
    client.force_login(User.objects.create_user("stranger"))
    assert client.get(url, HTTP_HX_REQUEST="true").status_code == 404
    assert client.post(url, {**props["values"], "thing": choice}).status_code == 404
    assert (
        client.post(
            props["commandHref"], {**props["values"], "thing": choice}
        ).status_code
        == 404
    )


def test_campaign_state_names_available_asset_types_even_without_holdings(
    client, setup
):
    from n26.tests.sandbox.actions import add_campaign_asset_type

    _, player, campaign, gang, _ = setup
    asset_type = add_campaign_asset_type(campaign, "Territory", plural="Territories")
    client.force_login(player)
    state, _ = label_control(client, gang)
    label = state.find("dt", string="Territories")
    assert label.find_next_sibling("dd").get_text(strip=True) == "None"
    assert not label.find_next_sibling("dd").find("a")
    groups = render_gang(gang).campaign.asset_groups
    assert any(group.label == asset_type.plural and not group.names for group in groups)


def test_a_counter_edit_reorders_its_campaign_table_and_keeps_no_grouping(
    client, setup, gang_type
):
    from n26.core.render import render_campaign

    arbitrator, player, campaign, gang, held = setup
    other = found_gang("Other gang", gang_type, owner=player)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.add_gang(other)
        op.set_gang_grouping(render_campaign(campaign).label_ids[0], {})
    other_held = Assignment.objects.get(
        gang_root=other, counter=held.counter, archived=False
    )
    assert client.post(address(other_held), {"change": 4}).status_code == 302
    back = reverse("n26-campaign", args=[campaign.pk]) + "?sort=-counter-0&group="
    before = client.get(back).context["sheet"]
    assert [line.gang_id for line in before.gangs] == [str(other.pk), str(gang.pk)]
    response = client.post(
        address(held),
        {"adjust": 1, "change": 15, "back": back},
        HTTP_HX_REQUEST="true",
        HTTP_HX_CURRENT_URL="http://testserver" + address(held) + "?back=campaign",
    )
    assert response.status_code == 200
    sheet = response.context["sheet"]
    assert [line.gang_id for line in sheet.gangs] == [str(gang.pk), str(other.pk)]
    assert sheet.table_sort == f"-counter:{held.counter_id}" and sheet.table_group == ""
    soup = BeautifulSoup(response.content, "html.parser")
    assert soup.find(id="n26-campaign-gangs")["hx-swap-oob"] == "true"
    assert not soup.find(id="n26-campaign-state-dialog-host").get_text(strip=True)
    assert response["HX-Replace-Url"] == back


def test_amount_preview_and_saved_value_respect_the_authored_minimum(client, setup):
    from n26.library.authoring import revise

    _, _, _, gang, held = setup
    revise(held.counter, minimum=1)
    page = client.get(address(held))
    assert page.context["counter_preview"]["minimum"] == 1
    assert page.context["counter_preview"]["recorded"] == 2
    assert client.post(address(held), {"adjust": 1, "change": -99}).status_code == 302
    assert (reading(gang).value, reading(gang).tallied) == (4, 1)


@pytest.mark.parametrize("missing", [True, False])
def test_first_adjustment_distinguishes_a_missing_balance_from_legacy_zero(
    client, setup, missing
):
    from n26.core.models import CounterValue
    from n26.library.authoring import revise

    _, _, _, gang, held = setup
    revise(held.counter, minimum=1)
    if missing:
        CounterValue.objects.filter(assignment=held).delete()
    else:
        CounterValue.objects.filter(assignment=held).update(value=0)
    page = client.get(address(held))
    assert page.context["counter_preview"]["recorded"] == (1 if missing else 0)
    assert client.post(address(held), {"adjust": 1, "change": 1}).status_code == 302
    assert CounterValue.objects.get(assignment=held).value == (2 if missing else 1)


@pytest.fixture
@library_setup
def multi_campaign_label(setup):
    from n26.library import authoring as a
    from n26.library.models import Slot

    campaign = setup[2]
    slot = Slot.objects.get(pack=campaign.pack, label="Allegiance")
    a.revise(slot, min_picks=0, max_picks=3)
    return slot


def test_multi_pick_campaign_commands_refresh_the_dialog_with_new_issued_keys(
    client, setup, multi_campaign_label, endpoint_result
):
    from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit

    from django.contrib.messages import get_messages

    from n26.core.models import ModelChoiceReceipt

    _, player, _, gang, _ = setup
    client.force_login(player)
    _, pencil = label_control(client, gang)
    props = island_props(
        client.get(pencil["href"], HTTP_HX_REQUEST="true").content, "choice-workflow"
    )
    assert props["dialog"] is True
    assert parse_qs(urlsplit(props["commandHref"]).query)["display"] == ["dialog"]
    options = [
        option["key"]
        for group in props["offer"]["groups"]
        for option in group["options"]
        if option["key"] != "none"
    ]
    issued = {props["values"]["request_key"]}
    for intent, picked, held in [
        ("choose", options[0], {options[0]}),
        ("choose", options[1], set(options)),
        ("remove", options[0], {options[1]}),
    ]:
        payload = {
            **props["values"],
            "act": intent,
            "thing": picked if intent == "choose" else "",
            "remove": picked if intent == "remove" else "",
        }
        response = client.post(props["commandHref"], payload)
        assert response.status_code == 200
        props = endpoint_result(response)["page"]
        assert props["dialog"] is True
        assert props["values"]["request_key"] not in issued
        issued.add(props["values"]["request_key"])
        assert props["values"]["thing"] == props["values"]["remove"] == ""
        assert {
            option["key"]
            for group in props["offer"]["groups"]
            for option in group["options"]
            if option["current"]
        } == held
        assert len(props["messages"]) == 1
    assert ModelChoiceReceipt.objects.filter(gang=gang).count() == 3
    assert not list(
        get_messages(client.get(reverse("n26-gang", args=[gang.pk])).wsgi_request)
    )
    # Presentation context is optional for retained clients and receipt replay.
    parts = urlsplit(props["commandHref"])
    query = parse_qs(parts.query)
    query.pop("display")
    legacy_endpoint = urlunsplit(parts._replace(query=urlencode(query, doseq=True)))
    replay = client.post(legacy_endpoint, payload)
    assert replay.status_code == 200
    assert "page" not in replay.json()
    assert ModelChoiceReceipt.objects.filter(gang=gang).count() == 3


@library_setup
def test_a_campaign_dialog_navigates_to_real_onward_questions(
    client, setup, multi_campaign_label
):
    from urllib.parse import urlsplit

    from n26.library import authoring as a
    from n26.library.models import Pickable

    kind = a.create_slot_type("Follow-up")
    pick = a.create_pickable("An answer", kind)
    slot = a.create_slot(
        "Follow-up",
        kind,
        a.create_picklist("Follow-ups", kind, members=[pick]),
        assigned_to="gang",
    )
    a.create_interstitial("Follow-up questions", slots=[slot])
    source = Pickable.objects.get(
        slot_type=multi_campaign_label.slot_type, name="Loyal"
    )
    a.modifier(
        "This answer adds a follow-up",
        a.targets_gang_alone(),
        a.ef_adds(slot),
        attach_to=source,
    )
    _, player, _, gang, _ = setup
    client.force_login(player)
    _, pencil = label_control(client, gang)
    props = island_props(
        client.get(pencil["href"], HTTP_HX_REQUEST="true").content, "choice-workflow"
    )
    response = client.post(
        props["commandHref"],
        {**props["values"], "act": "choose", "thing": f"library.pickable:{source.pk}"},
    )
    assert response.status_code == 200
    assert "page" not in response.json()
    assert urlsplit(response.json()["nextUrl"]).path == reverse(
        "n26-next", args=[gang.pk]
    )


@library_setup
def test_a_campaign_dialog_keeps_its_entered_roll_in_the_refreshed_display(
    client, setup, multi_campaign_label
):
    from n26.library import authoring as a

    table = multi_campaign_label.picklist
    a.revise(table, dice="d6", roll_selects="band")
    for index, member in enumerate(table.members.order_by("position")):
        a.revise(
            member, roll_low=1 if index == 0 else 4, roll_high=3 if index == 0 else 6
        )
    _, player, _, gang, _ = setup
    client.force_login(player)
    _, pencil = label_control(client, gang)
    page = island_props(
        client.get(pencil["href"], HTTP_HX_REQUEST="true").content, "choice-workflow"
    )
    response = client.post(
        page["commandHref"], {**page["values"], "act": "enter", "rolled": "4"}
    )
    assert response.status_code == 200
    refreshed = response.json()["page"]
    assert refreshed["dialog"] is True
    assert refreshed["roll"]["total"] == 4
    assert refreshed["values"]["roll"] == refreshed["roll"]["key"]
    assert refreshed["values"]["request_key"] != page["values"]["request_key"]
    assert (
        LedgerEvent.objects.filter(gang=gang, kind=LedgerEvent.Kind.ROLLED).count() == 1
    )


@library_setup
def test_more_campaign_label_options_do_not_add_queries_to_the_dialog_refresh(
    client, setup, multi_campaign_label
):
    from n26.library import authoring as a

    _, player, _, gang, _ = setup
    client.force_login(player)
    _, pencil = label_control(client, gang)
    page = island_props(
        client.get(pencil["href"], HTTP_HX_REQUEST="true").content, "choice-workflow"
    )
    picked = next(
        option["key"]
        for group in page["offer"]["groups"]
        for option in group["options"]
        if option["key"] != "none"
    )
    with CaptureQueriesContext(connection) as first:
        response = client.post(
            page["commandHref"], {**page["values"], "act": "choose", "thing": picked}
        )
    assert response.status_code == 200
    page = response.json()["page"]
    response = client.post(
        page["commandHref"], {**page["values"], "act": "remove", "remove": picked}
    )
    assert response.status_code == 200
    page = response.json()["page"]
    for number in range(12):
        option = a.create_pickable(
            f"Extra label result {number}",
            multi_campaign_label.slot_type,
            pack=multi_campaign_label.pack,
            staged=False,
        )
        a.add_picklist_member(
            multi_campaign_label.picklist,
            option,
            pack=multi_campaign_label.pack,
            staged=False,
        )
    with CaptureQueriesContext(connection) as larger:
        response = client.post(
            page["commandHref"], {**page["values"], "act": "choose", "thing": picked}
        )
    assert response.status_code == 200
    assert (
        sum(
            len(group["options"])
            for group in response.json()["page"]["offer"]["groups"]
        )
        == 14
    )
    assert len(larger) <= len(first)


def test_counter_adjustment_replays_once_and_refreshes_the_table(
    client, setup, endpoint_result
):
    from uuid import uuid4

    _, _, campaign, gang, held = setup
    back = reverse("n26-campaign", args=[campaign.pk]) + "?sort=-rating#gangs"
    options = {"HTTP_ACCEPT": "application/json"}
    page = client.get(address(held), {"back": back}, **options).json()["page"]
    data = {
        "adjust": "1",
        "change": "5",
        "request_key": page["requestKey"],
        "back": back,
        "table": "1",
    }
    for _ in range(2):
        result = endpoint_result(client.post(address(held), data, **options))
        assert result["value"] == 10
        assert result["notice"] == "Meat changed to 10."
        assert any(
            cell and cell["value"] == 10 and cell["name"] == "Meat"
            for cell in result["table"]["gangs"][0]["counters"]
        )
    assert events(held).count() == 1
    assert (
        client.post(address(held), {**data, "change": "4"}, **options).status_code
        == 409
    )
    endpoint_result(
        client.post(address(held), {**data, "request_key": str(uuid4())}, **options)
    )
    assert reading(gang).value == 15
    assert events(held).count() == 2


def test_create_counter_retries_and_reports_duplicate_names(
    client, setup, endpoint_result, task_queue
):
    from uuid import uuid4

    from gyrinx.site.models import Availability, FeatureFlag
    from n26.flags import BUILT_IN_PROPAGATION

    FeatureFlag.objects.create(
        slug=BUILT_IN_PROPAGATION,
        name="Built-in propagation",
        availability=Availability.EVERYONE,
    )
    _, _, campaign, gang, _ = setup
    url = reverse("n26-campaign-add-counter", args=[campaign.pk])
    data = {"name": "Fuel", "opening": "7", "request_key": str(uuid4())}
    with task_queue.capture():
        for _ in range(2):
            result = endpoint_result(
                client.post(url, data, HTTP_ACCEPT="application/json")
            )
            assert (
                result["nextUrl"]
                == reverse("n26-campaign", args=[campaign.pk]) + "#gangs"
            )
    task_queue.deliver_all()
    assert [
        line.value
        for line in render_gang(gang).campaign.counters
        if line.name == "Fuel"
    ] == [7]
    assert campaign.additions.built_in_members.filter(counter__name="Fuel").count() == 1
    refused = client.post(
        url, {**data, "request_key": str(uuid4())}, HTTP_ACCEPT="application/json"
    )
    assert (
        refused.status_code == 422 and "already" in refused.json()["errors"]["name"][0]
    )


def test_sheet_counter_steps_and_adjustments_share_receipts(
    client, setup, endpoint_result
):
    from uuid import uuid4

    _, player, _, gang, held = setup
    client.force_login(player)

    def part():
        sheet = client.get(reverse("n26-gang-sheet-data", args=[gang.pk])).json()
        return next(
            row["parts"][0]
            for row in sheet["campaign"]["rows"]
            if row["label"] == "Meat"
        )

    line = part()
    assert (line["value"], line["tallied"]) == (5, 2)
    before = events(held).count()
    for delta in (1, 1, -1, 5):
        data = {
            "request_key": str(uuid4()),
            "back": line["back"],
            "adjust": "1",
            "change": str(delta),
            "baseline": f"{line['value']}:{line['tallied']}",
        }
        for _ in range(2):
            saved = endpoint_result(
                client.post(line["href"], data, HTTP_ACCEPT="application/json")
            )
            assert saved["requestKey"] == data["request_key"]
            assert saved["value"] == line["value"] + delta
            assert saved["recorded"] == line["tallied"] + delta
            assert "table" not in saved
        line = part()
    assert (line["value"], line["tallied"]) == (11, 8)
    assert events(held).count() == before + 4
