"""Clickable holding details retain the campaign gate and action permissions."""

import json
from datetime import date
from importlib import import_module
from urllib.parse import parse_qs, urlsplit

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.models import Assignment, Battle, CampaignParticipant, LedgerEvent
from n26.core.operations import LibraryError, Refusal
from n26.library.authoring import (
    add_asset_type,
    attach_modifiers_to,
    create_asset,
    create_pickable,
    create_picklist,
    create_slot,
    create_slot_type,
    detach_modifier,
    ef_adds,
    ef_contributes_to_counter,
    modifier,
    set_base_income_modifier,
    targets_gang_alone,
)
from n26.library.income import ensure_income_counter, income_modifiers
from n26.library.models import AssetType
from n26.tests.fixtures import island_props
from n26.tests.sandbox.actions import found_campaign, found_gang

pytestmark = pytest.mark.django_db


@pytest.fixture
def setup(client, campaign_type, gang_type):
    arbitrator = User.objects.create_user("arbitrator")
    player = User.objects.create_user("player")
    kind = add_asset_type(
        campaign_type,
        "Territory",
        AssetType.Ownership.HOLDING,
        label_plural="Territories",
    )
    asset = create_asset("Old Ruins", kind, income=30)
    campaign = found_campaign("Dust Falls", campaign_type, owner=arbitrator)
    CampaignParticipant.objects.create(
        campaign=campaign, user=player, state=CampaignParticipant.State.ACCEPTED
    )
    one = found_gang("Rust Kings", gang_type, owner=player)
    two = found_gang("Ash Vipers", gang_type, owner=arbitrator)
    with campaign_operation(campaign, actor=arbitrator) as op:
        first = op.add_gang(one)
        second = op.add_gang(two)
        holding = op.add_asset(asset, name="Ruins by the sump")
        op.assign(holding, first)
    client.force_login(arbitrator)
    return arbitrator, player, campaign, holding, first, second


def address(campaign, holding):
    return reverse("n26-campaign-asset", args=[campaign.pk, holding.pk])


def test_details_show_the_holding_name_income_holder_and_creation_time_without_writes(
    client, setup
):
    _, _, campaign, holding, first, _ = setup
    before = LedgerEvent.objects.count()
    response = client.get(address(campaign, holding))
    assert response.status_code == 200
    assert response.context["details"].income == 30
    assert response.context["details"].holder == first.gang.name
    page = island_props(response.content, "campaign-asset")
    assert page["title"] == "Ruins by the sump"
    assert page["details"]["catalogue"] == "Old Ruins"
    assert page["details"]["holder"] == first.gang.name
    assert page["details"]["income"]["value"] == 30
    assert page["details"]["created"]
    assert page["editor"] is None
    assert page["boons"] == []
    assert page["history"][0]["text"].endswith("went to Rust Kings")
    assert "Boons" not in BeautifulSoup(response.content, "html.parser").get_text()
    assert LedgerEvent.objects.count() == before
    assert client.post(address(campaign, holding)).status_code == 405


def test_asset_row_and_holding_log_link_to_the_exact_holding(client, setup):
    _, _, campaign, holding, _, _ = setup
    soup = BeautifulSoup(
        client.get(reverse("n26-campaign", args=[campaign.pk])).content, "html.parser"
    )
    links = soup.find_all("a", href=address(campaign, holding))
    assert links
    assert all("Ruins by the sump" in link.get_text() for link in links)
    table = island_props(str(soup), "campaign-assets")
    entry = next(entry for entry in table["entries"] if entry["id"] == str(holding.pk))
    assert entry["href"] == address(campaign, holding)
    assert entry["name"] == "Ruins by the sump"
    assert table["label"] == "Territory"


@pytest.mark.parametrize(
    "person,labels",
    [
        ("arbitrator", {"Edit", "Transfer", "Unassign"}),
        ("player", {"Hand over", "Unassign"}),
        ("reader", set()),
    ],
)
def test_held_actions_follow_existing_owner_and_arbitrator_permissions(
    client, setup, person, labels
):
    arbitrator, player, campaign, holding, _, _ = setup
    viewer = (
        arbitrator
        if person == "arbitrator"
        else player
        if person == "player"
        else User.objects.create_user("reader")
    )
    client.force_login(viewer)
    response = client.get(address(campaign, holding))
    assert {action.label for action in response.context["actions"]} == labels
    page = island_props(response.content, "campaign-asset")
    assert {action["label"] for action in page["actions"]} == labels
    for action in page["actions"]:
        assert action["dialog"] is True
        assert "from=detail" in action["href"]


@pytest.mark.parametrize("person", ["arbitrator", "player", "reader"])
@pytest.mark.parametrize("held", [True, False])
def test_asset_dropdown_keeps_permission_gated_links_and_dialog_fetches(
    client, setup, person, held
):
    arbitrator, player, campaign, holding, _, _ = setup
    if not held:
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.unassign(holding)
    viewer = {"arbitrator": arbitrator, "player": player}.get(person)
    client.force_login(viewer or User.objects.create_user("reader"))
    soup = BeautifulSoup(
        client.get(reverse("n26-campaign", args=[campaign.pk])).content,
        "html.parser",
    )
    props = island_props(str(soup), "campaign-assets")
    entry = next(entry for entry in props["entries"] if entry["id"] == str(holding.pk))
    labels = (
        {"Edit", "Transfer", "Unassign"}
        if held and person == "arbitrator"
        else {"Hand over", "Unassign"}
        if held and person == "player"
        else {"Edit", "Assign", "Remove"}
        if not held and person == "arbitrator"
        else set()
    )
    assert {action["label"] for action in entry["actions"]} == labels
    for action in entry["actions"]:
        assert str(campaign.pk) in action["href"]
        assert str(holding.pk) in action["href"]
        assert action["dialog"] is True


def test_unclaimed_asset_offers_assign_remove_only_to_arbitrator(client, setup):
    arbitrator, player, campaign, holding, _, _ = setup
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.unassign(holding)
    response = client.get(address(campaign, holding))
    assert response.context["details"].holder == ""
    assert {action.label for action in response.context["actions"]} == {
        "Edit",
        "Assign",
        "Remove",
    }
    page = island_props(response.content, "campaign-asset")
    assert page["details"]["holder"] == ""
    assert {action["label"]: action["dialog"] for action in page["actions"]} == {
        "Edit": True,
        "Assign": True,
        "Remove": True,
    }
    client.force_login(player)
    assert client.get(address(campaign, holding)).context["actions"] == []


def test_ownership_history_folds_a_transfer_once_and_keeps_same_named_holdings_separate(
    client, setup
):
    arbitrator, _, campaign, holding, first, second = setup
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, second)
        other = op.add_asset(holding.asset, name=holding.name)
        op.assign(other, first)
        op.unassign(holding)
    response = client.get(address(campaign, holding))
    history = [
        "".join(span.text for span in act.spans) for act in response.context["history"]
    ]
    assert history == [
        "Ash Vipers lost Ruins by the sump",
        "Ruins by the sump went from Rust Kings to Ash Vipers",
        "Ruins by the sump went to Rust Kings",
    ]


def stake_battle(campaign, holding, first, second, number, *, transfer=False):
    with campaign_operation(campaign, actor=campaign.owner) as op:
        battle = op.record_battle(
            date.today(),
            gangs=[first.gang, second.gang],
            scenario=f"Sump duel {number}",
        )
        return op.edit_battle(
            battle,
            date=battle.date,
            scenario=battle.scenario,
            gangs=[first.gang, second.gang],
            result=Battle.Result.WINNERS if transfer else Battle.Result.DRAW,
            winners=[second.gang] if transfer else [],
            revision=battle.revision,
            stake=holding,
            stake_awarded_to=second.gang if transfer else None,
        )


def test_staked_battles_show_results_and_recorded_transfer_without_moving_again(
    client, setup
):
    _, _, campaign, holding, first, second = setup
    battle = stake_battle(campaign, holding, first, second, 1, transfer=True)
    before = LedgerEvent.objects.count()
    response = client.get(address(campaign, holding))
    row = response.context["battles"][0]
    assert row.href == reverse("n26-battle", args=[campaign.pk, battle.pk])
    assert row.outcome == "Winners: Ash Vipers"
    assert row.transferred_to == "Ash Vipers"
    assert response.context["details"].holder == "Ash Vipers"
    assert LedgerEvent.objects.count() == before


def test_bad_keys_other_campaigns_and_visitors_do_not_expose_details(
    client, setup, campaign_type
):
    arbitrator, _, campaign, holding, _, _ = setup
    other = found_campaign("Other campaign", campaign_type, owner=arbitrator)
    assert client.get(address(other, holding)).status_code == 404
    assert (
        client.get(
            reverse("n26-campaign-asset", args=[campaign.pk, "bad-key"])
        ).status_code
        == 404
    )
    client.logout()
    assert client.get(address(campaign, holding)).status_code == 302


