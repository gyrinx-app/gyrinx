"""Battle pages, explicit results, permissions and fixed query growth."""

import json
from datetime import date
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.contrib.messages import get_messages
from django.db import connection
from django.test.utils import CaptureQueriesContext

from n26.core.campaigns import campaign_operation
from n26.core.crews import CrewSelection, save_crew
from n26.core.forms import BattleForm
from n26.core.models import Battle, CampaignEvent, Gang, LedgerEvent, Miniature
from n26.core.operations import operation
from n26.core.post_battle import start_report
from n26.core.reconcile import assert_reconciled
from n26.library.models import Profile
from n26.tests.sandbox.actions import (
    assign,
    create_wargear,
    create_weapon,
    found_campaign,
    found_gang,
    give_weapon,
    hire,
    join_campaign,
    modifier,
    op_adds_model,
    targets_model,
)
from n26.tests.test_react_helpers import island_props

pytestmark = pytest.mark.django_db


@pytest.fixture
def arbitrator(client):
    user = User.objects.create_user("arbitrator")
    client.force_login(user)
    return user


@pytest.fixture
def campaign(arbitrator, campaign_type):
    return found_campaign("Dust Falls", campaign_type, owner=arbitrator)


@pytest.fixture
def gang(arbitrator, gang_type, campaign):
    gang = found_gang("The Ashen Choir", gang_type, owner=arbitrator)
    join_campaign(gang, campaign)
    return gang


@pytest.fixture
def battle(campaign, arbitrator, gang):
    with campaign_operation(campaign, actor=arbitrator) as act:
        return act.record_battle(date(2026, 8, 3), [gang], scenario="Stand-off")


def address(campaign, battle, suffix=""):
    return f"/n26/campaigns/{campaign.pk}/battles/{battle.pk}/{suffix}"


def fields(gang=None, **changes):
    return {
        "scenario": "Stand-off",
        "date": "2026-08-03",
        "result": "not_recorded",
        "gangs": [str(gang.pk)] if gang else [],
        "winners": [],
    } | changes


@pytest.mark.parametrize(
    "result,expected",
    [
        ("not_recorded", "No outcome yet"),
        ("draw", "Draw"),
        ("winners", "Won by The Ashen Choir"),
    ],
)
def test_campaign_lists_battle_result_above_participating_gangs(
    client, campaign, battle, gang, result, expected
):
    battle.result = result
    battle.save(update_fields=["result"])
    if result == "winners":
        battle.winners.add(gang)
    response = client.get(f"/n26/campaigns/{campaign.pk}/")
    props = island_props(response, "campaign-recent-battles")
    line = props["lines"][0]
    assert line["href"] == address(campaign, battle)
    assert line["title"] == "Stand-off"
    assert line["dateIso"] == "2026-08-03"
    assert line["result"] == expected
    assert gang.name in [gang_line["name"] for gang_line in line["gangs"]]
    assert any(gang_line["won"] for gang_line in line["gangs"]) == (result == "winners")


class TestBattleForm:
    """A new battle has no outcome; the outcome is recorded by editing it."""

    def test_a_new_battle_requires_a_date_and_allows_an_optional_name(self):
        form = BattleForm({}, playing=Gang.objects.none())
        assert not form.is_valid()
        assert set(form.errors) == {"date"}
        assert "result" not in form.fields
        assert "winners" not in form.fields

    def test_editing_requires_an_explicit_outcome(self, battle):
        form = BattleForm({}, playing=Gang.objects.none(), battle=battle)
        assert not form.is_valid()
        assert {"scenario", "date", "result"} <= set(form.errors)

    @pytest.mark.parametrize(
        "result,winners", [("draw", True), ("not_recorded", True), ("winners", False)]
    )
    def test_result_matches_winners(self, gang, battle, result, winners):
        form = BattleForm(
            fields(
                gang,
                result=result,
                winners=[str(gang.pk)] if winners else [],
                revision=0,
            ),
            playing=Gang.objects.all(),
            battle=battle,
        )
        assert not form.is_valid()
        assert "winners" in form.errors

    def test_winner_is_a_participant(self, gang, battle):
        form = BattleForm(
            fields(result="winners", winners=[str(gang.pk)], revision=0),
            playing=Gang.objects.all(),
            battle=battle,
        )
        assert not form.is_valid()
        assert "Every winner must be a participant." in form.errors["winners"]

    def test_outside_gang_is_not_a_choice(self, gang, battle):
        form = BattleForm(
            fields(gang, result="winners", winners=[str(gang.pk)], revision=0),
            playing=Gang.objects.none(),
            battle=battle,
        )
        assert not form.is_valid()
        assert set(form.errors) == {"gangs", "winners"}


