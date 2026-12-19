"""Players in a battle change its scenario on the battle's page until the
day of the battle, and the campaign log records each change and who made
it. The arbitrator may change it at any time."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from n26.core.campaign_permissions import may_change_battle_scenario
from n26.core.campaigns import campaign_operation
from n26.core.history import campaign_history
from n26.core.models import Battle, CampaignEvent
from n26.core.operations import Refusal
from n26.core.scenarios import read_change_note
from n26.library import authoring
from n26.library.scenario_tables import SIDE_JOB_KEYS, side_job_set, table
from n26.tests.sandbox.actions import found_campaign, found_gang

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("scenario_content")]


@pytest.fixture
def campaign(client, campaign_type):
    owner = User.objects.create_user("arb")
    client.force_login(owner)
    return found_campaign("Dust Falls", campaign_type, owner=owner)


def accepted(campaign, username):
    player = User.objects.create_user(username)
    with campaign_operation(campaign, actor=campaign.owner) as act:
        act.invite(player)
    with campaign_operation(campaign, actor=player) as act:
        act.answer_invitation(player, accepted=True)
    return player


@pytest.fixture
def player(campaign):
    return accepted(campaign, "player")


@pytest.fixture
def opponent(campaign):
    return accepted(campaign, "opponent")


@pytest.fixture
def onlooker(campaign):
    """An accepted player whose gang is not in the battle."""
    return accepted(campaign, "onlooker")


def battle_on(client, campaign, gang_type, day, *owners):
    gangs = []
    for number, owner in enumerate(owners):
        gang = found_gang(f"Gang {number}", gang_type, owner=owner)
        client.force_login(owner)
        client.post(
            reverse("n26-campaign-add-gang", args=[campaign.pk]), {"gang": gang.pk}
        )
        gangs.append(gang)
    with campaign_operation(campaign, actor=campaign.owner) as act:
        return act.record_battle(
            day,
            gangs,
            scenario="Stand-off",
            scenario_rolls={"deployment": 6, "crew": 2},
        )


def today():
    return timezone.localdate()


@pytest.fixture
def upcoming(client, campaign, gang_type, player, opponent):
    return battle_on(
        client, campaign, gang_type, today() + timedelta(days=3), player, opponent
    )


def battle_url(battle):
    return reverse("n26-battle", args=[battle.campaign_id, battle.pk])


def change(client, battle, **rolls):
    """Save via the standalone scenario generator's original endpoint."""
    return client.post(
        reverse("n26-generate-scenario-save"),
        {
            "format": "json",
            "campaign": str(battle.campaign_id),
            "battle": str(battle.pk),
            "revision": battle.revision,
            **rolls,
        },
    )


def changes(battle):
    return CampaignEvent.objects.filter(
        battle=battle, kind=CampaignEvent.Kind.SCENARIO_CHANGED
    )


def detail(client, upcoming):
    response = client.get(battle_url(upcoming), HTTP_ACCEPT="application/json")
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert "Accept" in response["Vary"]
    return response.json()


def payload(page, action, **fields):
    return {
        "request_key": page["requestKey"],
        "revision": page["revision"],
        "action": action,
        **fields,
    }