def test_more_battles_and_ownership_changes_do_not_add_queries(client, setup):
    arbitrator, _, campaign, holding, first, second = setup
    path = address(campaign, holding)
    stake_battle(campaign, holding, first, second, 0)
    client.get(path)
    with CaptureQueriesContext(connection) as few:
        assert client.get(path).status_code == 200
    for number in range(1, 9):
        with campaign_operation(campaign, actor=arbitrator) as op:
            holding.refresh_from_db()
            op.transfer(holding, second if holding.holder_id == first.pk else first)
        stake_battle(campaign, holding, first, second, number)
    with CaptureQueriesContext(connection) as many:
        response = client.get(path)
    assert len(response.context["battles"]) == 9
    assert len(many) <= len(few)


def test_holding_choices_use_the_same_queries_as_more_choices_are_authored(
    client, setup
):
    _, player, campaign, holding, first, _ = setup
    client.force_login(player)
    kind = create_slot_type("Territory benefit")
    pick = create_pickable("Local reputation", kind)

    def add_choice(number):
        picklist = create_picklist(f"Territory benefits {number}", kind, members=[pick])
        slot = create_slot(
            f"Territory benefit {number}", kind, picklist, assigned_to="gang"
        )
        modifier(
            f"Territory benefit {number}",
            targets_gang_alone(),
            ef_adds(slot),
            attach_to=holding.asset,
        )

    path = address(campaign, holding)
    add_choice(0)
    # Both samples contain stored picks, so only their number grows.
    with campaign_operation(campaign, actor=player) as op:
        op.assign(op.add_asset(holding.asset), first)
    assert client.get(path).status_code == 200
    with CaptureQueriesContext(connection) as few:
        response = client.get(path)
    with CaptureQueriesContext(connection) as few_json:
        first_read = client.get(path, HTTP_ACCEPT="application/json").json()
    assert len(first_read["editor"]["groups"]) == 1
    assert len(response.context["choices"]) == 1
    for number in range(1, 9):
        add_choice(number)
        with campaign_operation(campaign, actor=player) as op:
            op.assign(op.add_asset(holding.asset), first)
    with CaptureQueriesContext(connection) as many:
        response = client.get(path)
    choices = response.context["choices"]
    assert len(choices) == 9
    assert all(choice.holding_name == "Ruins by the sump" for choice in choices)
    assert all("/choose/holding:" in choice.href for choice in choices)
    assert len(many) <= len(few)
    with CaptureQueriesContext(connection) as many_json:
        latest = client.get(path, HTTP_ACCEPT="application/json").json()
    assert len(latest["editor"]["groups"]) == 9
    assert len(many_json) <= len(few_json)


def test_unheld_income_modifiers_do_not_add_queries(client, setup):
    arbitrator, _, campaign, holding, _, _ = setup
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.unassign(holding)
    path = address(campaign, holding)
    client.get(path)
    with CaptureQueriesContext(connection) as few:
        response = client.get(path)
    assert response.context["details"].income == 30
    income = ensure_income_counter()
    for number in range(8):
        modifier(
            f"Extra catalogue income {number}",
            targets_gang_alone(),
            ef_contributes_to_counter(income, 1),
            attach_to=holding.asset,
        )
    with CaptureQueriesContext(connection) as many:
        response = client.get(path)
    assert response.context["details"].income == 38
    assert response.context["choices"] == []
    assert len(many) <= len(few)


def test_ownership_history_pages_complete_transfers_instead_of_individual_ledger_records(
    client, setup
):
    arbitrator, _, campaign, holding, first, second = setup
    for _number in range(50):
        with campaign_operation(campaign, actor=arbitrator) as op:
            holding.refresh_from_db()
            op.transfer(holding, second if holding.holder_id == first.pk else first)
    page_one = client.get(address(campaign, holding))
    assert page_one.context["total"] == 51
    assert len(page_one.context["history"]) == 50
    page_two = client.get(address(campaign, holding), {"page": 2})
    assert len(page_two.context["history"]) == 1
    assert "went to Rust Kings" in page_two.content.decode()


def test_static_asset_creation_and_roll_routes_remain_reachable():
    from django.urls import resolve

    assert (
        resolve("/n26/campaigns/example/assets/new/").url_name
        == "n26-campaign-new-asset"
    )
    assert (
        resolve("/n26/campaigns/example/assets/roll/").url_name
        == "n26-campaign-roll-asset"
    )


@pytest.mark.parametrize("actor", ["arbitrator", "player"])
def test_transferring_from_a_holding_detail_keeps_the_page_and_updates_its_actions(
    client, setup, actor
):
    arbitrator, player, campaign, holding, first, second = setup
    client.force_login(arbitrator if actor == "arbitrator" else player)
    url = (
        reverse("n26-campaign-asset-transfer", args=[campaign.pk, holding.pk])
        + "?from=detail"
    )
    response = client.get(url, HTTP_HX_REQUEST="true")
    soup = BeautifulSoup(response.content, "html.parser")
    dialog = soup.find(id="n26-asset-dialog")
    assert dialog.find("form")["hx-post"] == url
    props = island_props(response.content, "asset-gang")
    assert props["presentation"] == "dialog"
    assert props["heldBy"] == first.gang.name
    values = {gang["value"] for gang in props["gangs"]}
    assert str(second.pk) in values
    assert str(first.pk) not in values
    assert second.gang.owner.username in props["gangs"][0]["description"]
    response = client.post(url, {}, HTTP_HX_REQUEST="true")
    assert response.context["form"].errors["membership"]
    holding.refresh_from_db()
    assert holding.holder_id == first.pk
    response = client.post(url, {"membership": second.pk}, HTTP_HX_REQUEST="true")
    soup = BeautifulSoup(response.content, "html.parser")
    assert not soup.find("html")
    assert soup.find(id="n26-campaign-asset-detail")["hx-swap-oob"] == "true"
    assert response["HX-Replace-Url"] == address(campaign, holding)
    assert not soup.find(id="n26-asset-dialog-host").get_text(strip=True)
    holding.refresh_from_db()
    assert holding.holder_id == second.pk
    assert response.context["details"].holder == second.gang.name
    assert bool(response.context["actions"]) == (actor == "arbitrator")


def test_the_holding_detail_opens_assignment_and_unassignment_dialogs(client, setup):
    _, _, campaign, holding, _, second = setup
    kind = create_slot_type("Workshop boon")
    pick = create_pickable(
        "Extra income",
        kind,
        effects=[
            (
                targets_gang_alone(),
                ef_contributes_to_counter(ensure_income_counter(), 5),
            )
        ],
    )
    picklist = create_picklist("Workshop boons", kind, members=[pick])
    slot = create_slot("Workshop boon", kind, picklist, assigned_to="gang")
    modifier(
        "Workshop boon", targets_gang_alone(), ef_adds(slot), attach_to=holding.asset
    )
    soup = BeautifulSoup(client.get(address(campaign, holding)).content, "html.parser")
    assert soup.find(id="n26-asset-dialog-host")
    page = island_props(str(soup), "campaign-asset")
    dialogs = [action for action in page["actions"] if action["dialog"]]
    assert dialogs
    assert all("from=detail" in action["href"] for action in dialogs)
    url = (
        reverse("n26-campaign-asset-unassign", args=[campaign.pk, holding.pk])
        + "?from=detail"
    )
    response = client.post(url, HTTP_HX_REQUEST="true")
    assert response.context["details"].holder == ""
    assert response.context["details"].income == 30
    url = (
        reverse("n26-campaign-asset-assign", args=[campaign.pk, holding.pk])
        + "?from=detail"
    )
    response = client.get(url, HTTP_HX_REQUEST="true")
    assert response.context["back"] == address(campaign, holding)
    response = client.post(url, {"membership": second.pk}, HTTP_HX_REQUEST="true")
    assert response.context["details"].holder == second.gang.name
    assert response.context["details"].income == 35
    assert response["HX-Replace-Url"] == address(campaign, holding)

    choice = response.context["choices"][0]
    assert choice.chosen == "Extra income"
    assert choice.back == address(campaign, holding)
    assert parse_qs(urlsplit(choice.href).query)["return"] == [
        address(campaign, holding)
    ]
    editor = island_props(response.content, "campaign-asset")["editor"]
    assert editor == response.context["boon_editor"]
    assert editor["groups"][0]["options"][0]["label"] == "Extra income"