class TestBattlePages:
    def test_a_pet_saved_as_a_crew_member_is_not_counted(
        self,
        client,
        campaign,
        battle,
        gang,
        arbitrator,
        default_pack,
        make_profile,
        person_type,
        gang_type,
    ):
        owner = hire(gang, make_profile("Gunner"), "Mara", paid=20)
        save_crew(
            battle=battle,
            gang=gang,
            actor=arbitrator,
            revision=0,
            selections=[CrewSelection(str(owner.pk), "starting")],
            confirm=True,
        )
        profile = Profile.objects.create(
            name="Cyber-mastiff", profile_type=person_type, gang_type=gang_type
        )
        wargear = create_wargear("Cyber-mastiff (pet)")
        modifier(
            "Cyber-mastiff wargear brings a pet",
            targets_model(),
            op_adds_model(profile),
            carried_by=wargear,
        )
        assign(wargear, miniature=owner, actor=arbitrator)
        pet = Miniature.objects.get(name="Cyber-mastiff", membership__gang=gang)
        battle.crews.get().members.create(
            miniature=pet,
            miniature_name=pet.name,
            role="starting",
            card_name="Full equipment",
            rating=40,
        )

        crew = client.get(address(campaign, battle)).context["participants"][0].crew
        assert crew.starting_count == 1
        assert crew.starting_rating == 20

    @pytest.mark.parametrize("reader", [False, True])
    def test_confirmed_crew_shows_starting_and_reinforcement_ratings_separately(
        self,
        client,
        campaign,
        battle,
        gang,
        arbitrator,
        default_pack,
        make_profile,
        reader,
    ):
        profile = make_profile("Gunner")
        starting = hire(gang, profile, "Mara", paid=20)
        reserve = hire(gang, profile, "Nell", paid=35)
        save_crew(
            battle=battle,
            gang=gang,
            actor=arbitrator,
            revision=0,
            selections=[
                CrewSelection(str(starting.pk), "starting"),
                CrewSelection(str(reserve.pk), "reserve"),
            ],
            confirm=True,
        )
        give_weapon(starting, create_weapon("Autogun"), paid=15)
        if reader:
            client.force_login(User.objects.create_user("spectator"))

        response = client.get(address(campaign, battle))
        crew = response.context["participants"][0].crew
        assert crew.starting_rating == 20
        assert crew.reserve_rating == 35
        assert crew.starting_count == 1
        assert crew.reserve_count == 1
        saved = island_props(response, "battle-detail")["participants"][0]["crew"]
        assert saved["startingRating"] == 20
        assert saved["reserveRating"] == 35
        assert saved["starting"] == saved["reserve"] == 1
        assert_reconciled(gang)

    def test_zero_rating_is_shown_for_a_confirmed_crew(
        self, client, campaign, battle, gang, arbitrator, default_pack, make_profile
    ):
        model = hire(gang, make_profile("Gunner"), "Mara")
        save_crew(
            battle=battle,
            gang=gang,
            actor=arbitrator,
            revision=0,
            selections=[CrewSelection(str(model.pk), "starting")],
            confirm=True,
        )
        detail = island_props(client.get(address(campaign, battle)), "battle-detail")
        crew = detail["participants"][0]["crew"]
        assert crew["startingRating"] == 0
        assert crew["reserve"] == 0

    def test_draft_crew_rating_is_not_published(
        self, client, campaign, battle, gang, arbitrator, default_pack, make_profile
    ):
        model = hire(gang, make_profile("Gunner"), "Mara", paid=65)
        save_crew(
            battle=battle,
            gang=gang,
            actor=arbitrator,
            revision=0,
            selections=[CrewSelection(str(model.pk), "starting")],
        )
        client.force_login(User.objects.create_user("spectator"))
        detail = island_props(client.get(address(campaign, battle)), "battle-detail")
        assert detail["participants"][0]["hasCrew"]
        assert detail["participants"][0]["crew"] is None
        assert_reconciled(gang)

    def test_participant_actions_and_recorded_by_have_no_extra_footer_explanation(
        self, client, campaign, battle
    ):
        response = client.get(address(campaign, battle))
        detail = island_props(response, "battle-detail")
        assert detail["participants"][0]["report"]["label"] == "Record results"
        assert detail["participants"][0]["crew"] is None
        assert detail["recorded"]["actor"]["name"] == "arbitrator"
        assert detail["recorded"]["date"]
        assert detail["archiveHref"] == address(campaign, battle, "remove/")

    def test_own_gang_first_with_shared_colour_and_type_flair(
        self, client, campaign, battle, gang, gang_type, arbitrator, monkeypatch
    ):
        opponent = found_gang(
            "A rival gang", gang_type, owner=User.objects.create_user("rival")
        )
        join_campaign(opponent, campaign)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.edit_battle(
                battle,
                scenario=battle.scenario,
                date=battle.date,
                gangs=[opponent, gang],
                result=battle.result,
                winners=[],
                revision=battle.revision,
            )
        gang.colour = "amber"
        gang.save(update_fields=["colour"])
        monkeypatch.setattr(
            "n26.library.models.gang_type.read_artwork",
            lambda _: '<svg viewBox="0 0 16 16"><path d="M0 0h16v16H0z"/></svg>',
        )

        response = client.get(address(campaign, battle))
        assert response.context["participants"][0].id == str(gang.pk)
        first = island_props(response, "battle-detail")["participants"][0]
        assert first["name"] == gang.name
        assert first["artwork"]
        assert "--color-amber-500" in first["colour"]

    def test_full_campaign_log_links_to_older_battle(self, client, campaign, battle):
        props = island_props(
            client.get(f"/n26/campaigns/{campaign.pk}/log/"),
            "campaign-log",
        )
        hrefs = [
            span["href"]
            for day in props["days"]
            for act in day["acts"]
            for span in act["spans"]
        ]
        assert address(campaign, battle) in hrefs

    def test_create_redirects_to_permanent_detail(self, client, campaign, gang):
        response = client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/", fields(gang)
        )
        battle = Battle.objects.get(campaign=campaign)
        assert response.url == address(campaign, battle)
        response = client.get(response.url)
        assert response.status_code == 200
        detail = island_props(response, "battle-detail")
        assert detail["title"] == "Stand-off"
        assert detail["resultLabel"] == "Not recorded"
        assert detail["editHref"] == address(campaign, battle, "edit/")
        assert detail["outcome"]["action"] == address(campaign, battle, "outcome/")

    def test_create_ignores_an_outcome_sent_with_it(self, client, campaign, gang):
        client.post(
            f"/n26/campaigns/{campaign.pk}/battles/new/",
            fields(gang, result="winners", winners=[str(gang.pk)]),
        )
        battle = Battle.objects.get(campaign=campaign)
        assert battle.result == Battle.Result.NOT_RECORDED
        assert not battle.winners.exists()

    def test_the_add_page_offers_no_outcome(self, client, campaign):
        drawn = client.get(f"/n26/campaigns/{campaign.pk}/battles/new/")
        assert drawn.status_code == 200
        assert 'name="result"' not in drawn.content.decode()
        assert 'name="winners"' not in drawn.content.decode()

    def test_legacy_detail_and_campaign_do_not_invent_results(self, client, campaign):
        legacy = Battle.objects.create(campaign=campaign, date=date(2026, 8, 3))
        detail = island_props(client.get(address(campaign, legacy)), "battle-detail")
        assert detail["title"] == "Battle on 3 Aug 2026"
        assert not any(detail["scenario"]["rolls"].values())
        assert detail["resultLabel"] == "Not recorded"
        campaign_page = client.get(f"/n26/campaigns/{campaign.pk}/")
        props = island_props(campaign_page, "campaign-recent-battles")
        assert props["lines"][0]["href"] == address(campaign, legacy)
        assert props["lines"][0]["result"] == "No outcome yet"
        assert not any(gang["won"] for gang in props["lines"][0]["gangs"])
        assert props["lines"][0]["result"] != "Draw"

    def test_campaign_battles_mark_winners_and_draws(
        self, client, campaign, arbitrator, gang
    ):
        with campaign_operation(campaign, actor=arbitrator) as act:
            won = act.record_battle(
                date(2026, 8, 4),
                [gang],
                scenario="Ambush",
                result="winners",
                winners=[gang],
            )
            act.record_battle(
                date(2026, 8, 5), [gang], scenario="Sabotage", result="draw"
            )
        campaign_page = client.get(f"/n26/campaigns/{campaign.pk}/")
        props = island_props(campaign_page, "campaign-recent-battles")
        results = {line["title"]: line for line in props["lines"]}
        assert results["Ambush"]["result"] == "Won by The Ashen Choir"
        assert sum(gang["won"] for gang in results["Ambush"]["gangs"]) == 1
        assert results["Sabotage"]["result"] == "Draw"
        assert results["Ambush"]["href"] == address(campaign, won)

    def test_edit_records_result_without_gang_changes(
        self, client, campaign, battle, gang
    ):
        before = LedgerEvent.objects.count()
        response = client.post(
            address(campaign, battle, "edit/"),
            fields(
                gang,
                scenario="Ambush",
                result="winners",
                winners=[str(gang.pk)],
                revision=0,
            ),
        )
        assert response.status_code == 302
        battle.refresh_from_db()
        assert battle.scenario == "Ambush"
        assert battle.result == "winners"
        assert list(battle.winners.all()) == [gang]
        assert LedgerEvent.objects.count() == before
        assert "Won by The Ashen Choir" in client.get(response.url).content.decode()

    def test_invalid_form_preserves_choices(self, client, campaign, battle, gang):
        response = client.post(
            address(campaign, battle, "edit/"),
            fields(gang, result="draw", winners=[str(gang.pk)], revision=0),
        )
        assert response.status_code == 200
        form = response.context["form"]
        assert "winners" in form.errors
        assert list(form["gangs"])[0].data["selected"]
        assert list(form["winners"])[0].data["selected"]
        values = response.context["battle_editor"]["values"]
        assert json.loads(values["gangs"]) == [str(gang.pk)]
        assert json.loads(values["winners"]) == [str(gang.pk)]
        battle.refresh_from_db()
        assert battle.result == "not_recorded"

    def test_stale_edit_is_explained_without_overwriting(
        self, client, campaign, battle, gang
    ):
        url = address(campaign, battle, "edit/")
        assert (
            client.post(url, fields(gang, scenario="Ambush", revision=0)).status_code
            == 302
        )
        response = client.post(url, fields(gang, scenario="Old edit", revision=0))
        assert response.status_code == 200
        assert "This battle changed." in response.content.decode()
        battle.refresh_from_db()
        assert battle.scenario == "Ambush"
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.BATTLE_EDITED).count() == 1
        )

    def test_edit_keeps_departed_participant_selectable(
        self, client, campaign, battle, gang, arbitrator
    ):
        with operation(gang, actor=arbitrator) as op:
            op.leave_campaign()
        response = client.get(address(campaign, battle, "edit/"))
        assert gang in response.context["form"].fields["gangs"].queryset
        response = client.post(
            address(campaign, battle, "edit/"),
            fields(gang, result="winners", winners=[str(gang.pk)], revision=0),
        )
        assert response.status_code == 302

    def test_attributed_history_is_preserved_when_archiving(
        self, client, campaign, battle, gang
    ):
        event = LedgerEvent.objects.create(
            gang=gang, campaign=campaign, battle=battle, kind=LedgerEvent.Kind.ADDED
        )
        url = address(campaign, battle, "remove/")
        assert url in client.get(address(campaign, battle)).content.decode()
        props = island_props(client.get(url), "battle-detail")
        assert props["task"] == "archive"
        assert props["archiveHref"] == url
        assert props["campaign"] == campaign.name
        response = client.post(url, {"revision": battle.revision}, follow=True)
        assert response.status_code == 200
        battle.refresh_from_db()
        event.refresh_from_db()
        assert battle.archived
        assert event.battle_id == battle.pk

    def test_remove_confirmation_posts_its_reviewed_version(
        self, client, campaign, battle
    ):
        url = address(campaign, battle, "remove/")
        props = island_props(client.get(url), "battle-detail")
        revision = props["revision"]
        assert revision == battle.revision
        assert client.post(url, {"revision": revision}).status_code == 302
        assert Battle.objects.get(pk=battle.pk).archived

    def test_an_old_removal_form_cannot_delete_newer_battle_details(
        self, client, campaign, battle, gang
    ):
        url = address(campaign, battle, "remove/")
        props = island_props(client.get(url), "battle-detail")
        revision = props["revision"]
        assert (
            client.post(
                address(campaign, battle, "edit/"),
                fields(gang, scenario="Ambush", revision=revision),
            ).status_code
            == 302
        )
        response = client.post(url, {"revision": revision}, follow=True)
        assert "This battle changed." in response.content.decode()
        assert "before archiving it" in response.content.decode()
        battle.refresh_from_db()
        assert battle.scenario == "Ambush"
        assert battle.revision == int(revision) + 1
        assert not campaign.events.filter(
            kind=CampaignEvent.Kind.BATTLE_ARCHIVED
        ).exists()

    @pytest.mark.parametrize("data", [{}, {"revision": ""}, {"revision": "bad"}])
    def test_removal_requires_a_valid_confirmation_version(
        self, client, campaign, battle, data
    ):
        response = client.post(address(campaign, battle, "remove/"), data, follow=True)
        assert "version is missing or invalid" in response.content.decode()
        assert Battle.objects.filter(pk=battle.pk).exists()

    @pytest.mark.parametrize("record", ["crew", "report"])
    def test_saved_crews_and_reports_are_preserved_when_archiving(
        self, client, campaign, battle, gang, arbitrator, record
    ):
        if record == "crew":
            save_crew(
                battle=battle, gang=gang, actor=arbitrator, revision=0, selections=[]
            )
            saved = battle.crews.get()
        else:
            saved = start_report(
                gang, battle=battle, actor=arbitrator, request_key=uuid4()
            )
        url = address(campaign, battle, "remove/")
        assert island_props(client.get(url), "battle-detail")["task"] == "archive"
        assert client.post(url, {"revision": battle.revision}).status_code == 302
        battle.refresh_from_db()
        saved.refresh_from_db()
        assert battle.archived
        assert saved.battle_id == battle.pk


