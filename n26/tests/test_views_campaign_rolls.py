"""Players record dice on campaign pages without changing their gangs."""

from datetime import date
from unittest.mock import Mock
from uuid import uuid4

import pytest
from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.campaigns import campaign_operation
from n26.core.history import campaign_history
from n26.core.models import Battle, CampaignEvent, CampaignRoll, LedgerEvent
from n26.core.operations import Refusal
from n26.library.authoring import create_profile
from n26.library.models import Dice
from n26.tests.sandbox.actions import found_campaign, found_gang, hire, join_campaign

pytestmark = pytest.mark.django_db


@pytest.fixture
def campaign(client, campaign_type):
    owner = User.objects.create_user("arb")
    client.force_login(owner)
    return found_campaign("Dust Falls", campaign_type, owner=owner)


@pytest.fixture
def player(client, campaign):
    player = User.objects.create_user("player")
    with campaign_operation(campaign, actor=campaign.owner) as act:
        act.invite(player)
    with campaign_operation(campaign, actor=player) as act:
        act.answer_invitation(player, accepted=True)
    client.force_login(player)
    return player


def payload(**changes):
    return {
        "request_key": str(uuid4()),
        "reason": "Rare trade",
        "dice": "d6",
        "source": "generated",
        "modifier": "",
        **changes,
    }


def record_url(campaign):
    return reverse("n26-campaign-record-roll", args=[campaign.pk])


def roll_url(roll):
    return reverse("n26-campaign-roll", args=[roll.campaign_id, roll.pk])


JSON = {"HTTP_ACCEPT": "application/json"}


def note_payload(page, note):
    return {
        "request_key": page["requestKey"],
        "revision": page["revision"],
        "outcome": note,
    }


def test_live_roll(client, campaign, player, endpoint_result, monkeypatch):
    roller = Mock(side_effect=[51, 34])
    monkeypatch.setattr(Dice, "roll", roller)
    url = record_url(campaign)
    page = client.get(url, **JSON)
    assert "no-store" in page["Cache-Control"] and "Accept" in page["Vary"]
    current = page.json()
    assert current["kind"] == "new" and current["viewer"] == str(player.pk)
    data = payload(
        request_key=current["source"]["requestKey"],
        dice="d66",
        count="2",
        modifier="-1",
        modifier_application="each",
    )
    for _ in range(2):
        response = endpoint_result(client.post(url, data, **JSON))
        assert response["requestKey"] == data["request_key"]
        assert response["notice"] == "Dice roll recorded."
        saved = response["page"]
        roll = CampaignRoll.objects.get()
        assert saved["kind"] == "result" and saved["href"] == roll_url(roll)
        assert saved["faces"] == ["5", "1", "3", "4"]
        assert saved["total"] == 83
        assert saved["mayNote"] and saved["requestKey"] != data["request_key"]
    assert roller.call_count == 2
    assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
    next_page = client.get(saved["againUrl"], **JSON).json()
    assert next_page["href"] == saved["againUrl"]
    assert next_page["reason"]["value"] == data["reason"]
    assert next_page["dice"]["value"] == "d66"
    source = next_page["source"]
    assert source["requestKey"] != data["request_key"]
    assert source["count"] == "2" and source["modifier"] == "-1"
    assert source["modifierApplication"] == "each"
    assert source["source"] == "generated" and source["rolled"] == ""
    changed = client.post(url, {**data, "reason": "Other roll"}, **JSON)
    assert changed.status_code == 409
    assert changed.json()["recorded"] is False
    assert changed.json()["page"]["source"]["requestKey"] != data["request_key"]
    assert CampaignRoll.objects.count() == 1


def test_live_note(client, campaign, player, endpoint_result):
    data = payload(source="manual", rolled="7", count="2", modifier="2")
    original = client.post(record_url(campaign), data, **JSON).json()["page"]
    assert original["groups"] == [] and original["total"] == 9
    assert original["beforeModifier"] == "Total before modifier: 7"
    again = client.get(original["againUrl"], **JSON).json()
    assert again["source"]["rolled"] == "" and again["source"]["source"] == "manual"
    url = original["href"]
    note = note_payload(original, "  Bought a medkit.  ")
    for _ in range(2):
        response = endpoint_result(client.post(url, note, **JSON))
        assert response["requestKey"] == note["request_key"]
        saved = response["page"]
        assert saved["savedOutcome"] == saved["outcome"]["value"] == "Bought a medkit."
        assert saved["revision"] != original["revision"]
        assert saved["requestKey"] != note["request_key"]
        assert saved["href"] == url and saved["total"] == 9
    assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLL_NOTED).count() == 1
    for changed in [
        {**note, "outcome": "Different note"},
        {**note, "request_key": str(uuid4())},
        {"outcome": "No revision"},
    ]:
        refused = client.post(url, changed, **JSON)
        assert refused.status_code == 409
        assert refused.json()["page"]["savedOutcome"] == "Bought a medkit."
    cleared = endpoint_result(client.post(url, note_payload(saved, ""), **JSON))
    assert cleared["page"]["savedOutcome"] == ""
    assert cleared["notice"] == "Outcome note cleared."
    retry = client.post(url, note, **JSON)
    assert retry.status_code == 409 and retry.json()["page"]["savedOutcome"] == ""
    assert retry.json()["recorded"] is True
    assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLL_NOTED).count() == 2
    assert CampaignRoll.objects.get().outcome == ""