def test_gang_groups_each_holding_choice_under_boons_after_other_assets(client, setup):
    _, player, campaign, holding, first, _ = setup
    kind = create_slot_type("Workshop boon")
    pick = create_pickable("Local reputation", kind)
    picklist = create_picklist("Workshop boons", kind, members=[pick])
    for label in ("Workshop boon", "Workshop equipment"):
        slot = create_slot(label, kind, picklist, assigned_to="gang")
        modifier(label, targets_gang_alone(), ef_adds(slot), attach_to=holding.asset)
    client.force_login(player)
    page = client.get(reverse("n26-gang", args=[first.gang.pk]))
    assert page.status_code == 200
    soup = BeautifulSoup(page.content, "html.parser")
    card = soup.find(id="n26-campaign-state")
    heading = card.find("h3", string="Boons")
    section = heading.find_parent("section")
    lines = section.find("dl").find_all("div", recursive=False)
    assert len(lines) == 2
    assert all("Ruins by the sump" in line.dt.get_text() for line in lines)
    assert {line.dt.span.get_text(strip=True) for line in lines} == {
        "Workshop boon",
        "Workshop equipment",
    }
    controls = [line.dd.find("a") for line in lines]
    assert {control["aria-label"] for control in controls} == {
        "Edit Workshop boon for Ruins by the sump",
        "Edit Workshop equipment for Ruins by the sump",
    }
    assert all("text-xs" in control.get("class", []) for control in controls)
    assert all("text-base" not in control.get("class", []) for control in controls)
    assert len({control["href"] for control in controls}) == 2
    assert card.get_text().index("Territories") < card.get_text().index("Boons")
    assert all("/choose/holding:" in control["href"] for control in controls)

    client.force_login(User.objects.create_user("boon-reader"))
    soup = BeautifulSoup(
        client.get(reverse("n26-gang", args=[first.gang.pk])).content,
        "html.parser",
    )
    readonly = soup.find(id="n26-campaign-boons-heading").find_parent("section")
    assert readonly.find("a") is None
    assert readonly.find("form") is None


def test_more_distinct_selectable_holdings_do_not_add_roster_or_campaign_page_queries(
    client, setup
):
    """Repeated asset Boons and named Income explanations use one loaded graph."""
    from n26.core.operations import operation

    arbitrator, player, campaign, holding, first, _ = setup
    income = ensure_income_counter()
    if not Assignment.objects.filter(
        gang_root=first.gang, counter=income, archived=False
    ).exists():
        with operation(first.gang, actor=player) as op:
            op.assign(income, gang=first.gang, caused_by=first.type_carrier)

    def add_selectable(number):
        name = f"Selectable territory {number}"
        asset = create_asset(name, holding.asset.asset_type, income=15)
        baseline = income_modifiers(asset)[0]
        kind = create_slot_type(f"{name} boon")
        income_pick = create_pickable("Income", kind, qualifier=name)
        alternative = create_pickable("Manual provision", kind, qualifier=name)
        attach_modifiers_to(income_pick, [baseline])
        detach_modifier(asset, baseline)
        picklist = create_picklist(f"{name} boons", kind, [income_pick, alternative])
        slot = create_slot("Boon", kind, picklist, assigned_to="gang", qualifier=name)
        modifier(
            f"{name} offers boon", targets_gang_alone(), ef_adds(slot), attach_to=asset
        )
        modifier(
            f"{name} extra income",
            targets_gang_alone(),
            ef_contributes_to_counter(income, 2),
            attach_to=asset,
        )
        set_base_income_modifier(asset, baseline)
        with campaign_operation(campaign, actor=arbitrator) as op:
            op.assign(op.add_asset(asset), first)

    def page_queries(path):
        # Warm both shapes after each mutation, including the fresh request's
        # permission and feature caches, before comparing repeated reads.
        assert client.get(path).status_code == 200
        with CaptureQueriesContext(connection) as captured:
            response = client.get(path)
        assert response.status_code == 200
        return len(captured), response

    client.force_login(player)
    paths = [
        reverse("n26-gang", args=[first.gang.pk]),
        reverse("n26-campaign", args=[campaign.pk]),
    ]
    add_selectable(0)
    few = {path: page_queries(path)[0] for path in paths}
    for number in range(1, 8):
        add_selectable(number)
    for path in paths:
        many, response = page_queries(path)
        assert many <= few[path], (
            f"{path}: {few[path]} queries with 1 selectable holding, {many} with 8"
        )
        soup = BeautifulSoup(response.content, "html.parser")
        if path == paths[0]:
            section = soup.find(id="n26-campaign-boons-heading").find_parent("section")
            rows = section.find("dl").find_all("div", recursive=False)
            assert len(rows) == 8
            assert all("Selectable territory" in row.dt.get_text() for row in rows)
            assert all("+2¢" in row.dd.get_text() for row in rows)
        else:
            entries = [
                entry
                for table in response.context["sheet"].assets
                for entry in table.entries
                if entry.name.startswith("Selectable territory")
            ]
            assert len(entries) == 8
            assert all(entry.income == 17 for entry in entries)
            assert all(entry.boon == "Income" for entry in entries)
        if path == paths[0]:
            props = island_props(response.content, "gang-sheet")
            incomes = [
                part["income"]
                for row in props["campaign"]["rows"]
                for part in row["parts"]
                if part["kind"] == "counter" and part["income"]
            ]
            assert any(income["sources"] for income in incomes)
        else:
            props = island_props(response.content, "campaign-assets")
            assert all(entry["income"]["value"] >= 0 for entry in props["entries"])
            assert any(entry["income"]["sources"] for entry in props["entries"])


@pytest.mark.parametrize("person", ["arbitrator", "player", "reader"])
def test_campaign_shows_each_holdings_current_boon_to_every_viewer(
    client, setup, person
):
    from n26.core.operations import operation

    arbitrator, player, campaign, holding, first, second = setup
    kind = create_slot_type("Shared territory boon")
    income = create_pickable("Income", kind)
    supplies = create_pickable("Respirators", kind)
    picklist = create_picklist("Shared territory boons", kind, [income, supplies])
    slot = create_slot("Boon", kind, picklist, assigned_to="gang")
    grant = modifier(
        "Shared territory boon",
        targets_gang_alone(),
        ef_adds(slot),
        attach_to=holding.asset,
    )
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.unassign(holding)
        op.assign(holding, first)
        other = op.add_asset(holding.asset, name="Second ruins")
        op.assign(other, second)
    holding.refresh_from_db()
    viewer = {"arbitrator": arbitrator, "player": player}.get(person)
    client.force_login(viewer or User.objects.create_user("shared-boon-reader"))

    def selected():
        before = LedgerEvent.objects.count()
        response = client.get(reverse("n26-campaign", args=[campaign.pk]))
        assert response.status_code == 200
        assert LedgerEvent.objects.count() == before
        entries = {
            entry.campaign_asset_id: entry
            for table in response.context["sheet"].assets
            for entry in table.entries
        }
        soup = BeautifulSoup(response.content, "html.parser")
        props = island_props(response.content, "campaign-assets")
        rendered = {entry["id"]: entry for entry in props["entries"]}
        for entry in entries.values():
            assert rendered[entry.campaign_asset_id]["boon"] == entry.boon
        assert "Apply boons" not in soup.get_text()
        return entries

    assert selected()[str(holding.pk)].boon == "Income"
    with campaign_operation(campaign, actor=player):
        with operation(first.gang, actor=player) as op:
            previous = Assignment.objects.get(
                chosen_for_holding=holding,
                chosen_for_slot=slot,
                archived=False,
                chosen_for_holding_revision=holding.ownership_revision,
            )
            op.remove(previous)
            op.choose(holding, supplies, slot=slot)
    entries = selected()
    assert entries[str(holding.pk)].boon == "Respirators"
    assert entries[str(other.pk)].boon == "Income"

    # A hidden offer still leaves the selected fact on the holder's graph.
    detach_modifier(holding.asset, grant)
    assert selected()[str(holding.pk)].boon == "Respirators"
    attach_modifiers_to(holding.asset, [grant])
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, second)
    assert selected()[str(holding.pk)].boon == "Income"
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.unassign(holding)
    assert selected()[str(holding.pk)].boon == ""


@pytest.fixture
def inline_boons(client, setup):
    arbitrator, player, campaign, holding, first, second = setup
    income = ensure_income_counter()
    for label, amounts in (("Production", (1, 5)), ("Support", (2, 10))):
        kind = create_slot_type(f"Inline {label}")
        picks = [
            create_pickable(
                name,
                kind,
                qualifier=label,
                summary=f"{name} {label.lower()} policy.",
                effects=[
                    (targets_gang_alone(), ef_contributes_to_counter(income, amount))
                ],
            )
            for name, amount in zip(("First", "Second"), amounts, strict=True)
        ]
        picklist = create_picklist(f"Inline {label} options", kind, picks)
        slot = create_slot(label, kind, picklist, assigned_to="gang")
        modifier(
            f"Inline {label}",
            targets_gang_alone(),
            ef_adds(slot),
            attach_to=holding.asset,
        )
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.unassign(holding)
        op.assign(holding, first)
        other = op.add_asset(holding.asset, name="Independent ruins")
        op.assign(other, second)
    holding.refresh_from_db()
    client.force_login(player)
    return (*setup, other)