class TestBattlePermissions:
    def test_non_owner_can_read_but_cannot_administer(
        self, client, campaign, battle, gang
    ):
        player = User.objects.create_user("player")
        client.force_login(player)
        page = client.get(address(campaign, battle))
        assert page.status_code == 200
        drawn = page.content.decode()
        detail = island_props(page, "battle-detail")
        assert not detail["editHref"]
        assert not detail["archiveHref"]
        assert not detail["canRestore"]
        assert f"/n26/gangs/{gang.pk}/history/" not in drawn
        for url in (
            address(campaign, battle, "edit/"),
            address(campaign, battle, "remove/"),
            f"/n26/campaigns/{campaign.pk}/battles/new/",
        ):
            assert client.get(url).status_code == 404
            assert client.post(url, fields(gang, revision=0)).status_code == 404

    def test_gang_history_link_is_omitted_for_its_owner_too(
        self, client, campaign, battle, gang
    ):
        drawn = client.get(address(campaign, battle)).content.decode()
        assert f"/n26/gangs/{gang.pk}/history/" not in drawn

    @pytest.mark.parametrize("suffix", ["", "edit/", "remove/"])
    def test_foreign_or_invalid_battle_is_404(
        self, client, campaign, battle, campaign_type, arbitrator, suffix
    ):
        foreign = found_campaign("Elsewhere", campaign_type, owner=arbitrator)
        for url in (
            address(foreign, battle, suffix),
            f"/n26/campaigns/{campaign.pk}/battles/not-an-id/{suffix}",
        ):
            assert client.get(url).status_code == 404
            assert client.post(url, fields(revision=0)).status_code == 404

    def test_anonymous_reader_is_asked_to_sign_in(self, client, campaign, battle):
        client.logout()
        response = client.get(address(campaign, battle))
        assert response.status_code == 302
        assert "/accounts/login/" in response["Location"]