def test_one_outcome_updates_winners_permissions_and_reports(
    client, player, upcoming, endpoint_result
):
    from n26.core.models import LedgerEvent, TableCommandReceipt

    client.force_login(player)
    page = detail(client, upcoming)
    rows = page["participants"]
    assert page["scenario"] and page["outcome"]
    assert rows[0]["report"]["requestKey"] and rows[0]["editCrew"]
    assert rows[1]["report"] is None and not rows[1]["editCrew"]
    ids = [row["id"] for row in rows]
    before = LedgerEvent.objects.count()
    data = payload(page, "outcome", result="winners", winners=ids, scenario="ignored")
    saved = endpoint_result(client.post(page["href"], data))
    assert saved["requestKey"] == page["requestKey"]
    assert saved["recorded"] and not saved["replayed"]
    now = saved["page"]
    assert not now["outcome"] and not now["scenario"]
    assert len(now["results"]) == 2
    assert all(row["winner"] for row in now["participants"])
    assert now["participants"][0]["report"]["requestKey"]
    assert now["revision"] == page["revision"] + 1
    assert client.get(page["outcome"]["action"]).status_code == 404
    retry = client.post(page["href"], data).json()
    assert retry["replayed"] and retry["page"]["resultLabel"] == now["resultLabel"]
    upcoming.refresh_from_db()
    assert upcoming.result == Battle.Result.WINNERS
    assert upcoming.scenario == "Stand-off"
    assert {str(g.pk) for g in upcoming.winners.all()} == set(ids)
    event = CampaignEvent.objects.get(
        battle=upcoming, kind=CampaignEvent.Kind.BATTLE_EDITED
    )
    assert event.actor == player
    assert TableCommandReceipt.objects.filter(campaign=upcoming.campaign).count() == 1
    assert LedgerEvent.objects.count() == before


def test_scenario_and_outcome_share_the_battle_revision(
    client, upcoming, player, endpoint_result, monkeypatch
):
    from n26.core.forms import ScenarioGeneratorForm

    client.force_login(player)
    page = detail(client, upcoming)
    choose = payload(
        page,
        "scenario",
        generate="1",
        crew_pick="3",
        side_job_pick="leave",
        deployment_pick="leave",
        objective_pick="leave",
    )
    saved = endpoint_result(client.post(page["href"], choose))
    assert saved["version"] == page["revision"] + 1
    assert saved["page"]["scenario"]["rolls"]["crew"] == "3"
    assert saved["page"]["outcome"]["revision"] == str(saved["version"])
    assert changes(upcoming).count() == 1
    monkeypatch.setattr(
        ScenarioGeneratorForm, "generate", lambda *_: pytest.fail("Rerolled a retry")
    )
    stale = client.post(
        page["href"],
        payload(
            page, "outcome", result="draw", request_key=saved["page"]["requestKey"]
        ),
    )
    assert stale.status_code == 409
    assert stale.json()["recorded"]
    assert stale.json()["page"]["revision"] == saved["version"]
    assert (
        client.post(
            page["href"], {**choose, "request_key": stale.json()["page"]["requestKey"]}
        ).status_code
        == 409
    )
    data = payload(detail(client, upcoming), "outcome", result="draw")
    result = client.post(page["href"], data)
    assert result.json()["page"]["resultLabel"] == "Draw"
    retry = client.post(page["href"], choose).json()
    assert retry["replayed"] and retry["version"] == saved["version"]
    assert not retry["page"]["scenario"]
    assert retry["page"]["results"][0]["entry"]["roll"] == 3
    assert retry["page"]["resultLabel"] == "Draw"
    assert (
        client.post(
            page["href"], payload(detail(client, upcoming), "scenario", generate="1")
        ).status_code
        == 409
    )
    assert changes(upcoming).count() == 1


def test_field_error_requires_a_new_key_and_cannot_turn_into_a_late_save(
    client, upcoming, player
):
    client.force_login(player)
    page = detail(client, upcoming)
    data = payload(page, "outcome", result="winners")
    invalid = client.post(page["href"], data)
    assert invalid.status_code == 422
    body = invalid.json()
    assert body["recorded"] and not body["replayed"]
    assert body["errors"]["winners"] == ["Select at least one winning gang."]
    assert body["page"]["requestKey"] != page["requestKey"]
    assert (
        client.post(
            page["href"], {**data, "winners": [page["participants"][0]["id"]]}
        ).status_code
        == 409
    )
    assert client.post(page["href"], data).json()["replayed"]
    upcoming.refresh_from_db()
    assert upcoming.revision == page["revision"]
    saved = client.post(page["href"], payload(body["page"], "outcome", result="draw"))
    assert saved.json()["page"]["resultLabel"] == "Draw"
    assert client.post(page["href"], data).status_code == 422
    assert upcoming.winners.count() == 0