def editor_payload(client, campaign, holding):
    response = client.get(address(campaign, holding))
    assert response.status_code == 200
    editor = island_props(response.content, "campaign-asset")["editor"]
    assert editor == response.context["boon_editor"]
    return editor


def live_boons(editor, indices=(0, 1)):
    return {
        **changed_boons(editor, indices),
        "request_key": editor["requestKey"],
        "recovery_key": editor["recoveryKey"],
    }


def test_retrying_a_boon_save_confirms_once_and_returns_the_current_choices(
    client, inline_boons
):
    from n26.core.models import ModelChoiceReceipt
    from n26.core.reconcile import assert_reconciled

    _, player, campaign, holding, first, _, _ = inline_boons
    before = editor_payload(client, campaign, holding)
    url = before["saveUrl"]
    data = live_boons(before)
    saved = client.post(url, data).json()
    assert saved["requestKey"] == data["request_key"]
    assert saved["recoveryKey"] == before["recoveryKey"]
    assert not saved["replayed"]
    assert saved["details"]["income"]["value"] == 45
    assert saved["editor"]["revision"] != before["revision"]
    assert saved["editor"]["requestKey"] != before["requestKey"]
    current = client.post(url, live_boons(saved["editor"], (1,))).json()
    count = LedgerEvent.objects.count()
    recalled = client.post(url, data).json()
    assert recalled["requestKey"] == before["requestKey"] and recalled["replayed"]
    assert recalled["editor"]["revision"] == current["editor"]["revision"]
    assert recalled["details"]["income"]["value"] == 37
    assert recalled["editor"]["requestKey"] != current["editor"]["requestKey"]
    conflict = client.post(url, live_boons(before, (1,)))
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "revision_conflict"
    assert conflict.json()["requestKey"] == before["requestKey"]
    # A competing tab has its own key but the same stale quote.
    competing = client.post(
        url, {**data, "request_key": recalled["editor"]["requestKey"]}
    )
    assert competing.status_code == 409
    assert "Load the latest choices" in competing.json()["error"]
    assert LedgerEvent.objects.count() == count
    assert ModelChoiceReceipt.objects.filter(gang=first.gang, actor=player).count() == 2
    first.gang.refresh_from_db()
    assert_reconciled(first.gang)


def test_boon_receipts_are_scoped_to_the_holder_and_ownership_period(
    client, inline_boons
):
    from n26.core.models import ModelChoiceReceipt

    arbitrator, player, campaign, holding, first, second, _ = inline_boons
    current = editor_payload(client, campaign, holding)
    url = current["saveUrl"]
    data = live_boons(current)
    for invalid in (
        {"request_key": ""},
        {"snapshot": [data["snapshot"], data["snapshot"]]},
        {"roll": "10"},
    ):
        assert client.post(url, {**data, **invalid}).status_code == 409
    assert client.post(url, {**data, "recovery_key": "another"}).status_code == 404
    assert not ModelChoiceReceipt.objects.exists()
    assert client.post(url, data).status_code == 200
    client.logout()
    assert client.post(url, data, HTTP_ACCEPT="application/json").status_code == 401
    client.force_login(arbitrator)
    assert client.post(url, data).status_code == 404
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, second)
    assert client.post(url, data).status_code == 404
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, first)
    client.force_login(player)
    count = LedgerEvent.objects.count()
    assert client.post(url, data).status_code == 404
    latest = editor_payload(client, campaign, holding)
    assert latest["details"]["income"]["value"] == 33
    assert (
        client.post(url, {**data, "recovery_key": latest["recoveryKey"]}).status_code
        == 409
    )
    assert LedgerEvent.objects.count() == count
    assert ModelChoiceReceipt.objects.filter(gang=first.gang).count() == 1


def test_boon_receipt_survives_the_last_inline_group_moving_to_the_picker(
    client, inline_boons
):
    from n26.library.models import Slot

    _, _, campaign, holding, *_ = inline_boons
    before = editor_payload(client, campaign, holding)
    command = live_boons(before)
    assert client.post(before["saveUrl"], command).status_code == 200
    events = LedgerEvent.objects.count()
    for slot in Slot.objects.filter(name__in=["Production", "Support"]):
        slot.max_picks = 2
        slot.save(update_fields=["max_picks"])
    latest = client.get(
        address(campaign, holding), HTTP_ACCEPT="application/json"
    ).json()
    context = latest["choiceContext"]
    assert latest["editor"] is None
    assert context["recoveryKey"] == before["recoveryKey"]
    saved = client.post(context["saveUrl"], command).json()
    assert saved["replayed"] and saved["editor"] is None
    assert saved["boons"] == latest["boons"]
    assert LedgerEvent.objects.count() == events


def test_a_confirmed_boon_save_survives_an_expired_quote(
    client, inline_boons, monkeypatch
):
    from time import time

    _, _, campaign, holding, *_ = inline_boons
    page = editor_payload(client, campaign, holding)
    url = page["saveUrl"]
    data = live_boons(page)
    saved = client.post(url, data).json()["editor"]
    count = LedgerEvent.objects.count()
    now = time()
    monkeypatch.setattr("django.core.signing.time.time", lambda: now + 1801)
    assert client.post(url, live_boons(saved)).status_code == 409
    assert client.post(url, data).json()["replayed"]
    assert LedgerEvent.objects.count() == count


def test_boon_field_errors_cover_each_invalid_group_without_a_partial_save(
    client, inline_boons
):
    from n26.core.models import ModelChoiceReceipt

    _, _, campaign, holding, *_ = inline_boons
    page = editor_payload(client, campaign, holding)
    data = live_boons(page)
    one, two = ["choice_" + group["key"] for group in page["groups"]]
    count = LedgerEvent.objects.count()
    invalid = client.post(
        page["saveUrl"], {**data, one: "invalid", two: [data[two], data[two]]}
    )
    assert invalid.status_code == 422
    assert set(invalid.json()["errors"]) == {one, two}
    assert invalid.json()["requestKey"] == page["requestKey"]
    assert LedgerEvent.objects.count() == count
    assert not ModelChoiceReceipt.objects.exists()
    fixed = client.post(page["saveUrl"], data)
    assert fixed.status_code == 200
    assert fixed.json()["details"]["income"]["value"] == 45


@pytest.mark.django_db(transaction=True)
def test_concurrent_deliveries_of_one_boon_save_share_one_receipt(client, inline_boons):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections
    from django.test import Client

    from n26.core.models import ModelChoiceReceipt

    _, player, campaign, holding, first, *_ = inline_boons
    page = editor_payload(client, campaign, holding)
    data = live_boons(page)

    def save():
        close_old_connections()
        try:
            connection_client = Client()
            connection_client.force_login(User.objects.get(pk=player.pk))
            result = connection_client.post(page["saveUrl"], data)
            assert result.status_code == 200
            return result.json()["replayed"]
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: save(), range(2))) == [False, True]
    assert ModelChoiceReceipt.objects.filter(gang=first.gang).count() == 1
    assert editor_payload(client, campaign, holding)["details"]["income"]["value"] == 45


def changed_boons(editor, indices=(0, 1)):
    payload = {"snapshot": editor["snapshot"]}
    for index in indices:
        group = editor["groups"][index]
        payload["choice_" + group["key"]] = next(
            option["value"]
            for option in group["options"]
            if option["value"] != group["selected"] and not option["disabled"]
        )
    return payload


def test_optional_boon_displays_no_income_for_none(client, inline_boons):
    from n26.library.models import Slot

    _, _, campaign, holding, *_ = inline_boons
    Slot.objects.filter(name="Production").update(min_picks=0)
    editor = editor_payload(client, campaign, holding)
    options = next(
        group["options"] for group in editor["groups"] if group["label"] == "Production"
    )
    assert (
        next(option["description"] for option in options if option["label"] == "None")
        == "Income 0¢"
    )