class TestInlineBattleEditor:
    def read(self, client, url):
        response = client.get(url, HTTP_ACCEPT="application/json")
        assert response.status_code == 200
        assert "Accept" in response["Vary"]
        assert "no-store" in response["Cache-Control"]
        return response.json()

    def test_record_and_read_the_battle_as_a_player(
        self, client, campaign, arbitrator, gang, endpoint_result
    ):
        player = User.objects.create_user("player")
        url = f"/n26/campaigns/{campaign.pk}/battles/new/"
        client.force_login(player)
        assert client.get(url, HTTP_ACCEPT="application/json").status_code == 404
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.invite(player)
        with campaign_operation(campaign, actor=player) as act:
            act.answer_invitation(player, accepted=True)
        editor = self.read(client, url)
        assert editor["action"] == url
        assert not editor["detailKey"]
        assert editor["csrfToken"]
        assert editor["scenario"] is not None
        values = {
            **editor["values"],
            "date": "2026-08-03",
            "scenario": "The Toll Gate",
            "gangs": json.dumps([str(gang.pk)]),
        }
        command = editor["commandHref"] + "?inline=1"
        first = client.post(command, values)
        assert first.status_code == 200
        receipt = endpoint_result(first)
        battle = Battle.objects.get(campaign=campaign)
        detail = self.read(client, receipt["nextUrl"])
        assert receipt == {
            "requestKey": values["request_key"],
            "editorKey": editor["recoveryKey"],
            "nextUrl": address(campaign, battle),
            "detailKey": detail["recoveryKey"],
            "version": battle.revision,
            "message": "Battle saved.",
            "replayed": False,
        }
        assert detail["title"] == "The Toll Gate"
        assert [p["id"] for p in detail["participants"]] == [str(gang.pk)]
        assert not detail["editHref"] and not detail["editorKey"]
        assert not list(get_messages(first.wsgi_request))
        assert client.post(command, values).json() == {**receipt, "replayed": True}
        assert (
            client.post(command, {**values, "scenario": "Another"}).status_code == 422
        )
        assert Battle.objects.filter(campaign=campaign).count() == 1
        assert battle.commands.count() == 1
        edit = address(campaign, battle, "edit/")
        assert client.get(edit, HTTP_ACCEPT="application/json").status_code == 404
        assert client.post(edit + "save/?inline=1", values).status_code == 404
        client.logout()
        assert client.post(command, values).status_code == 401

    def test_edit_and_review_the_current_battle(
        self, client, campaign, battle, gang, endpoint_result
    ):
        details = address(campaign, battle)
        page = self.read(client, details)
        editor = self.read(client, page["editHref"])
        assert editor["recoveryKey"] == page["editorKey"]
        assert editor["detailKey"] == page["recoveryKey"]
        assert editor["pageTitle"] == "Edit Stand-off"
        assert editor["back"] == details
        values = {**editor["values"], "result": "winners"}
        command = editor["commandHref"] + "?inline=1"
        invalid = client.post(command, values)
        assert invalid.status_code == 422
        assert invalid.json()["errors"] == {
            "winners": ["Select at least one winning gang."]
        }
        assert not battle.commands.exists()
        values["winners"] = json.dumps([str(gang.pk)])
        first = client.post(command, values)
        assert first.status_code == 200
        receipt = endpoint_result(first)
        assert receipt["editorKey"] == editor["recoveryKey"]
        assert receipt["detailKey"] == page["recoveryKey"]
        assert receipt["requestKey"] == values["request_key"]
        assert receipt["version"] == page["revision"] + 1
        assert not receipt["replayed"]
        assert not list(get_messages(first.wsgi_request))
        winner = self.read(client, receipt["nextUrl"])
        assert winner["resultLabel"] == "Won by The Ashen Choir"
        assert winner["revision"] == receipt["version"]
        current = self.read(client, winner["editHref"])
        assert current["values"]["request_key"] != receipt["requestKey"]
        changed = client.post(command, {**current["values"], "scenario": "Breakout"})
        assert changed.json()["version"] == receipt["version"] + 1
        replay = client.post(command, values)
        assert replay.json() == {**receipt, "replayed": True}
        assert self.read(client, replay.json()["nextUrl"])["title"] == "Breakout"
        stale = client.post(command, {**values, "request_key": str(uuid4())})
        assert stale.status_code == 409
        assert stale.json()["current"]["scenario"] == "Breakout"
        assert battle.commands.count() == 2

    def test_legacy_command_still_queues_one_message(self, client, campaign, battle):
        page = self.read(client, address(campaign, battle, "edit/"))
        response = client.post(page["commandHref"], page["values"])
        assert response.json() == {"nextUrl": page["back"]}
        self.read(client, page["back"])
        self.read(client, page["action"])
        replay = client.post(page["commandHref"] + "?inline=1", page["values"])
        assert replay.json()["replayed"]
        assert [str(m) for m in get_messages(replay.wsgi_request)] == ["Battle saved."]
        assert battle.commands.count() == 1