def test_battle_permissions_and_receipts_are_scoped_to_the_actor_and_destination(
    client, player, upcoming, onlooker, opponent, campaign
):
    client.force_login(onlooker)
    page = detail(client, upcoming)
    assert page["scenario"] is None and page["outcome"] is None
    assert not page["archiveHref"] and not page["canRestore"]
    for action in ("outcome", "archive", "restore", "scenario"):
        assert (
            client.post(page["href"], payload(page, action, result="draw")).status_code
            == 404
        )
    client.force_login(player)
    for action in ("archive", "restore"):
        assert client.post(page["href"], payload(page, action)).status_code == 404
    assert (
        client.post(
            page["href"], {"action": "outcome", "result": "draw", "revision": "0"}
        ).status_code
        == 409
    )
    assert (
        client.post(
            page["href"], payload(page, "outcome", result="draw", revision="")
        ).status_code
        == 409
    )
    data = payload(detail(client, upcoming), "outcome", result="draw")
    assert client.post(page["href"], data).status_code == 200
    client.force_login(opponent)
    assert client.post(page["href"], data).status_code == 409
    client.force_login(campaign.owner)
    assert client.post(page["href"], {**data, "action": "archive"}).status_code == 409
    client.logout()
    assert (
        client.post(page["href"], data, HTTP_ACCEPT="application/json").status_code
        == 401
    )
    upcoming.refresh_from_db()
    assert not upcoming.archived


@pytest.mark.django_db(transaction=True)
def test_two_copies_of_the_same_save_share_one_receipt_and_event(
    client, upcoming, player
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import connections
    from django.test import RequestFactory

    from n26.core.models import Campaign, TableCommandReceipt
    from n26.core.views.battle_commands import battle_command
    from n26.core.views.battles import battle_or_404

    client.force_login(player)
    page = detail(client, upcoming)
    data = payload(page, "outcome", result="draw")
    start = Barrier(2)

    def submit(_):
        try:
            campaign = Campaign.objects.get(pk=upcoming.campaign_id)
            request = RequestFactory().post(page["href"], data)
            request.user = player
            start.wait(timeout=20)
            with campaign_operation(campaign, actor=player) as op:
                return battle_command(
                    request, op, battle_or_404(campaign, upcoming.pk), "outcome"
                )
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, range(2)))
    assert sorted(r["replayed"] for r in results) == [False, True]
    assert all(r["status"] == 200 for r in results)
    assert (
        TableCommandReceipt.objects.filter(campaign_id=upcoming.campaign_id).count()
        == 1
    )
    assert (
        CampaignEvent.objects.filter(
            battle=upcoming, kind=CampaignEvent.Kind.BATTLE_EDITED
        ).count()
        == 1
    )


class TestWhoMayChangeIt:
    def test_a_player_in_the_battle_may_before_its_day(self, upcoming, player):
        assert may_change_battle_scenario(upcoming, player)

    def test_a_player_in_the_battle_may_on_its_day(self, upcoming, player):
        assert may_change_battle_scenario(upcoming, player, today=upcoming.date)

    def test_a_player_may_not_after_its_day(self, upcoming, player):
        later = upcoming.date + timedelta(days=1)
        assert not may_change_battle_scenario(upcoming, player, today=later)

    def test_the_arbitrator_may_after_its_day(self, upcoming, campaign):
        later = upcoming.date + timedelta(days=1)
        assert may_change_battle_scenario(upcoming, campaign.owner, today=later)

    def test_a_player_whose_gang_is_not_in_it_may_not(self, upcoming, onlooker):
        assert not may_change_battle_scenario(upcoming, onlooker)

    def test_nobody_may_once_it_is_archived(self, upcoming, campaign, player):
        upcoming.archived = True
        assert not may_change_battle_scenario(upcoming, player)
        assert not may_change_battle_scenario(upcoming, campaign.owner)

    def test_a_player_may_not_once_the_outcome_is_recorded(self, upcoming, player):
        upcoming.result = Battle.Result.DRAW
        assert not may_change_battle_scenario(upcoming, player)