def test_live_errors_offer_a_new_key_and_never_write_on_replay(client, campaign):
    url = record_url(campaign)
    data = payload(reason=" ", count="", source="manual", dice="d66", rolled="0")
    error = client.post(url, data, **JSON)
    assert error.status_code == 422
    assert set(error.json()["errors"]) == {"reason", "count", "rolled"}
    key = error.json()["page"]["source"]["requestKey"]
    assert key and key != data["request_key"]
    assert error.json()["recorded"] is True
    assert client.post(url, data, **JSON).status_code == 422
    assert (
        client.post(url, payload(request_key=data["request_key"]), **JSON).status_code
        == 409
    )
    assert not campaign.dice_rolls.exists()
    saved = client.post(url, payload(request_key=key), **JSON).json()["page"]
    error = client.post(saved["href"], note_payload(saved, "a" * 513), **JSON)
    assert error.status_code == 422 and set(error.json()["errors"]) == {"outcome"}
    next_note = error.json()["page"]
    assert next_note["requestKey"] != saved["requestKey"]
    assert next_note["savedOutcome"] == ""
    assert (
        client.post(
            saved["href"], note_payload(next_note, "Corrected"), **JSON
        ).status_code
        == 200
    )


def test_live_commands_recheck_access_and_keep_results_read_only(
    client, campaign, player
):
    url, data = record_url(campaign), payload()
    page = client.post(url, data, **JSON).json()["page"]
    note = note_payload(page, "Still mine")
    client.force_login(campaign.owner)
    public = client.get(page["href"], **JSON).json()
    assert not public["mayNote"] and not public["requestKey"] and not public["againUrl"]
    assert client.get(page["againUrl"], **JSON).status_code == 404
    assert client.post(page["href"], note, **JSON).status_code == 404
    assert client.post(url, data, **JSON).status_code == 409
    assert client.get(url, {"again": "wrong"}, **JSON).status_code == 404
    with campaign_operation(campaign, actor=campaign.owner) as act:
        act.remove_player(campaign.participants.get(user=player))
    client.force_login(player)
    assert not client.get(page["href"], **JSON).json()["mayNote"]
    assert client.post(page["href"], note, **JSON).status_code == 404
    assert client.post(url, data, **JSON).status_code == 404
    client.logout()
    assert client.post(url, data, **JSON).status_code == 401
    assert client.post(page["href"], note, **JSON).status_code == 401
    assert CampaignRoll.objects.get().outcome == ""


def test_lost_roll_reply_after_a_battle_is_archived(client, campaign):
    with campaign_operation(campaign, actor=campaign.owner) as act:
        battle = act.record_battle(date(2026, 10, 2), scenario="Stand-off")
    url, data = record_url(campaign), payload(battle=str(battle.pk))
    saved = client.post(url, data, **JSON).json()["page"]
    assert client.get(saved["againUrl"], **JSON).json()["battle"]["value"] == str(
        battle.pk
    )
    remove = reverse("n26-campaign-remove-battle", args=[campaign.pk, battle.pk])
    assert client.post(remove, {"revision": battle.revision}).status_code == 302
    recovered = client.post(url, data, **JSON).json()["page"]
    assert recovered["href"] == saved["href"] and not recovered["mayNote"]
    assert (
        client.post(saved["href"], note_payload(saved, "Late"), **JSON).status_code
        == 404
    )
    again = client.get(saved["againUrl"], **JSON).json()
    assert again["warning"] and not again["battle"]["value"]
    assert campaign.dice_rolls.count() == 1


def test_repeat_roll_queries_are_flat_as_attribution_grows(
    client, campaign, gang_type, person_type, default_pack
):
    profile = create_profile("Ganger", person_type, gang_type)

    def add(index):
        gang = found_gang(f"Gang {index}", gang_type, owner=campaign.owner)
        join_campaign(gang, campaign)
        return gang, hire(gang, profile, f"Player {index}")

    gang, model = add(0)
    data = payload(gang=str(gang.pk), miniature=str(model.pk))
    saved = client.post(record_url(campaign), data, **JSON).json()["page"]
    url = saved["againUrl"]
    client.get(url, **JSON)

    def read(size):
        with CaptureQueriesContext(connection) as queries:
            page = client.get(url, **JSON).json()
        linked = page["attribution"]
        assert len(linked["models"]) == len(linked["gangs"]) == size
        assert (
            linked["gang"] == data["gang"] and linked["miniature"] == data["miniature"]
        )
        return len(queries)

    before = read(1)
    for index in range(1, 6):
        add(index)
    assert read(6) == before