class TestBattleQueryGrowth:
    def test_more_saved_crews_and_members_add_no_queries(
        self,
        client,
        campaign,
        battle,
        gang,
        gang_type,
        arbitrator,
        default_pack,
        make_profile,
    ):
        profile = make_profile("Gunner")

        def select_crew(playing, count):
            models = [
                hire(playing, profile, f"Gunner {index}", paid=20)
                for index in range(count)
            ]
            save_crew(
                battle=battle,
                gang=playing,
                actor=arbitrator,
                revision=0,
                selections=[
                    CrewSelection(
                        str(model.pk), "starting" if index == 0 else "reserve"
                    )
                    for index, model in enumerate(models)
                ],
                confirm=True,
            )
            assert_reconciled(playing)

        select_crew(gang, 1)
        url = address(campaign, battle)
        client.get(url)
        with CaptureQueriesContext(connection) as few:
            assert client.get(url).status_code == 200
        for index in range(3):
            extra = found_gang(f"Gang {index}", gang_type, owner=arbitrator)
            join_campaign(extra, campaign)
            battle.gangs.add(extra)
            select_crew(extra, 3)
        with CaptureQueriesContext(connection) as many:
            response = client.get(url)
            assert response.status_code == 200
        assert len(many) == len(few)
        assert sorted(
            (p.crew.starting_rating, p.crew.reserve_rating)
            for p in response.context["participants"]
        ) == [
            (20, 0),
            (20, 40),
            (20, 40),
            (20, 40),
        ]

    @pytest.mark.parametrize(
        "screen",
        ["detail", "json", "edit", "create", "campaign", "edit_json", "create_json"],
    )
    def test_participants_and_winners_add_no_queries(
        self, client, campaign, battle, gang, gang_type, arbitrator, screen
    ):
        urls = {
            "detail": address(campaign, battle),
            "json": address(campaign, battle),
            "edit": address(campaign, battle, "edit/"),
            "create": f"/n26/campaigns/{campaign.pk}/battles/new/",
            "campaign": f"/n26/campaigns/{campaign.pk}/",
        }
        battle.result = "winners"
        battle.save(update_fields=["result"])
        battle.winners.add(gang)
        url = urls[screen.removesuffix("_json")]
        headers = {"HTTP_ACCEPT": "application/json"} if screen.endswith("json") else {}
        client.get(url, **headers)
        with CaptureQueriesContext(connection) as few:
            assert client.get(url, **headers).status_code == 200
        for index in range(3):
            extra = found_gang(f"Gang {index}", gang_type, owner=arbitrator)
            join_campaign(extra, campaign)
            battle.gangs.add(extra)
            battle.winners.add(extra)
        with CaptureQueriesContext(connection) as many:
            response = client.get(url, **headers)
            assert response.status_code == 200
        if screen == "json":
            assert len(response.json()["participants"]) == 4
            assert all(row["winner"] for row in response.json()["participants"])
        if screen.endswith("_json"):
            assert len(response.json()["choices"]["gangs"]) == 4
        assert len(many) == len(few)

    def test_campaign_battle_rows_add_no_queries(
        self, client, campaign, battle, gang, arbitrator
    ):
        url = f"/n26/campaigns/{campaign.pk}/"
        client.get(url)
        with CaptureQueriesContext(connection) as few:
            assert client.get(url).status_code == 200
        with campaign_operation(campaign, actor=arbitrator) as act:
            for day in range(4, 8):
                act.record_battle(
                    date(2026, 8, day),
                    [gang],
                    scenario="Stand-off",
                    result="winners",
                    winners=[gang],
                )
        with CaptureQueriesContext(connection) as many:
            assert client.get(url).status_code == 200
        assert len(many) == len(few)