class TestTheBattlePage:
    def test_a_player_in_an_upcoming_battle_gets_the_scenario_editor(
        self, client, upcoming, player
    ):
        client.force_login(player)
        page = client.get(battle_url(upcoming))
        editor = page.context["page"]
        assert editor["href"] == battle_url(upcoming)
        assert editor["scenario"]["rolls"]["crew"] == "2"
        assert 'data-react-name="battle-detail"' in page.content.decode()

    def test_a_player_in_a_past_battle_only_sees_the_scenario(
        self, client, campaign, gang_type, player, opponent
    ):
        past = battle_on(
            client, campaign, gang_type, today() - timedelta(days=1), player, opponent
        )
        client.force_login(player)
        page = client.get(battle_url(past))
        assert page.context["battle_scenario"] is None
        assert len(page.context["scenario_results"]) == 2

    def test_a_player_not_in_the_battle_only_sees_the_scenario(
        self, client, upcoming, onlooker
    ):
        client.force_login(onlooker)
        assert client.get(battle_url(upcoming)).context["battle_scenario"] is None


class TestChanging:
    def test_a_player_in_the_battle_changes_its_scenario(
        self, client, upcoming, player
    ):
        client.force_login(player)
        response = change(client, upcoming, deployment="3", objective="1")
        assert response.status_code == 200
        upcoming.refresh_from_db()
        assert upcoming.scenario_rolls == {"deployment": 3, "objective": 1}
        assert response.json()["revision"] == upcoming.revision
        event = changes(upcoming).get()
        assert event.actor == player
        assert read_change_note(event.note) == (
            {"deployment": "6", "crew": "2"},
            {"deployment": "3", "objective": "1"},
        )

    def test_the_other_player_changes_it_too(self, client, upcoming, opponent):
        client.force_login(opponent)
        assert change(client, upcoming, crew="5").status_code == 200
        assert changes(upcoming).get().actor == opponent

    def test_a_player_is_refused_after_the_day_of_the_battle(
        self, client, campaign, gang_type, player, opponent
    ):
        past = battle_on(
            client, campaign, gang_type, today() - timedelta(days=1), player, opponent
        )
        client.force_login(player)
        response = change(client, past, deployment="3")
        assert response.status_code == 400
        assert "Only the arbitrator can change" in response.json()["errors"][0]
        past.refresh_from_db()
        assert past.scenario_rolls == {"deployment": 6, "crew": 2}
        assert not changes(past).exists()

    def test_the_arbitrator_changes_a_past_battle(
        self, client, campaign, gang_type, player, opponent
    ):
        past = battle_on(
            client, campaign, gang_type, today() - timedelta(days=1), player, opponent
        )
        client.force_login(campaign.owner)
        assert change(client, past, deployment="3").status_code == 200
        assert changes(past).get().actor == campaign.owner

    def test_a_player_not_in_the_battle_is_refused(self, client, upcoming, onlooker):
        client.force_login(onlooker)
        assert change(client, upcoming, deployment="3").status_code == 400
        assert not changes(upcoming).exists()

    def test_a_stranger_is_refused(self, client, upcoming):
        client.force_login(User.objects.create_user("stranger"))
        assert change(client, upcoming, deployment="3").status_code == 400
        upcoming.refresh_from_db()
        assert upcoming.scenario_rolls == {"deployment": 6, "crew": 2}

    def test_the_operation_refuses_a_player_after_the_outcome(
        self, campaign, upcoming, player
    ):
        with campaign_operation(campaign, actor=player) as act:
            act.record_outcome(
                upcoming, result=Battle.Result.DRAW, winners=[], revision=0
            )
        upcoming.refresh_from_db()
        with pytest.raises(Refusal, match="Only the arbitrator"):
            with campaign_operation(campaign, actor=player) as act:
                act.connect_scenario(upcoming, {"crew": 5}, revision=upcoming.revision)

    def test_saving_the_same_scenario_adds_no_log_entry(self, client, upcoming, player):
        client.force_login(player)
        change(client, upcoming, deployment="6", crew="2")
        assert not changes(upcoming).exists()