@pytest.mark.django_db(transaction=True)
def test_simultaneous_outcome_edits_preserve_one_baseline(client, campaign, player):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from django.db import close_old_connections
    from django.test import Client

    saved = client.post(record_url(campaign), payload(), **JSON).json()["page"]
    ready = Barrier(2)

    def note(text):
        close_old_connections()
        try:
            tab = Client(HTTP_ACCEPT="application/json")
            tab.force_login(player)
            data = {**note_payload(saved, text), "request_key": str(uuid4())}
            ready.wait(timeout=10)
            response = tab.post(saved["href"], data)
            return response.status_code, response.json()["page"]["savedOutcome"]
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(note, ["Sold", "Kept"]))
    assert sorted(status for status, _ in results) == [200, 409]
    assert results[0][1] == results[1][1] == CampaignRoll.objects.get().outcome
    assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLL_NOTED).count() == 1


def test_outcome_revision_and_command_key_are_bound_to_the_roll(client, campaign):
    first, second = [
        client.post(record_url(campaign), payload(), **JSON).json()["page"]
        for _ in range(2)
    ]
    note = note_payload(first, "Saved on one roll")
    assert client.post(first["href"], note, **JSON).status_code == 200
    for field in ("request_key", "revision"):
        other = {**note_payload(second, note["outcome"]), field: note[field]}
        assert client.post(second["href"], other, **JSON).status_code == 409
    assert client.get(second["href"], **JSON).json()["savedOutcome"] == ""


def test_reject_invalid_roll_keys_and_cross_campaign_repeats(
    client, campaign, campaign_type
):
    url = record_url(campaign)
    for key in ("", "wrong", f" {uuid4()} "):
        result = client.post(url, payload(request_key=key), **JSON)
        assert result.status_code == 422 and "request_key" in result.json()["errors"]
    assert not campaign.dice_rolls.exists()
    saved = client.post(url, payload(), **JSON).json()["page"]
    other = found_campaign("Elsewhere", campaign_type, owner=campaign.owner)
    assert (
        client.get(
            record_url(other), {"again": str(campaign.dice_rolls.get().pk)}, **JSON
        ).status_code
        == 404
    )
    assert client.get(saved["againUrl"], **JSON).status_code == 200