def test_inline_boons_save_multiple_choices_together_and_keep_other_copies_independent(
    client, inline_boons, endpoint_result
):
    _, player, campaign, holding, _, _, other = inline_boons
    editor = editor_payload(client, campaign, holding)
    assert (
        editor["recoveryKey"]
        == f"territory-boons:{player.pk}:{holding.pk}:{holding.ownership_revision}"
    )
    assert editor["effects"] == []
    assert [group["label"] for group in editor["groups"]] == ["Production", "Support"]
    assert [
        [option["description"].split(" · ")[-1] for option in group["options"]]
        for group in editor["groups"]
    ] == [["Income +1¢", "Income +5¢"], ["Income +2¢", "Income +10¢"]]
    before = LedgerEvent.objects.count()
    assert client.get(editor["saveUrl"]).status_code == 405
    assert LedgerEvent.objects.count() == before
    payload = changed_boons(editor)
    result = client.post(editor["saveUrl"], payload)
    assert result.status_code == 200
    assert (
        result.json()["redirectUrl"]
        == address(campaign, holding) + "#n26-territory-boons"
    )
    saved = endpoint_result(result)["editor"]
    assert saved["details"]["income"]["value"] == 45
    after = editor_payload(client, campaign, holding)
    assert [group["selected"] for group in after["groups"]] == [
        payload["choice_" + group["key"]] for group in editor["groups"]
    ]
    assert client.get(address(campaign, holding)).context["details"].income == 45
    assert client.get(address(campaign, other)).context["details"].income == 33
    assert LedgerEvent.objects.count() > before
    repeated = client.post(editor["saveUrl"], payload)
    assert repeated.status_code == 409
    assert "Load the latest choices" in repeated.json()["error"]

    again = endpoint_result(client.post(editor["saveUrl"], live_boons(saved)))
    assert again["requestKey"] == saved["requestKey"] and not again["replayed"]
    assert again["editor"]["details"]["income"]["value"] == 33
    current = client.get(
        address(campaign, holding), HTTP_ACCEPT="application/json"
    ).json()["editor"]
    assert current["groups"] == again["editor"]["groups"]


def test_editing_base_income_keeps_boons_and_other_holdings(client, inline_boons):
    arbitrator, _, campaign, holding, _, _, other = inline_boons
    before = editor_payload(client, campaign, holding)
    client.force_login(arbitrator)
    edit_url = reverse("n26-campaign-asset-edit", args=[campaign.pk, holding.pk])
    page = BeautifulSoup(client.get(edit_url).content, "html.parser")
    host = page.select_one('[data-react-name="edit-holding"]')
    assert host is not None, "The Edit holding React mount is missing"
    form = json.loads(page.find(id=host["data-react-props"]).string)
    response = client.post(
        edit_url,
        {"name": "Sump ruins", "income": "80", "snapshot": form["values"]["snapshot"]},
    )
    assert response.status_code == 302
    assert client.get(address(campaign, holding)).context["details"].income == 83
    assert client.get(address(campaign, other)).context["details"].income == 33
    client.force_login(inline_boons[1])
    after = editor_payload(client, campaign, holding)
    assert [group["selected"] for group in after["groups"]] == [
        group["selected"] for group in before["groups"]
    ]


def test_boon_refusals_return_only_the_public_message(
    client, inline_boons, monkeypatch
):
    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    public = "The boon choices changed. Reload this page before saving."
    secret = "SELECT secret FROM private_boon_table"

    class DiagnosticRefusal(Refusal):
        def __str__(self):
            return secret

    def refuse(*args, **kwargs):
        try:
            raise RuntimeError(secret)
        except RuntimeError as cause:
            raise DiagnosticRefusal(public) from cause

    monkeypatch.setattr(import_module("n26.core.views.choose"), "_write_pick", refuse)
    before = LedgerEvent.objects.count()
    response = client.post(editor["saveUrl"], changed_boons(editor))
    assert response.status_code == 409
    assert response.json() == {"error": public}
    assert secret not in response.content.decode()
    assert LedgerEvent.objects.count() == before


@pytest.mark.parametrize("error_type", [RuntimeError, LibraryError])
def test_unexpected_boon_errors_use_the_server_error_handler(
    client, inline_boons, monkeypatch, settings, caplog, error_type
):
    settings.DEBUG = False
    client.raise_request_exception = False
    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    secret = "SELECT secret FROM private_boon_table"

    def fail(*args, **kwargs):
        raise error_type(secret)

    monkeypatch.setattr(import_module("n26.core.views.choose"), "_write_pick", fail)
    before = LedgerEvent.objects.count()
    response = client.post(editor["saveUrl"], changed_boons(editor))
    assert response.status_code == 500
    assert secret not in response.content.decode()
    assert secret in caplog.text
    assert LedgerEvent.objects.count() == before


@pytest.fixture
def contracts(inline_boons):
    _, _, _, holding, *_ = inline_boons
    income = ensure_income_counter()
    kind = create_slot_type("Territory contract", allows_repeats=False)
    options = [
        create_pickable(
            name,
            kind,
            effects=[(targets_gang_alone(), ef_contributes_to_counter(income, amount))],
        )
        for name, amount in [("Promethium", 4), ("Machine tools", 7)]
    ]
    picklist = create_picklist("Contracts", kind, options)
    slot = create_slot(
        "Contracts", kind, picklist, min_picks=0, max_picks=2, assigned_to="gang"
    )
    modifier(
        "Contract boon", targets_gang_alone(), ef_adds(slot), attach_to=holding.asset
    )
    return inline_boons


def visibility_command(read):
    from uuid import uuid4

    context = read["choiceContext"]
    choice = read["editor"]["otherChoices"][0]["choices"][0]
    payload = {
        "source": "territory",
        "card_key": context["key"],
        "back": choice["back"],
        "request_key": str(uuid4()),
    }
    if choice["restoreHref"]:
        payload["dismissal"] = context["dismissals"][choice["key"]]
    return choice["restoreHref"] or choice["dismissHref"], payload


def test_territory_choices_refresh_after_dismiss_restore_and_pick(
    contracts, endpoint_result
):
    from django.test import Client

    from n26.core.models import DismissedOffer, ModelChoiceReceipt
    from n26.core.reconcile import assert_reconciled

    _, player, campaign, holding, first, *_ = contracts
    client = Client(enforce_csrf_checks=True)
    client.force_login(player)
    path = address(campaign, holding) + "?asset_group=holder&page=1"

    def read(url=path):
        response = client.get(url, HTTP_ACCEPT="application/json")
        assert response.status_code == 200
        assert "no-store" in response["Cache-Control"] and "Accept" in response["Vary"]
        return response.json()

    start = read()
    context = start["choiceContext"]
    assert context["scope"] == f"{player.pk}:{first.gang.pk}"
    assert context["detailUrl"] == path
    assert context["saveUrl"] == start["editor"]["saveUrl"]
    assert context["recoveryKey"] == start["editor"]["recoveryKey"]
    assert start["editor"]["saveUrl"].endswith("?asset_group=holder&page=1")
    assert context["dismissals"] == {}
    assert context["key"].endswith(f":{holding.pk}@{holding.ownership_revision}")

    def send(url, data):
        return endpoint_result(
            client.post(
                url,
                data,
                HTTP_ACCEPT="application/json",
                HTTP_X_CSRFTOKEN=context["csrfToken"],
            )
        )

    hide = visibility_command(start)
    assert client.post(*hide, HTTP_ACCEPT="application/json").status_code == 403
    saved = send(*hide)
    assert (
        saved["cardKey"] == context["key"]
        and saved["requestKey"] == hide[1]["request_key"]
    )
    assert "Dismissed" in saved["notice"]
    dismissed = read()
    record = DismissedOffer.objects.get(gang=first.gang)
    assert dismissed["choiceContext"]["dismissals"] == {record.slot_key: str(record.pk)}
    assert dismissed["editor"]["revision"] == start["editor"]["revision"]
    show = visibility_command(dismissed)
    assert "Restored" in send(*show)["notice"]
    assert send(*hide)["notice"] == "This change was already saved."
    assert not DismissedOffer.objects.exists()
    assert send(*show)["requestKey"] == show[1]["request_key"]
    choice = read()["editor"]["otherChoices"][0]["choices"][0]
    page = read(choice["href"])["page"]
    assert page["back"] == path
    assert page["values"]["__choice_scope"] == context["scope"]
    option = next(
        option
        for group in page["offer"]["groups"]
        for option in group["options"]
        if option["name"] == "Promethium"
    )
    add = (
        page["commandHref"],
        {**page["values"], "act": "choose", "thing": option["key"]},
    )
    target = send(*add)["nextUrl"]
    assert send(*add)["nextUrl"] == target
    latest = read()
    assert latest["details"]["income"]["value"] == 37
    assert latest["editor"]["otherChoices"][0]["choices"][0]["chosen"] == "Promethium"
    assert latest["editor"]["revision"] == start["editor"]["revision"]
    updated = read(target)["page"]
    take = (
        updated["commandHref"],
        {**updated["values"], "act": "remove", "remove": option["key"]},
    )
    removed = send(*take)
    assert removed == send(*take)
    # Multi-pick commands stay in the picker. It consumes the one confirmation.
    assert len(read(removed["nextUrl"])["page"]["messages"]) == 1
    assert read()["details"]["income"]["value"] == 33
    assert ModelChoiceReceipt.objects.filter(gang=first.gang).count() == 4
    # The radio draft still uses the original signed quote and history page.
    saved = client.post(
        start["editor"]["saveUrl"],
        live_boons(start["editor"]),
        HTTP_X_CSRFTOKEN=context["csrfToken"],
    ).json()
    assert saved["choiceContext"]["detailUrl"] == path
    assert saved["details"]["income"]["value"] == 45
    assert not list(client.get(path).context["messages"])
    assert_reconciled(first.gang)