class TestArchivedBattles:
    def test_archived_list_paginates_without_listing_active_battles(
        self, client, campaign, battle, arbitrator
    ):
        from django.urls import reverse

        with campaign_operation(campaign, actor=arbitrator) as act:
            for i in range(31):
                archived = act.record_battle(
                    battle.date, scenario=f"Cancelled battle {i}"
                )
                act.remove_battle(archived, revision=0)
        url = reverse("n26-campaign-archived-battles", args=[campaign.pk])
        first = client.get(url)
        assert first.context["page"].paginator.count == 31
        assert len(first.context["page"]) == 30
        second = client.get(url, {"page": 2})
        assert len(second.context["page"]) == 1
        assert "Page 2 of 2" in second.content.decode()
        assert "pagination.label" not in second.content.decode()
        assert battle not in first.context["page"]
        assert battle not in second.context["page"]

    def test_archiving_and_restoring_refresh_saved_crews_and_reports(
        self, client, campaign, battle, gang, arbitrator, endpoint_result
    ):
        url = address(campaign, battle)
        save_crew(battle=battle, gang=gang, actor=arbitrator, revision=0, selections=[])
        report = start_report(
            gang, battle=battle, actor=arbitrator, request_key=uuid4()
        )
        history = LedgerEvent.objects.count()
        page = client.get(url, HTTP_ACCEPT="application/json").json()
        data = {
            "action": "archive",
            "request_key": page["requestKey"],
            "revision": page["revision"],
        }
        saved = endpoint_result(client.post(url, data))
        archived = saved["page"]
        assert archived["canRestore"] and archived["archived"]
        assert archived["outcome"] is None and archived["scenario"] is None
        row = archived["participants"][0]
        assert row["hasCrew"] and not row["editCrew"] and row["report"] is None
        assert client.post(url, data).json()["replayed"]
        restore = {
            "action": "restore",
            "request_key": archived["requestKey"],
            "revision": archived["revision"],
        }
        result = endpoint_result(client.post(url, restore))
        current = result["page"]
        assert not current["archived"] and current["outcome"] and current["scenario"]
        assert current["revision"] == page["revision"] + 2
        assert current["participants"][0]["editCrew"]
        assert current["participants"][0]["report"]["label"] == "Continue draft"
        assert client.post(url, restore).json()["replayed"]
        late = client.post(url, data).json()
        assert late["replayed"] and not late["page"]["archived"]
        assert late["version"] == archived["revision"]
        assert (
            client.post(url, {**data, "request_key": current["requestKey"]}).status_code
            == 409
        )
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.BATTLE_ARCHIVED).count() == 1
        )
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.BATTLE_RESTORED).count() == 1
        )
        assert LedgerEvent.objects.count() == history
        assert battle.crews.get().gang_id == gang.pk
        report.refresh_from_db()
        assert report.battle_id == battle.pk

    def test_archive_hides_the_battle_and_restore_returns_it(
        self, client, campaign, battle, gang, arbitrator
    ):
        from django.urls import reverse

        from n26.core.models import Campaign
        from n26.core.views.campaigns import _unfinished_battles, campaign_rows

        draft = start_report(gang, battle=battle, actor=arbitrator, request_key=uuid4())
        with campaign_operation(campaign, actor=arbitrator) as act:
            archived = act.remove_battle(battle, revision=battle.revision)
        campaign_url = reverse("n26-campaign", args=[campaign.pk])
        page = client.get(campaign_url)
        assert island_props(page, "campaign-recent-battles")["lines"] == []
        assert page.context["sheet"].battles_fought == 0
        assert (
            campaign_rows(Campaign.objects.filter(pk=campaign.pk))[0].battle_count == 0
        )
        reports = client.get(reverse("n26-gang-post-battle", args=[gang.pk]))
        assert not reports.context["campaign_entries"]
        assert _unfinished_battles(campaign, [gang.pk]) == ([], [])
        archive_url = reverse("n26-campaign-archived-battles", args=[campaign.pk])
        assert list(client.get(archive_url).context["page"]) == [archived]
        detail = client.get(address(campaign, battle))
        props = island_props(detail, "battle-detail")
        assert props["archived"] and props["canRestore"]
        assert not props["editHref"]
        assert props["participants"][0]["report"] is None
        assert (
            client.get(reverse("n26-post-battle-editor", args=[draft.pk])).status_code
            == 404
        )
        restore = reverse("n26-campaign-restore-battle", args=[campaign.pk, battle.pk])
        assert client.get(restore).status_code == 405
        assert client.post(restore, {"revision": archived.revision}).status_code == 302
        restored = Battle.objects.get(pk=battle.pk)
        assert not restored.archived
        assert restored.archived_at is None
        assert restored.revision == archived.revision + 1
        restored_page = client.get(campaign_url)
        assert [
            line["href"]
            for line in island_props(restored_page, "campaign-recent-battles")["lines"]
        ] == [address(campaign, restored)]
        assert not client.get(archive_url).context["page"]
        assert (
            client.get(reverse("n26-post-battle-editor", args=[draft.pk])).status_code
            == 200
        )
        assert draft.battle_id == restored.pk

    def test_archive_and_restore_are_idempotent_and_invalidate_old_forms(
        self, campaign, battle, arbitrator, gang
    ):
        from n26.core.operations import Refusal

        with campaign_operation(campaign, actor=arbitrator) as act:
            archived = act.remove_battle(battle, revision=0)
            retried = act.remove_battle(battle, revision=0)
        assert retried.archived_at == archived.archived_at
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.BATTLE_ARCHIVED).count() == 1
        )
        with pytest.raises(Refusal, match="changed.*restoring"):
            with campaign_operation(campaign, actor=arbitrator) as act:
                act.restore_battle(battle, revision=0)
        with campaign_operation(campaign, actor=arbitrator) as act:
            restored = act.restore_battle(archived, revision=archived.revision)
            retried = act.restore_battle(archived, revision=archived.revision)
        assert restored.revision == retried.revision == 2
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.BATTLE_RESTORED).count() == 1
        )
        with pytest.raises(Refusal, match="changed"):
            with campaign_operation(campaign, actor=arbitrator) as act:
                act.edit_battle(
                    battle,
                    scenario="Ambush",
                    date=battle.date,
                    gangs=[gang],
                    result="draw",
                    winners=[],
                    revision=0,
                )
        with pytest.raises(Refusal, match="changed"):
            with campaign_operation(campaign, actor=arbitrator) as act:
                act.remove_battle(battle, revision=0)

    def test_open_forms_cannot_change_an_archived_battle(
        self, client, campaign, battle, gang, arbitrator
    ):
        from django.urls import reverse

        from n26.core.operations import Refusal
        from n26.core.post_battle import apply_report, save_draft, start_correction

        draft = start_report(gang, battle=battle, actor=arbitrator, request_key=uuid4())
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.remove_battle(battle, revision=battle.revision)
        # Call with objects read before archiving, as a form opened in another tab would.
        with pytest.raises(Refusal, match="archived"):
            save_crew(
                battle=battle, gang=gang, actor=arbitrator, revision=0, selections=[]
            )
        with pytest.raises(Refusal, match="archived"):
            start_report(gang, battle=battle, actor=arbitrator, request_key=uuid4())
        with pytest.raises(Refusal, match="archived"):
            save_draft(
                draft,
                actor=arbitrator,
                generation=draft.generation,
                revision=0,
                payload={},
            )
        with pytest.raises(Refusal, match="archived"):
            start_correction(draft, actor=arbitrator)
        with pytest.raises(Refusal, match="archived"):
            apply_report(
                draft,
                actor=arbitrator,
                generation=draft.generation,
                revision=0,
                submission_key=uuid4(),
                review="",
            )
        refused = client.post(address(campaign, battle, "edit/"), fields(gang))
        assert refused.status_code == 200
        assert "archived" in " ".join(
            refused.context["battle_editor"]["errors"]["__all__"]
        )
        assert (
            client.post(
                reverse("n26-battle-crew", args=[campaign.pk, battle.pk, gang.pk]), {}
            ).status_code
            == 404
        )
        assert (
            client.post(
                reverse("n26-battle-report", args=[campaign.pk, battle.pk, gang.pk]),
                {"request_key": uuid4()},
            ).status_code
            == 404
        )
        assert (
            client.post(
                reverse("n26-post-battle-editor", args=[draft.pk]), {}
            ).status_code
            == 404
        )
        assert (
            client.post(
                reverse("n26-post-battle-correct", args=[draft.pk]), {}
            ).status_code
            == 404
        )

    def test_only_the_arbitrator_can_archive_restore_or_list_archived_battles(
        self, client, campaign, battle, arbitrator
    ):
        from django.urls import reverse

        from n26.core.operations import Refusal

        stranger = User.objects.create_user("stranger")
        client.force_login(stranger)
        for suffix in ["remove/", "restore/"]:
            assert (
                client.post(
                    address(campaign, battle, suffix), {"revision": 0}
                ).status_code
                == 404
            )
        assert (
            client.get(
                reverse("n26-campaign-archived-battles", args=[campaign.pk])
            ).status_code
            == 404
        )
        for action in ["remove_battle", "restore_battle"]:
            with pytest.raises(Refusal, match="Only the arbitrator"):
                with campaign_operation(campaign, actor=stranger) as act:
                    getattr(act, action)(battle, revision=0)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.remove_battle(battle, revision=0)
        assert client.get(address(campaign, battle)).status_code == 200
        detail = client.get(address(campaign, battle))
        assert not island_props(detail, "battle-detail")["canRestore"]

    def test_archived_list_has_no_query_growth_per_battle(
        self, client, campaign, battle, gang, arbitrator
    ):
        from django.urls import reverse

        def count():
            with CaptureQueriesContext(connection) as captured:
                response = client.get(url)
            assert response.status_code == 200
            return len(captured)

        with campaign_operation(campaign, actor=arbitrator) as act:
            act.remove_battle(battle, revision=battle.revision)
        url = reverse("n26-campaign-archived-battles", args=[campaign.pk])
        count()
        before = count()
        with campaign_operation(campaign, actor=arbitrator) as act:
            for i in range(4):
                extra = act.record_battle(
                    battle.date,
                    [gang],
                    scenario=f"Archived battle {i}",
                    result="winners",
                    winners=[gang],
                )
                act.remove_battle(extra, revision=extra.revision)
        assert count() <= before
        assert client.get(url).context["page"].paginator.count == 5