class TestRecordingPages:
    def test_players_get_header_actions_and_dedicated_pages(
        self, client, campaign, player
    ):
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert "Record a battle" in body
        assert 'aria-label="Log a dice roll"' in body
        assert "Activity log" in body
        assert f"/n26/campaigns/{campaign.pk}/edit/" not in body
        assert "Archive campaign" not in body
        response = client.get(record_url(campaign))
        assert response.status_code == 200
        assert "Log a dice roll" in response.content.decode()
        assert response.context["roll_source"]["requestKey"] == str(
            response.context["form"]["request_key"].value()
        )
        assert response.context["roll_source"]["source"] == "generated"
        assert response.context["roll_source"]["rolled"] == ""
        assert response.context["roll_source"]["sourceErrors"] == []
        assert "<dialog" not in response.content.decode()
        assert (
            "Log a dice roll"
            in client.get(
                reverse("n26-campaign-log", args=[campaign.pk])
            ).content.decode()
        )

    def test_players_can_create_battles_but_cannot_edit_or_remove_them(
        self, client, campaign, player
    ):
        url = reverse("n26-campaign-add-battle", args=[campaign.pk])
        assert client.get(url).status_code == 200
        response = client.post(url, {"scenario": "Stand-off", "date": "2026-10-02"})
        assert response.status_code == 302
        battle = Battle.objects.get(campaign=campaign)
        assert (
            campaign.events.get(kind=CampaignEvent.Kind.BATTLE_RECORDED).actor == player
        )
        for route in ["n26-campaign-edit-battle", "n26-campaign-remove-battle"]:
            assert (
                client.post(
                    reverse(route, args=[campaign.pk, battle.pk]), {}
                ).status_code
                == 404
            )

    @pytest.mark.parametrize("state", [None, "invited", "declined"])
    def test_outsiders_and_unaccepted_players_cannot_record(
        self, client, campaign, state
    ):
        outsider = User.objects.create_user("outsider")
        if state:
            with campaign_operation(campaign, actor=campaign.owner) as act:
                act.invite(outsider)
            if state == "declined":
                with campaign_operation(campaign, actor=outsider) as act:
                    act.answer_invitation(outsider, accepted=False)
        client.force_login(outsider)
        for route in ["n26-campaign-record-roll", "n26-campaign-add-battle"]:
            url = reverse(route, args=[campaign.pk])
            assert client.get(url).status_code == 404
            assert client.post(url, payload()).status_code == 404
        body = client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        assert record_url(campaign) not in body
        assert not CampaignRoll.objects.exists()

    @pytest.mark.parametrize("dice,rolled", [("d3", 3), ("d6", 6), ("d66", 61)])
    def test_physical_results_and_modifiers_are_kept_separately(
        self, client, campaign, player, dice, rolled
    ):
        response = client.post(
            record_url(campaign),
            payload(dice=dice, source="manual", rolled=str(rolled), modifier="-2"),
        )
        roll = CampaignRoll.objects.get()
        assert response.url == roll_url(roll)
        assert (roll.rolled, roll.modifier, roll.total) == (rolled, -2, rolled - 2)
        assert roll.actor == player
        assert roll.source == "manual"
        page = client.get(response.url)
        faces = (
            [str(rolled // 10), str(rolled % 10)] if dice == "d66" else [str(rolled)]
        )
        assert page.context["faces"] == faces
        assert [
            face
            for group in page.context["recorded_roll"]["groups"]
            for face in group["faces"]
        ] == faces
        assert b'data-react-name="record-campaign-roll"' in page.content
        assert "Physical dice" in page.content.decode()
        assert LedgerEvent.objects.count() == 0

    @pytest.mark.parametrize(
        "fields",
        [
            {"dice": "d3", "rolled": "4"},
            {"dice": "d6", "rolled": "7"},
            {"dice": "d66", "rolled": "17"},
            {"dice": "d66", "rolled": "20"},
            {"dice": "d66", "rolled": "70"},
            {"rolled": ""},
            {"rolled": "2.5"},
            {"dice": "2d6", "rolled": "8"},
            {"source": "generated", "rolled": "3"},
            {"modifier": "2147483648", "rolled": "3"},
            {"request_key": "", "rolled": "3"},
        ],
    )
    def test_invalid_results_are_redrawn_without_recording(
        self, client, campaign, fields
    ):
        response = client.post(
            record_url(campaign), payload(**{"source": "manual", **fields})
        )
        assert response.status_code == 200
        assert response.context["form"].errors
        assert response.context["roll_source"]["source"] == fields.get(
            "source", "manual"
        )
        assert response.context["roll_source"]["rolled"] == fields.get("rolled", "")
        assert response.context["roll_source"]["rolledErrors"] == list(
            response.context["form"]["rolled"].errors
        )
        assert not CampaignRoll.objects.exists()
        assert not campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).exists()

    @pytest.mark.parametrize("key", ["", "not-a-uuid"])
    def test_invalid_request_keys_offer_reload_guidance(self, client, campaign, key):
        response = client.post(record_url(campaign), payload(request_key=key))
        assert response.status_code == 200
        assert "Reload this page" in response.content.decode()
        assert not CampaignRoll.objects.exists()
        fresh = client.get(record_url(campaign))
        response = client.post(
            record_url(campaign),
            payload(request_key=str(fresh.context["form"]["request_key"].value())),
        )
        assert response.status_code == 302
        assert CampaignRoll.objects.count() == 1

    def test_retrying_generated_rolls_returns_the_saved_result(
        self, client, campaign, monkeypatch
    ):
        roller = Mock(return_value=4)
        monkeypatch.setattr(Dice, "roll", roller)
        data = payload(modifier="2")
        first = client.post(record_url(campaign), data)
        second = client.post(record_url(campaign), data)
        assert first.url == second.url
        roller.assert_called_once_with("d6", rng=None)
        roll = CampaignRoll.objects.get()
        assert (roll.rolled, roll.modifier, roll.total) == (4, 2, 6)
        assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
        before = CampaignRoll.objects.count()
        assert client.get(roll_url(roll)).status_code == 200
        assert CampaignRoll.objects.count() == before
        assert roller.call_count == 1

    def test_notes_are_saved_without_rerolling_and_retries_add_no_events(
        self, client, campaign, player
    ):
        client.post(
            record_url(campaign), payload(source="manual", rolled="4", modifier="2")
        )
        roll = CampaignRoll.objects.get()
        response = client.post(roll_url(roll), {"outcome": "Rare item available."})
        assert response.status_code == 302
        client.post(roll_url(roll), {"outcome": "Rare item available."})
        roll.refresh_from_db()
        assert (roll.rolled, roll.total, roll.outcome) == (4, 6, "Rare item available.")
        assert (
            campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLL_NOTED).count() == 1
        )
        assert all(act.gang_pk == "" for act in campaign_history(campaign))
        for route in ["n26-campaign", "n26-campaign-log"]:
            body = client.get(reverse(route, args=[campaign.pk])).content.decode()
            assert "D6: 4 + 2 = 6" in body
            assert "Rare trade" in body
            assert "Rare item available." in body
        client.force_login(campaign.owner)
        assert client.get(roll_url(roll)).status_code == 200
        assert (
            client.post(
                roll_url(roll), {"outcome": "Changed by someone else"}
            ).status_code
            == 404
        )

    def test_changing_and_clearing_notes_preserves_each_change_in_the_log(
        self, client, campaign, player
    ):
        client.post(
            record_url(campaign), payload(source="manual", rolled="4", modifier="2")
        )
        roll = CampaignRoll.objects.get()
        notes = ["Rare item available.", "Rare item bought.", ""]
        for note in notes:
            assert client.post(roll_url(roll), {"outcome": note}).status_code == 302
        assert client.post(roll_url(roll), {"outcome": ""}).status_code == 302
        roll.refresh_from_db()
        assert (roll.rolled, roll.modifier, roll.total, roll.outcome) == (4, 2, 6, "")
        assert (
            list(
                campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLL_NOTED)
                .order_by("created", "pk")
                .values_list("note", flat=True)
            )
            == notes
        )
        assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
        log = client.get(reverse("n26-campaign-log", args=[campaign.pk]))
        assert "Rare item available." in log.content.decode()
        assert "Rare item bought." in log.content.decode()
        latest = log.context["days"][0].acts[0]
        assert "".join(span.text for span in latest.spans) == (
            "cleared the outcome note for Rare trade"
        )
        assert [(s.text, s.href) for s in latest.spans if s.href] == [
            ("Rare trade", roll_url(roll))
        ]

    def test_latest_activity_separates_the_roll_and_battle_links(
        self, client, campaign
    ):
        with campaign_operation(campaign, actor=campaign.owner) as act:
            battle = act.record_battle(date(2026, 10, 2), scenario="Stand-off")
            roll = act.record_roll(
                request_key=uuid4(),
                reason="Rare trade",
                dice="d6",
                source="manual",
                rolled=5,
                battle=battle,
            )
        page = client.get(reverse("n26-campaign", args=[campaign.pk]))
        page = BeautifulSoup(page.content, "html.parser")
        (sentence,) = page.select(
            f'#n26-campaign-log p:has(a[href="{roll_url(roll)}"])'
        )
        told = "recorded D6: 5 (Physical dice) for Rare trade in Stand-off"
        assert told in sentence.get_text()
        assert told.casefold() in campaign_history(campaign)[-1].search
        battle_url = reverse("n26-battle", args=[campaign.pk, battle.pk])
        assert [(a.get_text(), a["href"]) for a in sentence.select("a")] == [
            ("D6: 5", roll_url(roll)),
            ("Stand-off", battle_url),
        ]
        assert len(sentence.select("a > span.underline")) == 2

    def test_archiving_retains_roll_attribution_and_blocks_new_rolls(
        self, client, campaign, player
    ):
        with campaign_operation(campaign, actor=campaign.owner) as act:
            battle = act.record_battle(date(2026, 10, 2), scenario="Stand-off")
        remove = reverse("n26-campaign-remove-battle", args=[campaign.pk, battle.pk])
        client.force_login(campaign.owner)
        assert client.get(remove).status_code == 200
        with campaign_operation(campaign, actor=player) as act:
            roll = act.record_roll(
                request_key=uuid4(),
                reason="Trade",
                dice="d6",
                source="generated",
                battle=battle,
            )
        assert client.post(remove, {"revision": battle.revision}).status_code == 302
        roll.refresh_from_db()
        assert roll.battle_id == battle.pk
        assert Battle.objects.get(pk=battle.pk).archived
        with pytest.raises(Refusal, match="archived"):
            with campaign_operation(campaign, actor=player) as act:
                act.note_roll(roll, "A late note")
        client.force_login(player)
        assert not client.get(roll_url(roll)).context["may_note"]
        assert (
            client.post(roll_url(roll), {"outcome": "A late note"}).status_code == 404
        )
        client.force_login(campaign.owner)
        with pytest.raises(Refusal, match="Select a battle"):
            with campaign_operation(campaign, actor=player) as act:
                act.record_roll(
                    request_key=uuid4(),
                    reason="Trade",
                    dice="d6",
                    source="generated",
                    battle=battle,
                )
        form = client.get(record_url(campaign)).context["form"]
        assert battle not in form.fields["battle"].queryset
        assert (
            str(battle.pk)
            in client.get(
                reverse("n26-campaign-log", args=[campaign.pk])
            ).content.decode()
        )

    def test_related_choices_are_scoped_and_preserved(
        self, client, campaign, player, gang_type, campaign_type
    ):
        gang = found_gang("Ashen Choir", gang_type, owner=player)
        client.force_login(campaign.owner)
        client.post(
            reverse("n26-campaign-add-gang", args=[campaign.pk]), {"gang": gang.pk}
        )
        with campaign_operation(campaign, actor=campaign.owner) as act:
            battle = act.record_battle(date(2026, 10, 2), [gang], scenario="Stand-off")
        elsewhere = found_campaign("Elsewhere", campaign_type, owner=campaign.owner)
        with campaign_operation(elsewhere, actor=campaign.owner) as act:
            foreign = act.record_battle(date(2026, 10, 2), scenario="Ambush")
        client.force_login(player)
        body = client.get(record_url(campaign)).content.decode()
        assert "Ashen Choir" in body and "Stand-off" in body
        assert "Ambush" not in body
        assert (
            client.post(record_url(campaign), payload(battle=foreign.pk)).status_code
            == 200
        )
        assert not CampaignRoll.objects.exists()
        client.post(record_url(campaign), payload(gang=gang.pk, battle=battle.pk))
        roll = CampaignRoll.objects.get()
        assert roll.gang == gang and roll.battle == battle
        assert (
            client.get(
                reverse("n26-campaign-roll", args=[elsewhere.pk, roll.pk])
            ).status_code
            == 404
        )
        assert (
            client.get(
                reverse("n26-campaign-roll", args=[campaign.pk, "bad-id"])
            ).status_code
            == 404
        )

    def test_archiving_gates_both_roll_pages(self, client, campaign):
        client.post(record_url(campaign), payload())
        roll = CampaignRoll.objects.get()
        urls = [record_url(campaign), roll_url(roll)]
        with campaign_operation(campaign, actor=campaign.owner) as act:
            act.archive()
        for url in urls:
            assert client.get(url).status_code == 404