def test_territory_picker_finishes_a_follow_up_question_on_the_holding(
    client, contracts, endpoint_result
):
    from n26.core.reconcile import assert_reconciled
    from n26.library.authoring import create_interstitial
    from n26.library.models import Pickable

    _, _, campaign, holding, first, *_ = contracts
    path = address(campaign, holding)
    kind = create_slot_type("Transport")
    options = [create_pickable(name, kind) for name in ("Tanker", "Trailer")]
    slot = create_slot(
        "Transport", kind, create_picklist("Fleet", kind, options), assigned_to="gang"
    )
    modifier(
        "Select transport",
        targets_gang_alone(),
        ef_adds(slot),
        attach_to=Pickable.objects.get(name="Promethium"),
    )
    create_interstitial("Transport", slots=[slot])

    def read(url):
        return client.get(url, HTTP_ACCEPT="application/json").json()

    def save(page, **changes):
        data = {**page["values"], "__choice_inline_return": path, **changes}
        return client.post(page["commandHref"], data)

    url = read(path)["editor"]["otherChoices"][0]["choices"][0]["href"]
    for name in ("Machine tools", "Promethium"):
        page = read(url)["page"]
        option = next(
            opt
            for group in page["offer"]["groups"]
            for opt in group["options"]
            if opt["name"] == name
        )
        choice = save(page, act="choose", thing=option["key"])
        assert choice.status_code == 200
        url = choice.json()["nextUrl"]
    question = read(url)["page"]
    assert question["back"] == path
    row = question["blocks"][0]["questions"][0]
    answer = row["offer"]["groups"][0]["options"][0]
    fields = {"selection": json.dumps({row["key"]: answer["key"]})}
    assert endpoint_result(save(question, **fields))["nextUrl"] == path
    count = LedgerEvent.objects.count()
    assert endpoint_result(save(question, **fields))["nextUrl"] == path
    assert LedgerEvent.objects.count() == count
    latest = read(path)
    group = next(
        item for item in latest["editor"]["groups"] if item["key"] == row["key"]
    )
    assert group["selected"] == answer["key"]
    assert not list(client.get(path).context["messages"])
    assert_reconciled(first.gang)


def test_a_picker_returning_directly_to_the_territory_leaves_no_second_confirmation(
    client, inline_boons
):
    from n26.core.owned import with_query

    _, _, campaign, holding, first, *_ = inline_boons
    path = address(campaign, holding)
    group = editor_payload(client, campaign, holding)["groups"][0]
    url = with_query(
        reverse("n26-choose", args=[first.gang.pk, group["key"]]), **{"return": path}
    )
    page = client.get(url, HTTP_ACCEPT="application/json").json()["page"]
    payload = {
        **page["values"],
        "act": "choose",
        "thing": next(
            option["value"]
            for option in group["options"]
            if option["value"] != group["selected"]
        ),
        "__choice_inline_return": path,
    }
    for _ in range(2):
        assert client.post(page["commandHref"], payload).json()["nextUrl"] == path
    assert not list(client.get(path).context["messages"])


def test_territory_choices_check_the_current_actor_holding_and_dismissal(
    client, contracts
):
    from uuid import uuid4

    from n26.core.models import DismissedOffer

    arb, player, campaign, holding, first, second, other = contracts
    path = address(campaign, holding)
    headers = {"HTTP_ACCEPT": "application/json"}

    def visibility():
        return visibility_command(client.get(path, **headers).json())

    def send(url, data, **overrides):
        return client.post(url, {**data, **overrides}, **headers)

    hide = visibility()
    assert send(*hide, card_key="another player").status_code == 404
    assert (
        send(
            *hide,
            card_key=hide[1]["card_key"].replace(str(holding.pk), str(other.pk)),
            request_key=str(uuid4()),
        ).status_code
        == 409
    )
    assert not DismissedOffer.objects.exists()
    client.force_login(arb)
    assert client.get(path, **headers).status_code == 404
    assert (
        island_props(client.get(path).content, "campaign-asset")["choiceContext"]
        is None
    )
    assert send(*hide).status_code == 404
    client.force_login(player)
    assert send(*hide).status_code == 200
    restore = visibility()
    assert send(*restore).status_code == 200
    assert send(*visibility()).status_code == 200
    again = visibility()
    assert again[1]["dismissal"] != restore[1]["dismissal"]
    assert send(*restore, request_key=str(uuid4())).status_code == 409
    assert send(*restore).status_code == 200
    assert DismissedOffer.objects.filter(pk=again[1]["dismissal"]).exists()
    client.logout()
    assert send(*again).status_code == 401
    client.force_login(player)
    with campaign_operation(campaign, actor=arb) as op:
        op.transfer(holding, second)
    with campaign_operation(campaign, actor=arb) as op:
        op.transfer(holding, first)
    assert send(*again).status_code == 409
    assert send(*hide, request_key=str(uuid4())).status_code == 409
    current = client.get(path, **headers).json()
    assert current["choiceContext"]["key"] != hide[1]["card_key"]
    assert current["choiceContext"]["dismissals"] == {}


def test_nested_visibility_checks_the_holding_behind_the_chosen_assignment(
    client, inline_boons
):
    from n26.library.models import Pickable

    _, _, campaign, holding, _, _, other = inline_boons
    path = address(campaign, holding)
    editor = editor_payload(client, campaign, holding)
    parent = Pickable.objects.get(pk=editor["groups"][0]["selected"].rsplit(":", 1)[1])
    kind = create_slot_type("Haulage")
    pick = create_pickable("Tanker", kind)
    slot = create_slot(
        "Haulage",
        kind,
        create_picklist("Vehicles", kind, [pick]),
        min_picks=0,
        max_picks=2,
        assigned_to="gang",
    )
    modifier("Haulage options", targets_gang_alone(), ef_adds(slot), attach_to=parent)
    headers = {"HTTP_ACCEPT": "application/json"}

    def command():
        return visibility_command(client.get(path, **headers).json())

    url, data = command()
    assert "holding:" not in url
    wrong = data["card_key"].replace(str(holding.pk), str(other.pk))
    assert client.post(url, {**data, "card_key": wrong}, **headers).status_code == 409
    assert client.post(*command(), **headers).status_code == 200
    restore = command()
    assert restore[1]["dismissal"]
    assert client.post(*restore, **headers).status_code == 200
    expired = command()
    assert client.post(editor["saveUrl"], live_boons(editor, (0,))).status_code == 200
    assert client.post(*expired, **headers).status_code == 409


def test_mixed_inline_and_multi_pick_boons_keep_both_choice_labels(
    client, inline_boons
):
    from n26.library.models import Slot

    _, _, campaign, holding, _, _, _ = inline_boons
    support = Slot.objects.get(name="Support")
    support.max_picks = 2
    support.save(update_fields=["max_picks"])
    response = client.get(address(campaign, holding))
    editor = response.context["boon_editor"]
    assert [group["label"] for group in editor["groups"]] == ["Production"]
    assert editor["showLabels"] is True
    assert len(response.context["static_boons"]) == 1
    assert editor["otherChoices"][0]["label"] == "Support"


def test_hidden_saved_boons_can_be_reverted_without_allowing_new_hidden_picks(
    client, inline_boons
):
    from n26.library.models import PicklistMember

    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    selected = editor["groups"][0]["selected"]
    PicklistMember.objects.get(pickable_id=selected.rsplit(":", 1)[1]).archive()
    editor = editor_payload(client, campaign, holding)
    current = next(
        option
        for option in editor["groups"][0]["options"]
        if option["value"] == selected
    )
    assert current["description"] == "Current choice · Income +1¢"
    assert current["disabled"] is False
    payload = changed_boons(editor, (1,))
    payload["choice_" + editor["groups"][0]["key"]] = selected
    assert client.post(editor["saveUrl"], payload).status_code == 200
    assert client.get(address(campaign, holding)).context["details"].income == 41

    fresh = editor_payload(client, campaign, holding)
    assert client.post(fresh["saveUrl"], changed_boons(fresh, (0,))).status_code == 200
    fresh = editor_payload(client, campaign, holding)
    before = LedgerEvent.objects.count()
    attempted = {
        "snapshot": fresh["snapshot"],
        "choice_" + fresh["groups"][0]["key"]: selected,
    }
    assert client.post(fresh["saveUrl"], attempted).status_code == 400
    assert LedgerEvent.objects.count() == before
    assert client.get(address(campaign, holding)).context["details"].income == 45