class TestTheLog:
    def test_the_log_keeps_all_six_custom_side_jobs_on_both_sides(
        self, client, upcoming, player
    ):
        custom = authoring.create_scenario_table("Custom side jobs")
        for roll in range(1, 7):
            authoring.add_scenario_entry(
                custom, roll, f"Custom result {roll}", "Play this side job."
            )
        authoring.put_live(custom)
        side_jobs = {
            key: f"{custom.key}-{roll}" for roll, key in enumerate(SIDE_JOB_KEYS, 1)
        }
        old = {"deployment": "1", "objective": "1", "crew": "1", **side_jobs}
        new = {
            "deployment": "2",
            "objective": "2",
            "crew": "2",
            **dict(zip(SIDE_JOB_KEYS, reversed(side_jobs.values()), strict=True)),
        }
        client.force_login(player)
        assert change(client, upcoming, **old).status_code == 200
        upcoming.refresh_from_db()
        assert change(client, upcoming, **new).status_code == 200
        event = changes(upcoming).latest("created")
        assert len(event.note) > 512
        assert read_change_note(event.note) == (old, new)

    def test_the_log_names_who_changed_what_from_old_to_new(
        self, client, campaign, upcoming, player
    ):
        client.force_login(player)
        change(client, upcoming, deployment="3", side_job="orlock-5")

        acts = campaign_history(campaign, viewer=player)
        line = "".join(span.text for span in acts[-1].spans)
        deployment = table("deployment")
        orlock = side_job_set("orlock")
        assert line == (
            "changed the scenario of Stand-off: "
            f"Deployment: {deployment.entry(6).label} → {deployment.entry(3).label}; "
            f"Crew: removed {table('crew').entry(2).label}; "
            f"Side job 1: added {orlock.entry(5).label} (Orlock)"
        )
        assert [(s.text, s.href) for s in acts[-1].spans if s.href] == [
            ("Stand-off", battle_url(upcoming))
        ]
        assert acts[-1].actor_pk == player.pk


def test_generator_only_offers_changeable_battles_and_rechecks_the_selection(
    client,
    campaign,
    upcoming,
    player,
    opponent,
    onlooker,
    gang_type,
):
    from uuid import uuid4

    past = battle_on(
        client, campaign, gang_type, today() - timedelta(days=1), player, opponent
    )
    other = battle_on(client, campaign, gang_type, today(), opponent, onlooker)
    recorded = battle_on(client, campaign, gang_type, today(), player, opponent)
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.record_outcome(
            recorded, revision=recorded.revision, result=Battle.Result.DRAW, winners=[]
        )
    client.force_login(player)
    headers = {"HTTP_ACCEPT": "application/json"}
    args = {"deployment": 2, "campaign": str(campaign.pk), "dialog": "save"}
    for path in [
        reverse("n26-generate-scenario"),
        reverse("n26-scenario-generator", args=[campaign.pk]),
    ]:
        dialog = client.get(path, args, **headers).json()["dialog"]
        assert [b["value"] for b in dialog["battles"]] == [str(upcoming.pk)]

    def send(battle):
        return client.post(
            dialog["action"],
            {
                "campaign": str(campaign.pk),
                "battle": str(battle.pk),
                "revision": battle.revision,
                "request_key": str(uuid4()),
                "deployment": "2",
            },
            **headers,
        )

    assert send(past).status_code == 409
    assert send(other).status_code == 409
    assert send(recorded).status_code == 409
    with campaign_operation(campaign, actor=campaign.owner) as op:
        op.record_outcome(
            upcoming, revision=upcoming.revision, result=Battle.Result.DRAW, winners=[]
        )
    assert send(upcoming).status_code == 409
    assert not campaign.events.filter(kind=CampaignEvent.Kind.SCENARIO_CHANGED).exists()
    assert client.get(path, args, **headers).json()["dialog"] is None