class TestOperationGuards:
    def test_removal_after_a_form_opens_is_rechecked_at_write_time(
        self, campaign, player
    ):
        with campaign_operation(campaign, actor=campaign.owner) as act:
            act.remove_player(campaign.participants.get(user=player))
        with pytest.raises(Refusal), campaign_operation(campaign, actor=player) as act:
            act.record_roll(
                request_key=uuid4(), reason="Trade", dice="d6", source="generated"
            )
        with pytest.raises(Refusal), campaign_operation(campaign, actor=player) as act:
            act.record_battle(date(2026, 10, 2), scenario="Stand-off")

    def test_operations_refuse_foreign_attribution_and_invalid_physical_rolls(
        self, campaign, campaign_type, gang_type
    ):
        foreign_gang = found_gang("Elsewhere", gang_type, owner=campaign.owner)
        foreign_campaign = found_campaign(
            "Elsewhere", campaign_type, owner=campaign.owner
        )
        with campaign_operation(foreign_campaign, actor=campaign.owner) as act:
            foreign_battle = act.record_battle(date(2026, 10, 2), scenario="Ambush")
        for fields in [
            {"gang": foreign_gang},
            {"battle": foreign_battle},
            {"source": "manual", "rolled": 17, "dice": "d66"},
        ]:
            args = {
                "request_key": uuid4(),
                "reason": "Trade",
                "dice": "d6",
                "source": "generated",
                **fields,
            }
            with (
                pytest.raises(Refusal),
                campaign_operation(campaign, actor=campaign.owner) as act,
            ):
                act.record_roll(**args)
        assert not CampaignRoll.objects.exists()

    def test_a_request_key_cannot_be_reused_by_another_player(self, campaign, player):
        key = uuid4()
        with campaign_operation(campaign, actor=campaign.owner) as act:
            act.record_roll(
                request_key=key, reason="Trade", dice="d6", source="generated"
            )
        with pytest.raises(Refusal), campaign_operation(campaign, actor=player) as act:
            act.record_roll(
                request_key=key, reason="Trade", dice="d6", source="generated"
            )

    @pytest.mark.django_db(transaction=True)
    def test_simultaneous_submissions_generate_one_roll(self, campaign, monkeypatch):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        from django.db import close_old_connections

        from n26.core.models import Campaign

        key = uuid4()
        ready = Barrier(2)
        roller = Mock(return_value=4)
        monkeypatch.setattr(Dice, "roll", roller)

        def record():
            close_old_connections()
            try:
                found = Campaign.objects.get(pk=campaign.pk)
                ready.wait(timeout=10)
                with campaign_operation(found, actor=found.owner) as act:
                    roll = act.record_roll(
                        request_key=key, reason="Trade", dice="d6", source="generated"
                    )
                return roll.pk
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = list(workers.map(lambda _: record(), range(2)))
        assert results[0] == results[1]
        assert CampaignRoll.objects.count() == 1
        assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
        assert roller.call_count == 1