def test_inline_boons_bad_option_rolls_back_the_whole_group(client, inline_boons):
    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    payload = changed_boons(editor)
    payload["choice_" + editor["groups"][1]["key"]] = "library.pickable:forged"
    before = LedgerEvent.objects.count()
    response = client.post(editor["saveUrl"], payload)
    assert response.status_code == 400
    assert LedgerEvent.objects.count() == before
    unchanged = editor_payload(client, campaign, holding)
    assert [group["selected"] for group in unchanged["groups"]] == [
        group["selected"] for group in editor["groups"]
    ]
    assert client.get(address(campaign, holding)).context["details"].income == 33


def test_inline_boons_unchanged_values_write_no_events(client, inline_boons):
    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    payload = {
        "snapshot": editor["snapshot"],
        **{"choice_" + group["key"]: group["selected"] for group in editor["groups"]},
    }
    before = LedgerEvent.objects.count()
    assert client.post(editor["saveUrl"], payload).status_code == 200
    assert LedgerEvent.objects.count() == before


@pytest.mark.parametrize("viewer", ["arbitrator", "reader"])
def test_other_viewers_see_saved_choices_without_inline_editor_or_save_permission(
    client, inline_boons, viewer
):
    arbitrator, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    client.force_login(
        arbitrator
        if viewer == "arbitrator"
        else User.objects.create_user("inline-reader")
    )
    response = client.get(address(campaign, holding))
    assert response.context["boon_editor"] is None
    page = island_props(response.content, "campaign-asset")
    assert page["editor"] is None
    assert any(
        choice["chosen"] == "First"
        for row in page["boons"]
        for choice in row["choices"]
    )
    assert b'data-react-name="territory-boon-choices"' not in response.content
    before = LedgerEvent.objects.count()
    assert client.post(editor["saveUrl"], changed_boons(editor)).status_code == 404
    assert LedgerEvent.objects.count() == before


def test_inline_boons_reject_other_holding_keys_and_tampered_snapshots(
    client, inline_boons
):
    _, _, campaign, holding, _, _, other = inline_boons
    editor = editor_payload(client, campaign, holding)
    payload = changed_boons(editor)
    key = editor["groups"][0]["key"].replace(str(holding.pk), str(other.pk))
    payload["choice_" + key] = payload["choice_" + editor["groups"][0]["key"]]
    assert client.post(editor["saveUrl"], payload).status_code == 400
    payload = changed_boons(editor)
    payload["snapshot"] = "tampered"
    assert client.post(editor["saveUrl"], payload).status_code == 409
    assert client.get(address(campaign, holding)).context["details"].income == 33


def test_inline_boons_refuse_an_old_form_after_another_saved_selection(
    client, inline_boons
):
    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    first = changed_boons(editor, (0,))
    assert client.post(editor["saveUrl"], first).status_code == 200
    before = LedgerEvent.objects.count()
    assert (
        client.post(editor["saveUrl"], changed_boons(editor, (1,))).status_code == 409
    )
    assert LedgerEvent.objects.count() == before
    assert client.get(address(campaign, holding)).context["details"].income == 37


def test_inline_boons_do_not_follow_a_transfer(client, inline_boons):
    arbitrator, _, campaign, holding, first, second, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, second)
    before = LedgerEvent.objects.count()
    assert client.post(editor["saveUrl"], changed_boons(editor)).status_code == 404
    assert LedgerEvent.objects.count() == before
    with campaign_operation(campaign, actor=arbitrator) as op:
        op.transfer(holding, first)
    assert (
        editor_payload(client, campaign, holding)["recoveryKey"]
        != editor["recoveryKey"]
    )


def test_inline_boons_require_csrf(client, inline_boons):
    from django.conf import settings
    from django.test import Client

    _, player, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    checked = Client(enforce_csrf_checks=True)
    checked.force_login(player)
    before = LedgerEvent.objects.count()
    refused = checked.post(editor["saveUrl"], changed_boons(editor))
    assert refused.status_code == 302 and refused.url == "/"
    assert LedgerEvent.objects.count() == before
    checked.get(address(campaign, holding))
    assert (
        checked.post(
            editor["saveUrl"],
            changed_boons(editor),
            HTTP_X_CSRFTOKEN=checked.cookies[settings.CSRF_COOKIE_NAME].value,
        ).status_code
        == 200
    )


def test_a_refused_second_boon_rolls_back_the_first_changed_choice(
    client, inline_boons, monkeypatch
):
    import importlib

    from n26.core.operations import Refusal

    _, _, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    choices = importlib.import_module("n26.core.views.choose")
    original = choices._write_pick
    written = []

    def refuse_second(*args, **kwargs):
        if written:
            raise Refusal("The second choice cannot be applied.")
        picked = original(*args, **kwargs)
        written.append(picked)
        return picked

    monkeypatch.setattr(choices, "_write_pick", refuse_second)
    before = LedgerEvent.objects.count()
    assert client.post(editor["saveUrl"], changed_boons(editor)).status_code == 409
    assert len(written) == 1
    assert LedgerEvent.objects.count() == before
    assert client.get(address(campaign, holding)).context["details"].income == 33


@pytest.mark.django_db(transaction=True)
def test_concurrent_group_saves_apply_once_and_reject_the_stale_submission(
    client, inline_boons
):
    from concurrent.futures import ThreadPoolExecutor

    from django.db import close_old_connections
    from django.test import Client

    _, player, campaign, holding, _, _, _ = inline_boons
    editor = editor_payload(client, campaign, holding)
    payload = changed_boons(editor)

    def post():
        close_old_connections()
        try:
            request_client = Client()
            request_client.force_login(User.objects.get(pk=player.pk))
            return request_client.post(editor["saveUrl"], payload).status_code
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: post(), range(2)))
    assert sorted(results) == [200, 409]
    assert client.get(address(campaign, holding)).context["details"].income == 45


def test_ownership_commands(client, setup, endpoint_result):
    arbitrator, player, campaign, holding, first, second = setup
    headers = {"HTTP_ACCEPT": "application/json"}

    def route(intent):
        return reverse("n26-campaign-asset-" + intent, args=[campaign.pk, holding.pk])

    def change(intent, recipient=None, detail=False):
        url = route(intent) + ("?from=detail" if detail else "?asset_group=holder")
        page = client.get(url, **headers).json()
        data = {
            "request_key": page["requestKey"],
            "revision": page["revision"],
            "dialog": "1",
        }
        if recipient:
            data["membership"] = str(recipient.pk)
        result = endpoint_result(client.post(url, data, **headers))
        holding.refresh_from_db()
        assert holding.holder_id == (recipient.pk if recipient else None)
        count = LedgerEvent.objects.filter(campaign_asset=holding).count()
        assert (
            client.post(url, data, **headers).json()["requestKey"] == page["requestKey"]
        )
        assert LedgerEvent.objects.filter(campaign_asset=holding).count() == count
        return result

    client.force_login(player)
    assert client.get(route("assign"), **headers).status_code == 404
    page = client.get(route("transfer"), **headers).json()
    data = {
        "request_key": page["requestKey"],
        "revision": page["revision"],
        "membership": str(first.pk),
    }
    assert client.post(route("transfer"), data, **headers).json()["errors"][
        "membership"
    ]
    result = change("transfer", second, True)
    assert not result["detail"]["actions"]
    assert client.get(route("unassign"), **headers).status_code == 404
    client.force_login(arbitrator)
    result = change("unassign")
    assert not result["table"]["entries"][0]["held"]
    result = change("assign", first)
    assert result["table"]["entries"][0]["holder"] == first.gang.name
    assert "asset_group=holder" in result["nextUrl"]
    client.force_login(player)
    data["membership"] = str(second.pk)
    stale = client.post(route("transfer"), data, **headers)
    assert stale.status_code == 409
    holding.refresh_from_db()
    assert holding.holder == first
    summary = client.get(
        reverse("n26-campaign", args=[campaign.pk]) + "?ownership_summary=1",
        HTTP_HX_REQUEST="true",
    )
    assert (
        b"holding-count-" in summary.content
        and b"n26-campaign-gangs" in summary.content
    )
    assert b'n26-campaign-assets"' not in summary.content


def holding_editor(client, campaign, holding, verb, query=""):
    response = client.get(
        reverse("n26-campaign-asset-" + verb, args=[campaign.pk, holding.pk]) + query,
        HTTP_ACCEPT="application/json",
    )
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert "Accept" in response.headers["Vary"]
    return response.json()


def removal_data(page):
    return {
        "request_key": page["command"]["requestKey"],
        "revision": page["command"]["revision"],
    }