class TestCampaignBattlesPage:
    def url(self, campaign):
        return f"/n26/campaigns/{campaign.pk}/battles/"

    def titles(self, response):
        return [line.battle.title for line in response.context["lines"]]

    def test_lists_every_battle_but_archived_ones_newest_first(
        self, client, campaign, battle, gang, arbitrator
    ):
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.record_battle(date(2026, 8, 10), [gang], scenario="Ambush")
            gone = act.record_battle(date(2026, 8, 20), [gang], scenario="Gone")
            act.remove_battle(gone, revision=0)
        response = client.get(self.url(campaign))
        assert self.titles(response) == ["Ambush", "Stand-off"]
        props = island_props(response, "campaign-battles")
        assert address(campaign, battle) in [line["href"] for line in props["lines"]]
        assert props["summary"] == "2 of 2 battles"

    def test_sorts_by_gangs_and_filters_by_gang(
        self, client, campaign, battle, gang, gang_type, arbitrator
    ):
        other = found_gang("Rust Kings", gang_type, owner=arbitrator)
        join_campaign(other, campaign)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.record_battle(date(2026, 8, 1), [gang, other], scenario="Brawl")
            act.record_battle(date(2026, 8, 2), [other], scenario="Raid")

        response = client.get(self.url(campaign), {"sort": "-gangs"})
        assert self.titles(response)[0] == "Brawl"
        response = client.get(self.url(campaign), {"gang": str(other.pk)})
        assert self.titles(response) == ["Raid", "Brawl"]
        assert "2 of 3 battles" in response.content.decode()

    def test_names_each_gangs_player_and_sorts_by_them(
        self, client, campaign, battle, gang, gang_type, arbitrator
    ):
        zed = User.objects.create_user("zed")
        other = found_gang("Rust Kings", gang_type, owner=zed)
        join_campaign(other, campaign)
        with campaign_operation(campaign, actor=arbitrator) as act:
            act.record_battle(date(2026, 8, 9), [other], scenario="Raid")

        response = client.get(self.url(campaign), {"sort": "player"})
        assert self.titles(response) == ["Stand-off", "Raid"]
        from django.urls import reverse

        owners = [
            gang["owner"]["href"]
            for line in island_props(response, "campaign-battles")["lines"]
            for gang in line["gangs"]
            if gang["owner"]
        ]
        assert reverse("user-profile", args=["zed"]) in owners
        response = client.get(self.url(campaign), {"sort": "-player"})
        assert self.titles(response) == ["Raid", "Stand-off"]

    def test_refuses_an_unknown_sort(self, client, campaign, battle):
        response = client.get(self.url(campaign), {"sort": "secret"})
        assert response.status_code == 200
        assert response.context["sort"] == "-date"
        assert response.context["filters"].errors["sort"]

    def test_counts_saved_starting_crews(
        self, client, campaign, battle, gang, arbitrator, make_profile
    ):
        profile = make_profile("Gunner")
        models = [hire(gang, profile, f"Gunner {i}", paid=20) for i in range(3)]
        save_crew(
            battle=battle,
            gang=gang,
            actor=arbitrator,
            revision=0,
            selections=[
                CrewSelection(str(model.pk), "starting" if i < 2 else "reserve")
                for i, model in enumerate(models)
            ],
            confirm=True,
        )
        response = client.get(self.url(campaign))
        assert response.context["lines"][0].gangs[0].starting == 2
        gang_row = island_props(response, "campaign-battles")["lines"][0]["gangs"][0]
        assert gang_row["starting"] == 2

    def test_more_battles_add_no_queries(
        self, client, campaign, battle, gang, gang_type, arbitrator
    ):
        client.get(self.url(campaign))
        with CaptureQueriesContext(connection) as few:
            assert client.get(self.url(campaign)).status_code == 200
        with campaign_operation(campaign, actor=arbitrator) as act:
            for index in range(5):
                extra = found_gang(f"Gang {index}", gang_type, owner=arbitrator)
                join_campaign(extra, campaign)
                act.record_battle(
                    date(2026, 8, 5 + index), [gang, extra], scenario=f"Raid {index}"
                )
        with CaptureQueriesContext(connection) as many:
            assert client.get(self.url(campaign)).status_code == 200
        assert len(many) == len(few)