class TestCampaignLogQueries:
    @pytest.mark.parametrize(
        "route",
        [
            "n26-campaign",
            "n26-campaign-log",
            "n26-battle",
            "n26-campaign-remove-battle",
        ],
    )
    def test_more_attributed_rolls_add_no_queries(
        self, client, campaign, player, gang_type, route
    ):
        gang = found_gang("Ashen Choir", gang_type, owner=player)
        client.force_login(campaign.owner)
        client.post(
            reverse("n26-campaign-add-gang", args=[campaign.pk]), {"gang": gang.pk}
        )
        with campaign_operation(campaign, actor=campaign.owner) as act:
            battle = act.record_battle(date(2026, 10, 2), [gang], scenario="Stand-off")

        def add_roll():
            with campaign_operation(campaign, actor=player) as act:
                act.record_roll(
                    request_key=uuid4(),
                    reason="Trade",
                    dice="d6",
                    count=3,
                    source="generated",
                    gang=gang,
                    battle=battle,
                )

        args = (
            [campaign.pk, battle.pk]
            if route in ("n26-battle", "n26-campaign-remove-battle")
            else [campaign.pk]
        )
        url = reverse(route, args=args)
        add_roll()
        client.get(url)
        with CaptureQueriesContext(connection) as before:
            client.get(url)
        for _ in range(6):
            add_roll()
        with CaptureQueriesContext(connection) as after:
            response = client.get(url)
        assert response.status_code == 200
        assert len(after) <= len(before)
        if route == "n26-campaign":
            assert {
                act.gang_pk for act in response.context["acts"] if act.gang_name
            } == {str(gang.pk)}