def test_edit_holding_updates_the_gang_and_detail(client, setup, endpoint_result):
    from n26.core.models import CampaignEvent
    from n26.core.reconcile import assert_reconciled

    _, _, campaign, holding, first, _ = setup
    query = "?asset_sort=-income&asset_group=holder"
    editor = holding_editor(client, campaign, holding, "edit", query)
    data = {**editor["values"], "name": "The Forge", "income": "65"}
    before = LedgerEvent.objects.count()
    target = editor["commandHref"] + "&dialog=1"
    payload = endpoint_result(client.post(target, data, HTTP_ACCEPT="application/json"))
    changes = payload["changes"]
    table = next(t for t in changes["assets"] if t["entries"])
    assert (table["sort"], table["group"]) == ("-income", "holder")
    assert table["entries"][0]["name"] == "The Forge"
    assert table["entries"][0]["income"]["value"] == 65
    owner = next(g for g in changes["gangs"]["gangs"] if g["id"] == str(first.gang.pk))
    assert any(
        name["name"] == "The Forge"
        for item in owner["assets"]
        for name in item["names"]
    )
    assert changes["activity"]["acts"]
    detail = endpoint_result(
        client.post(target + "&from=detail", data, HTTP_ACCEPT="application/json")
    )["detail"]
    assert detail["title"] == detail["breadcrumbs"][-1]["label"] == "The Forge"
    assert detail["details"]["income"]["value"] == 65
    assert "asset_sort=-income" in detail["breadcrumbs"][1]["href"]
    assert campaign.events.filter(kind=CampaignEvent.Kind.ASSET_EDITED).count() == 1
    assert LedgerEvent.objects.count() == before
    assert_reconciled(first.gang)


def test_remove_holding_replays_after_the_row_is_gone(client, setup, endpoint_result):
    from n26.core.models import CampaignEvent
    from n26.core.reconcile import assert_reconciled

    arb, _, campaign, holding, first, _ = setup
    with campaign_operation(campaign, actor=arb) as op:
        op.unassign(holding)
        duplicate = op.add_asset(holding.asset, name=holding.name)
    before = LedgerEvent.objects.count()
    query = "?asset_sort=-income&asset_group=holder"
    page = holding_editor(client, campaign, holding, "remove", query)
    data = removal_data(page)
    target = page["action"] + "&dialog=1"
    for _ in range(2):
        response = endpoint_result(
            client.post(target, data, HTTP_ACCEPT="application/json")
        )
        assert response["requestKey"] == data["request_key"]
        assert (
            response["nextUrl"]
            == reverse("n26-campaign", args=[campaign.pk]) + query + "#assets"
        )
        rows = [e for t in response["changes"]["assets"] for e in t["entries"]]
        assert [e["id"] for e in rows] == [str(duplicate.pk)]
    assert client.get(page["action"]).url == response["nextUrl"]
    other = holding_editor(client, campaign, duplicate, "remove")
    assert (
        client.post(other["action"], data, HTTP_ACCEPT="application/json").status_code
        == 422
    )
    assert (
        client.post(
            target, {**data, "revision": "changed"}, HTTP_ACCEPT="application/json"
        ).status_code
        == 422
    )
    assert campaign.events.filter(kind=CampaignEvent.Kind.ASSET_REMOVED).count() == 1
    assert campaign.campaign_assets.get().pk == duplicate.pk
    assert LedgerEvent.objects.count() == before
    assert_reconciled(first.gang)


@pytest.mark.parametrize(
    "change", ["rename", "claimed", "released", "battle", "removed"]
)
def test_removal_must_still_match_the_confirmation(client, setup, change):
    arb, _, campaign, holding, first, second = setup
    with campaign_operation(campaign, actor=arb) as op:
        op.unassign(holding)
    page = holding_editor(client, campaign, holding, "remove", "?from=detail")
    assert page["cancelUrl"] == address(campaign, holding)
    if change == "battle":
        battle = stake_battle(campaign, holding, first, second, 1)
    else:
        with campaign_operation(campaign, actor=arb) as op:
            if change == "rename":
                op.edit_asset(holding, name="Another site")
            elif change == "removed":
                op.remove_asset(holding)
            else:
                op.assign(holding, second)
                if change == "released":
                    op.unassign(holding)
    before = campaign.events.count()
    response = client.post(
        page["action"], removal_data(page), HTTP_ACCEPT="application/json"
    )
    assert response.status_code == 409
    assert response.json()["code"] == "revision_conflict"
    assert campaign.events.count() == before
    assert campaign.campaign_assets.exists() == (change != "removed")
    if change == "battle":
        fresh = holding_editor(client, campaign, holding, "remove", "?from=detail")
        assert "one battle" in fresh["notes"][0]
        result = client.post(
            fresh["action"] + "&dialog=1",
            removal_data(fresh),
            HTTP_ACCEPT="application/json",
        )
        assert result.status_code == 200
        assert result.json()["nextUrl"].endswith("#assets")
        battle.refresh_from_db()
        assert battle.stake_id is None
        assert battle.result == Battle.Result.DRAW


def test_removal_requires_the_arbitrator_and_the_reviewed_copy(client, setup):
    arb, player, campaign, holding, _, _ = setup
    with campaign_operation(campaign, actor=arb) as op:
        op.unassign(holding)
        other = op.add_asset(holding.asset, name=holding.name)
    page = holding_editor(client, campaign, holding, "remove")
    data = removal_data(page)
    headers = {"HTTP_ACCEPT": "application/json"}
    assert client.post(page["action"], {}, **headers).status_code == 422
    assert (
        client.post(page["action"], {**data, "revision": "bad"}, **headers).status_code
        == 422
    )
    wrong = holding_editor(client, campaign, other, "remove")
    assert client.post(wrong["action"], data, **headers).status_code == 409
    client.force_login(player)
    assert client.get(page["action"], **headers).status_code == 404
    assert client.post(page["action"], data, **headers).status_code == 404
    client.logout()
    assert client.post(page["action"], data, **headers).status_code == 401
    assert campaign.campaign_assets.count() == 2


def test_holding_dialog_refresh_queries_do_not_grow_per_copy(client, setup):
    arbitrator, _, campaign, holding, first, second = setup
    editor = holding_editor(client, campaign, holding, "edit", "?asset_group=holder")
    target = editor["commandHref"] + "&dialog=1"

    def queries(expected_rows):
        with CaptureQueriesContext(connection) as captured:
            response = client.post(
                target, editor["values"], HTTP_ACCEPT="application/json"
            )
        assert response.status_code == 200
        tables = response.json()["changes"]["assets"]
        assert sum(len(table["entries"]) for table in tables) == expected_rows
        return len(captured)

    with campaign_operation(campaign, actor=arbitrator) as op:
        op.assign(op.add_asset(holding.asset, name="South gate"), second)
        op.add_asset(holding.asset, name="West gate")
    queries(3)
    before = queries(3)
    with campaign_operation(campaign, actor=arbitrator) as op:
        for index in range(9):
            item = op.add_asset(holding.asset, name=f"Side gate {index}")
            if index % 3:
                op.assign(item, first if index % 2 else second)
    assert queries(12) <= before


def test_holding_review_uses_current_details_and_checks_permissions(client, setup):
    _, player, campaign, holding, first, _ = setup
    target = address(campaign, holding) + "?holding_summary=1&asset_sort=-income"
    response = client.get(target, HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    assert "no-store" in response.headers["Cache-Control"]
    assert response.json()["details"]["holder"] == first.gang.name
    assert "asset_sort=-income" in response.json()["breadcrumbs"][1]["href"]
    client.force_login(player)
    assert client.get(target, HTTP_ACCEPT="application/json").status_code == 404


def test_removing_an_asset_counts_archived_stakes_separately(client, setup):
    arb, _, campaign, holding, first, second = setup
    with campaign_operation(campaign, actor=arb) as op:
        op.unassign(holding)
    archived = stake_battle(campaign, holding, first, second, 1)
    original = holding_editor(client, campaign, holding, "remove")
    with campaign_operation(campaign, actor=arb) as op:
        op.remove_battle(archived, revision=archived.revision)
    response = client.post(
        original["action"], removal_data(original), HTTP_ACCEPT="application/json"
    )
    assert response.status_code == 409
    page = holding_editor(client, campaign, holding, "remove")
    assert "from one archived battle." in page["notes"][0]
    active = stake_battle(campaign, holding, first, second, 2)
    reviewed = holding_editor(client, campaign, holding, "remove")
    assert "one active battle and one archived battle" in reviewed["notes"][0]
    assert (
        client.post(
            reviewed["action"], removal_data(reviewed), HTTP_ACCEPT="application/json"
        ).status_code
        == 200
    )
    for battle in (archived, active):
        battle.refresh_from_db()
        assert battle.stake_id is None
        assert battle.result == Battle.Result.DRAW
    assert archived.archived and not active.archived