class TestMultipleDice:
    @pytest.mark.parametrize(
        "dice,results", [("d3", [2, 3]), ("d6", [2, 6]), ("d66", [24, 61])]
    )
    @pytest.mark.parametrize("application,modifier", [("total", 2), ("each", -2)])
    def test_generated_results_and_modifier_mode_survive_retry_and_note_entry(
        self,
        client,
        campaign,
        player,
        monkeypatch,
        dice,
        results,
        application,
        modifier,
    ):
        roller = Mock(side_effect=results)
        monkeypatch.setattr(Dice, "roll", roller)
        data = payload(
            dice=dice,
            count="2",
            modifier=str(modifier),
            modifier_application=application,
        )
        first = client.post(record_url(campaign), data)
        assert first.status_code == 302
        assert client.post(record_url(campaign), data).url == first.url
        roll = CampaignRoll.objects.get()
        expected = sum(results) + modifier * (2 if application == "each" else 1)
        assert (roll.count, roll.results, roll.rolled, roll.total) == (
            2,
            results,
            sum(results),
            expected,
        )
        assert roll.modifier_application == application
        assert roller.call_count == 2
        assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
        page = client.get(first.url)
        assert [group["value"] for group in page.context["dice_groups"]] == results
        assert page.context["recorded_roll"]["calculation"] == roll.calculation
        assert client.post(first.url, {"outcome": "Recorded."}).status_code == 302
        assert roller.call_count == 2
        assert (
            roll.calculation
            in client.get(reverse("n26-campaign", args=[campaign.pk])).content.decode()
        )
        log = client.get(reverse("n26-campaign-log", args=[campaign.pk]))
        assert any(
            roll.calculation in span.text
            for day in log.context["days"]
            for act in day.acts
            for span in act.spans
        )
        assert not LedgerEvent.objects.exists()

    @pytest.mark.parametrize("dice,raw", [("d3", 5), ("d6", 8), ("d66", 85)])
    @pytest.mark.parametrize(
        "application,expected_modifier", [("total", 3), ("each", 6)]
    )
    def test_manual_totals_do_not_invent_individual_results(
        self, client, campaign, dice, raw, application, expected_modifier
    ):
        response = client.post(
            record_url(campaign),
            payload(
                dice=dice,
                count="2",
                source="manual",
                rolled=str(raw),
                modifier="3",
                modifier_application=application,
            ),
        )
        assert response.status_code == 302
        roll = CampaignRoll.objects.get()
        assert roll.results == []
        assert roll.total == raw + expected_modifier
        assert client.get(response.url).context["dice_groups"] == []

    @pytest.mark.parametrize(
        "changes",
        [
            {"count": "0"},
            {"count": "-1"},
            {"count": "21"},
            {"count": "1.5"},
            {"modifier_application": "unknown"},
            {"count": "2", "source": "manual", "rolled": "1"},
            {"count": "2", "dice": "d3", "source": "manual", "rolled": "7"},
            {"count": "2", "dice": "d66", "source": "manual", "rolled": "133"},
        ],
    )
    def test_invalid_quantities_modes_and_physical_totals_save_nothing(
        self, client, campaign, changes
    ):
        response = client.post(record_url(campaign), payload(**changes))
        assert response.status_code == 200
        assert response.context["form"].errors
        assert not CampaignRoll.objects.exists()
        assert not campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).exists()

    @pytest.mark.parametrize("count", [0, 21, True, 1.5])
    def test_operations_check_quantity_before_generating(
        self, campaign, count, monkeypatch
    ):
        roller = Mock()
        monkeypatch.setattr(Dice, "roll", roller)
        with (
            pytest.raises(Refusal),
            campaign_operation(campaign, actor=campaign.owner) as act,
        ):
            act.record_roll(
                request_key=uuid4(),
                reason="Trade",
                dice="d6",
                source="generated",
                count=count,
            )
        roller.assert_not_called()

    def test_twenty_d66_results_fit_and_render_without_query_growth(
        self, client, campaign, monkeypatch
    ):
        roller = Mock(return_value=66)
        monkeypatch.setattr(Dice, "roll", roller)
        client.post(record_url(campaign), payload(dice="d66"))
        small = CampaignRoll.objects.get()
        client.get(roll_url(small))
        with CaptureQueriesContext(connection) as before:
            client.get(roll_url(small))
        client.post(
            record_url(campaign),
            payload(dice="d66", count="20", modifier="-2", modifier_application="each"),
        )
        large = CampaignRoll.objects.order_by("created").last()
        assert large is not None
        assert (large.rolled, large.total, len(large.results)) == (1320, 1280, 20)
        with CaptureQueriesContext(connection) as after:
            page = client.get(roll_url(large))
        assert len(after) <= len(before)
        assert len(page.context["dice_groups"]) == 20
        assert [group["faces"] for group in page.context["dice_groups"]] == [
            ["6", "6"]
        ] * 20


class TestModelAttribution:
    @pytest.fixture
    def related(self, campaign, gang_type, person_type, default_pack):
        gang = found_gang("Ashen Choir", gang_type, owner=campaign.owner)
        other = found_gang("Wild Cats", gang_type, owner=campaign.owner)
        join_campaign(gang, campaign)
        join_campaign(other, campaign)
        profile = create_profile("Ganger", person_type, gang_type)
        return gang, hire(gang, profile, "Skabb"), other, hire(other, profile, "Mags")

    def test_model_attribution_is_saved_on_the_result_and_log_and_retries(
        self, client, campaign, related
    ):
        gang, model, _, _ = related
        data = payload(gang=gang.pk, miniature=model.pk)
        first = client.post(record_url(campaign), data)
        second = client.post(record_url(campaign), data)
        assert first.url == second.url
        roll = CampaignRoll.objects.get()
        assert roll.miniature == model
        assert "Model: Skabb" in client.get(first.url).content.decode()
        assert (
            "model: Skabb"
            in client.get(
                reverse("n26-campaign-log", args=[campaign.pk])
            ).content.decode()
        )
        assert campaign.events.filter(kind=CampaignEvent.Kind.DICE_ROLLED).count() == 1
        response = client.get(record_url(campaign))
        assert {
            row["label"] for row in response.context["roll_attribution"]["models"]
        } == {"Skabb", "Mags"}

    @pytest.mark.parametrize(
        "kind", ["other-gang", "no-gang", "removed", "foreign", "invalid"]
    )
    def test_invalid_model_attribution_cannot_be_saved(
        self, client, campaign, related, kind, gang_type, person_type
    ):
        gang, model, other, foreign_model = related
        fields = {"gang": gang.pk, "miniature": model.pk}
        if kind == "other-gang":
            fields["miniature"] = foreign_model.pk
        elif kind == "no-gang":
            fields["gang"] = ""
        elif kind == "removed":
            from n26.core.operations import operation

            with operation(gang, actor=gang.owner) as op:
                op.remove(model.membership)
        elif kind == "foreign":
            outsider = found_gang("Elsewhere", gang_type, owner=campaign.owner)
            fields["miniature"] = hire(
                outsider, create_profile("Other", person_type, gang_type), "Outsider"
            ).pk
        else:
            fields["miniature"] = "bad-id"
        response = client.post(record_url(campaign), payload(**fields))
        assert response.status_code == 200
        assert response.context["form"].errors.get("miniature")
        assert not CampaignRoll.objects.exists()

    def test_operation_rechecks_the_model_after_the_form_was_validated(
        self, campaign, related
    ):
        from n26.core.forms import CampaignRollForm
        from n26.core.operations import operation

        gang, model, _, _ = related
        form = CampaignRollForm(
            payload(gang=gang.pk, miniature=model.pk), campaign=campaign
        )
        assert form.is_valid(), form.errors
        with operation(gang, actor=gang.owner) as op:
            op.remove(model.membership)
        with pytest.raises(Refusal, match="currently in the related gang"):
            with campaign_operation(campaign, actor=campaign.owner) as act:
                act.record_roll(**form.cleaned_data)
        assert not CampaignRoll.objects.exists()

    def test_model_attribution_adds_no_queries_as_the_log_grows(
        self, client, campaign, related
    ):
        gang, model, _, _ = related

        def add():
            with campaign_operation(campaign, actor=campaign.owner) as act:
                act.record_roll(
                    request_key=uuid4(),
                    reason="Trade",
                    dice="d6",
                    source="generated",
                    gang=gang,
                    miniature=model,
                )

        url = reverse("n26-campaign-log", args=[campaign.pk])
        add()
        client.get(url)
        with CaptureQueriesContext(connection) as before:
            client.get(url)
        for _ in range(6):
            add()
        with CaptureQueriesContext(connection) as after:
            response = client.get(url)
        assert "model: Skabb" in response.content.decode()
        assert len(after) <= len(before)
