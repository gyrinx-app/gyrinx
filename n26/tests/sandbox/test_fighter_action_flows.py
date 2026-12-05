"""A player follows a priced action from the Edit page to its receipt."""

from types import SimpleNamespace
from uuid import uuid4

import pytest
from django.contrib.auth.models import User
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from n26.core.models import ActionRecord, Assignment, LedgerEvent
from n26.core.operations import operation
from n26.core.owned import with_query
from n26.core.reconcile import assert_reconciled
from n26.library import authoring as a
from n26.library.models import Slot
from n26.tests.fixtures import library_setup
from n26.tests.sandbox.actions import buy, found_gang, hire
from n26.tests.sandbox.test_action_client import post_action
from n26.tests.test_react_helpers import equip_props, fighter_edit_props

pytestmark = pytest.mark.django_db


@library_setup
def _hunt_action_content(fighter_stats):
    """Author item tier choices and priced actions before using the player flow."""
    kills = a.create_counter("Kill Count")
    glitches = a.create_counter("Glitch Count")
    augmentation = a.create_slot_type("Augmentation", allows_repeats=False)
    glitch_type = a.create_slot_type("Glitch", plural_name="Glitches")
    rig = a.create_wargear("Hunting rig", price=0)
    strength = fighter_stats["S"]
    tiers = [
        a.create_pickable(
            f"Tier {level}",
            augmentation,
            rating_contribution=20 * level,
            effects=[
                (
                    a.targets_model(),
                    a.ef_changes_stat(strength, mode="improve", amount=level),
                )
            ],
        )
        for level in [1, 2]
    ]
    picklist = a.create_picklist("Rig tiers", augmentation)
    for level, tier in enumerate(tiers, start=1):
        a.add_picklist_member(picklist, tier, level=level)
    slot = a.create_slot(
        "Rig augmentation",
        augmentation,
        picklist,
        min_picks=0,
        max_picks=1,
        mode=Slot.Mode.TIER_LADDER,
    )
    a.add_built_in(rig, slot)
    upgrade = a.create_outcome(
        "Augment a carried item", a.augment_carried_item(augmentation)
    )
    clear = a.create_outcome(
        "Clear all glitches",
        a.apply_changes(
            a.counter_change(glitches, "set", 0), a.remove_picks(glitch_type)
        ),
    )
    action = a.create_action(
        "Suit Evolution",
        "post_cycle",
        outcomes=[upgrade, clear],
        use_price=[
            {"resource": "counter", "payer": "fighter", "counter": kills, "amount": 4}
        ],
    )
    return kills, glitches, rig, tiers, upgrade, clear, action


@pytest.fixture
def hunt(default_pack, fighter_type, fighter_stats, make_statline, counter_tracking):
    owner = User.objects.create_user("flow-player")
    gang_type = a.create_gang_type("Hunting party", starting_credits=1000)
    gang = found_gang("The Descent", gang_type, owner=owner, budget=1000)
    profile = a.create_profile("Hunter", fighter_type, gang_type, price=100)
    make_statline(profile)
    fighter = hire(gang, profile, "Vex")
    kills, glitches, rig, tiers, upgrade, clear, action = _hunt_action_content(
        fighter_stats
    )
    with operation(gang, actor=owner) as op:
        op.assign(action, miniature=fighter)
        kill_balance = op.assign(kills, miniature=fighter)
        glitch_balance = op.assign(glitches, miniature=fighter)
        op.tally(kill_balance, 6)
        op.tally(glitch_balance, 2)
    item = buy(fighter, thing=rig, paid=0)
    return SimpleNamespace(
        owner=owner,
        gang=gang,
        fighter=fighter,
        action=action,
        upgrade=upgrade,
        clear=clear,
        item=item,
        tiers=tiers,
        kills=kill_balance,
        glitches=glitch_balance,
    )


def start(client, hunt, outcome):
    client.force_login(hunt.owner)
    url = reverse("n26-action-start", args=[hunt.fighter.pk, hunt.action.pk])
    payload = {"request_key": str(uuid4()), "outcome": str(outcome.pk), "allowance": ""}
    response = post_action(client, url, payload)
    assert response.status_code == 302
    return ActionRecord.objects.get(fighter=hunt.fighter), url, payload


class TestSuitEvolutionForms:
    @pytest.mark.parametrize("location", ["model", "stash"])
    def test_more_ladders_do_not_add_per_item_queries(self, client, hunt, location):
        client.force_login(hunt.owner)
        if location == "stash":
            with operation(hunt.gang, actor=hunt.owner) as op:
                op.move(hunt.item, hunt.gang.stash)
            url = reverse("n26-gang", args=[hunt.gang.pk])
        else:
            url = reverse("n26-edit-fighter", args=[hunt.fighter.pk])

        def measure():
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                response = client.get(url)
            assert response.status_code == 200
            return len(queries)

        one = measure()
        for _ in range(4):
            item = buy(hunt.fighter, thing=hunt.item.wargear, paid=0)
            if location == "stash":
                with operation(hunt.gang, actor=hunt.owner) as op:
                    op.move(item, hunt.gang.stash)

        assert measure() == one

    def test_an_invalid_hidden_request_key_has_a_visible_explanation(
        self, client, hunt
    ):
        client.force_login(hunt.owner)
        response = post_action(
            client,
            reverse("n26-action-start", args=[hunt.fighter.pk, hunt.action.pk]),
            {"request_key": "not-a-request", "outcome": str(hunt.clear.pk)},
        )
        assert response.status_code == 200
        assert (
            "This form is not recognised. Reload this page and try again."
            in response.content.decode()
        )
        assert not ActionRecord.objects.filter(fighter=hunt.fighter).exists()

    @pytest.mark.parametrize("screen", ["n26-edit-fighter", "n26-equip"])
    def test_more_action_panels_do_not_add_queries_per_action(
        self, client, hunt, screen
    ):
        client.force_login(hunt.owner)
        url = reverse(screen, args=[hunt.fighter.pk])

        def measure(expected_panels):
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                response = client.get(url)
            if screen == "n26-equip":
                panels = equip_props(response)["model"]["panels"]
            else:
                props = fighter_edit_props(response)
                panels = props["activity"]["panels"]
                rig = next(
                    line
                    for row in props["card"]["details"]
                    for part in row["parts"]
                    if part["kind"] == "gear"
                    for line in part["lines"]
                    if line["key"] == str(hunt.item.pk)
                )
                assert rig["text"].startswith("Hunting rig")
                assert rig["actions"]
                tier_slot = hunt.item.caused.get(slot__mode=Slot.Mode.TIER_LADDER)
                tier_key = f"{hunt.fighter.pk}:{tier_slot.pk}:{tier_slot.slot_id}"
                tier_href = with_query(
                    reverse("n26-choose", args=[hunt.gang.pk, tier_key]),
                    **{"return": url},
                )
                assert len(rig["tiers"]) == 1
                assert rig["tiers"][0]["href"] == tier_href
                assert not rig["tiers"][0]["resolved"]

            assert len(panels) == expected_panels
            panel = next(
                panel for panel in panels if panel["key"] == str(hunt.action.pk)
            )
            assert panel["name"] == "Suit Evolution"
            assert panel["timing"] == "After a cycle"
            assert panel["prices"] == [
                {
                    "label": "Kill Count",
                    "available": "6",
                    "price": "4",
                    "remaining": "2",
                }
            ]
            assert panel["startHref"].startswith(
                reverse("n26-action-start", args=[hunt.fighter.pk, hunt.action.pk])
            )
            return len(queries)

        one = measure(1)
        with operation(hunt.gang, actor=hunt.owner) as op:
            for number in range(5):
                extra = a.create_action(
                    f"Equipment maintenance {number}",
                    "post_cycle",
                    outcomes=[hunt.clear],
                    use_price=[{"resource": "credits", "payer": "gang", "amount": 20}],
                )
                op.assign(extra, miniature=hunt.fighter)
        assert measure(6) == one

    def test_the_edit_page_keeps_only_three_recent_results_per_action(
        self, client, hunt
    ):
        records = [
            ActionRecord.objects.create(
                gang=hunt.gang,
                fighter=hunt.fighter,
                action=hunt.action,
                outcome=hunt.upgrade if number == 4 else hunt.clear,
                request_key=uuid4(),
                state=ActionRecord.State.COMPLETED,
                review={
                    "target": {
                        "selection": {
                            "item_name": "Hunting rig",
                            "candidate_tier": "Tier 2",
                            "effect": "improve S by 2",
                        }
                    }
                }
                if number == 4
                else {},
            )
            for number in range(5)
        ]
        client.force_login(hunt.owner)

        response = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))

        activity = fighter_edit_props(response)["activity"]
        history = next(
            panel
            for panel in activity["actionHistory"]
            if panel["id"] == str(hunt.action.pk)
        )
        results = history["results"]
        assert [result["id"] for result in results] == [
            str(record.pk) for record in reversed(records[-3:])
        ]
        assert [result["label"] for result in results] == [
            "Augment a carried item",
            "Clear all glitches",
            "Clear all glitches",
        ]
        assert results[0]["detail"] == "Hunting rig: Tier 2. Improve S by 2"
        active_hrefs = {
            href
            for panel in activity["panels"]
            for href in [
                panel["startHref"],
                *(draft["href"] for draft in panel["drafts"]),
            ]
        }
        for result, record in zip(results, reversed(records[-3:]), strict=True):
            assert result["href"] == reverse(
                "n26-action-flow", args=[hunt.fighter.pk, record.pk, "done"]
            )
            assert result["href"] not in active_hrefs
            assert result["time"]["iso"]
            assert result["time"]["absolute"]

    def test_an_action_with_no_available_use_is_not_actionable(self):
        from n26.core.action_flow import ActionPanel
        from n26.core.views.action_flows import split_action_panels

        available, history = split_action_panels(
            [
                ActionPanel(
                    action_id="spent",
                    name="Spent action",
                    timing="recruitment",
                    available_uses=0,
                )
            ]
        )

        assert available == []
        assert history == []

    def test_existing_duplicate_drafts_remain_resumable_without_another_start(
        self, client, hunt
    ):
        records = [
            ActionRecord.objects.create(
                gang=hunt.gang,
                fighter=hunt.fighter,
                action=hunt.action,
                request_key=uuid4(),
            )
            for _ in range(2)
        ]
        client.force_login(hunt.owner)
        response = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
        [panel] = fighter_edit_props(response)["activity"]["panels"]
        assert panel["key"] == str(hunt.action.pk)
        assert not panel["startHref"]
        assert {draft["href"] for draft in panel["drafts"]} == {
            reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "resume"])
            for record in records
        }
        assert all(draft["when"] and draft["whenLabel"] for draft in panel["drafts"])

    def _tally_and_read_panels(self, client, fighter, screen, assignment, change):
        at = reverse(screen, args=[fighter.pk])
        payload = {
            "assignment": str(assignment.pk),
            "change": change,
            "request_key": str(uuid4()),
        }
        if screen == "n26-equip":
            response = client.post(
                reverse("n26-equip-fighter-command", args=[fighter.pk]),
                {**payload, "action": "tally"},
            )
            assert response.status_code == 200
            return response.json()["page"]["model"]["panels"]

        response = client.post(
            at, {**payload, "act": "counter-amount"}, HTTP_ACCEPT="application/json"
        )
        assert response.status_code == 200, response.json()
        assert response.json()["outcome"] == "completed"
        assert response.json()["requestKey"] == payload["request_key"]
        refreshed = client.get(at, HTTP_ACCEPT="application/json")
        assert refreshed.status_code == 200
        return refreshed.json()["page"]["activity"]["panels"]

    @pytest.mark.parametrize("screen", ["n26-edit-fighter", "n26-equip"])
    def test_counter_updates_refresh_available_flows_on_both_model_pages(
        self, client, hunt, screen
    ):
        client.force_login(hunt.owner)
        panels = self._tally_and_read_panels(
            client, hunt.fighter, screen, hunt.kills, "-3"
        )
        assert all(panel["key"] != str(hunt.action.pk) for panel in panels)
        hunt.kills.refresh_from_db()
        assert hunt.kills.counter_value.value == 3

    @pytest.mark.parametrize("screen", ["n26-edit-fighter", "n26-equip"])
    def test_the_first_earned_advancement_populates_an_initially_empty_panel(
        self, client, hunt, screen
    ):
        from n26.core.models import ActionAllowance

        xp = a.create_counter("XP")
        ranks = a.create_rank_table("Hunter ranks", xp, thresholds=[4])
        kind = a.create_slot_type("Advancement")
        result = a.create_pickable("Increase Strength", kind)
        results = a.create_picklist("Hunter advancements", kind)
        a.add_picklist_member(results, result)
        slot = a.create_slot("Hunter advancement", kind, results)
        outcome = a.create_outcome("Advancement", a.resolve_advancement(slot))
        advancement = a.create_action(
            "Advancement",
            "post_cycle",
            outcomes=[outcome],
            allowance_rule=a.rank_allowance_rule(xp),
        )
        maintenance = a.create_action(
            "Maintenance",
            "post_cycle",
            outcomes=[hunt.clear],
            use_price=[{"resource": "credits", "payer": "gang", "amount": 2000}],
        )
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.kills, -6)
            op.assign(maintenance, miniature=hunt.fighter)
            op.assign(advancement, miniature=hunt.fighter)
            op.assign(ranks, miniature=hunt.fighter)
            counted = op.assign(xp, miniature=hunt.fighter)
            op.open_counter(counted, 0)
            op.tally(counted, 3)

        client.force_login(hunt.owner)
        back = reverse(screen, args=[hunt.fighter.pk])
        page = client.get(back)
        panels = (
            equip_props(page)["model"]["panels"]
            if screen == "n26-equip"
            else fighter_edit_props(page)["activity"]["panels"]
        )
        assert panels == []
        assert not ActionAllowance.objects.filter(fighter=hunt.fighter).exists()

        [panel] = self._tally_and_read_panels(
            client, hunt.fighter, screen, counted, "1"
        )
        assert panel["name"] == "Advancement"
        assert panel["availableUses"] == 1
        assert panel["startHref"].startswith(
            reverse("n26-action-start", args=[hunt.fighter.pk, advancement.pk])
        )
        assert (
            ActionAllowance.objects.filter(
                fighter=hunt.fighter, action=advancement, threshold=4
            ).count()
            == 1
        )
        roster = client.get(reverse("n26-gang", args=[hunt.gang.pk]))
        assert roster.status_code == 200
        model = next(
            card
            for card in roster.context["sheet"].models
            if card.id == str(hunt.fighter.pk)
        )
        assert "Advancement" in model.action_names

    def test_a_counter_priced_action_is_marked_once_it_is_affordable(
        self, client, hunt
    ):
        """Suit Evolution needs 4 Kill Count; the model has 6, so it is marked."""
        from bs4 import BeautifulSoup

        url = reverse("n26-gang", args=[hunt.gang.pk])
        client.force_login(hunt.owner)
        response = client.get(url)
        model = response.context["sheet"].models[0]
        assert model.action_names == ("Suit Evolution",)
        card = BeautifulSoup(response.content, "html.parser").find(
            id=f"model-{hunt.fighter.pk}"
        )
        href = f"{reverse('n26-edit-fighter', args=[hunt.fighter.pk])}#actions"
        links = card.parent.find_all("a", href=href)
        assert len(links) == 1
        strip = links[0]
        assert "bg-blue-50" in strip["class"]
        assert "Suit Evolution" in strip.get_text()
        assert "Available" in strip.get_text()
        edit = reverse("n26-edit-fighter", args=[hunt.fighter.pk])

        def edit_mark():
            panels = fighter_edit_props(client.get(edit))["activity"]["panels"]
            return any(
                panel["flagged"]
                for panel in panels
                if panel["key"] == str(hunt.action.pk)
            )

        assert edit_mark()

        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.kills, -3)
        roster = client.get(url)
        assert roster.context["sheet"].models[0].action_names == ()
        assert not BeautifulSoup(roster.content, "html.parser").find(
            "a", class_="bg-blue-50"
        )
        assert not edit_mark()

        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.kills, 3)
        assert edit_mark()
        client.logout()
        roster = client.get(url)
        assert roster.context["sheet"].models[0].action_names == ()
        assert not BeautifulSoup(roster.content, "html.parser").find(
            "a", class_="bg-blue-50"
        )

    def test_a_credits_only_action_is_never_marked(self, client, hunt):
        """Offer affordable credit-priced maintenance on Edit without marking it as an available action on the roster."""
        maintenance = a.create_action(
            "Suit Maintenance",
            "post_cycle",
            outcomes=[hunt.clear],
            use_price=[{"resource": "credits", "payer": "gang", "amount": 20}],
        )
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.assign(maintenance, miniature=hunt.fighter)
            op.tally(hunt.kills, -3)
        client.force_login(hunt.owner)

        roster = client.get(reverse("n26-gang", args=[hunt.gang.pk]))
        assert roster.context["sheet"].models[0].action_names == ()
        page = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
        [panel] = fighter_edit_props(page)["activity"]["panels"]
        assert panel["key"] == str(maintenance.pk)
        assert panel["startHref"].startswith(
            reverse("n26-action-start", args=[hunt.fighter.pk, maintenance.pk])
        )
        available = hunt.gang.recompute_credits()
        assert not panel["flagged"]
        assert panel["prices"] == [
            {
                "label": "",
                "available": f"{available}¢",
                "price": "20¢",
                "remaining": f"{available - 20}¢",
            }
        ]

    def test_available_actions_share_a_blue_mark_independent_of_gang_colour(
        self, client, hunt
    ):
        from bs4 import BeautifulSoup

        hunt.gang.colour = "red; background-image: url(https://example.com/x)"
        hunt.gang.save(update_fields=["colour"])
        start(client, hunt, hunt.clear)
        roster = client.get(reverse("n26-gang", args=[hunt.gang.pk]))
        card = BeautifulSoup(roster.content, "html.parser").find(
            id=f"model-{hunt.fighter.pk}"
        )
        strip = card.parent.find("a", class_="bg-blue-50")
        assert "text-blue-600" in strip.find("svg")["class"]
        page = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
        [panel] = fighter_edit_props(page)["activity"]["panels"]
        assert panel["key"] == str(hunt.action.pk)
        assert panel["flagged"]

        extra = a.create_action(
            "Advancement",
            "post_cycle",
            outcomes=[hunt.clear],
            use_price=[
                {
                    "resource": "counter",
                    "payer": "fighter",
                    "counter": hunt.kills.counter,
                    "amount": 4,
                }
            ],
        )
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.assign(extra, miniature=hunt.fighter)
        roster = client.get(reverse("n26-gang", args=[hunt.gang.pk]))
        assert roster.context["sheet"].models[0].action_names == (
            "Advancement",
            "Suit Evolution",
        )
        card = BeautifulSoup(roster.content, "html.parser").find(
            id=f"model-{hunt.fighter.pk}"
        )
        href = f"{reverse('n26-edit-fighter', args=[hunt.fighter.pk])}#actions"
        links = card.parent.find_all("a", href=href)
        assert len(links) == 1
        assert " ".join(links[0].get_text().split()) == "Multiple actions available"
        assert links[0]["aria-label"].endswith(": Advancement, Suit Evolution")

    def test_a_started_flow_stays_on_the_roster_when_tracking_is_paused(
        self, client, hunt, counter_tracking
    ):
        start(client, hunt, hunt.clear)
        counter_tracking.delete()
        response = client.get(reverse("n26-gang", args=[hunt.gang.pk]))
        assert response.context["sheet"].models[0].action_names == ("Suit Evolution",)

    def test_roster_action_availability_has_no_per_model_query_growth(
        self, client, hunt
    ):
        client.force_login(hunt.owner)
        url = reverse("n26-gang", args=[hunt.gang.pk])

        def draft(fighter):
            ActionRecord.objects.create(
                gang=hunt.gang,
                fighter=fighter,
                action=hunt.action,
                request_key=uuid4(),
            )

        def measure():
            client.get(url)
            with CaptureQueriesContext(connection) as queries:
                response = client.get(url)
            assert response.status_code == 200
            assert all(
                model.action_names == ("Suit Evolution",)
                for model in response.context["sheet"].models
            )
            return len(queries)

        draft(hunt.fighter)
        one = measure()
        hired = []
        with operation(hunt.gang, actor=hunt.owner) as op:
            for number in range(3):
                model = op.hire(hunt.fighter.membership.profile, f"Hunter {number}")
                op.assign(hunt.action, miniature=model)
                hired.append(model)
        for model in hired:
            draft(model)
        assert measure() == one

    def test_credit_payment_figures_use_the_currency_symbol_without_a_unit(self):
        from bs4 import BeautifulSoup
        from django.template import Context, Template
        from django_cotton.compiler_regex import CottonCompiler

        from n26.core.flow import PaymentFigures

        figures = PaymentFigures("", "1500¢", "100¢", "1400¢")
        drawn = Template(
            CottonCompiler().process('<c-n26.payment-figures :figures="figures" />')
        ).render(Context({"figures": figures}))
        values = BeautifulSoup(drawn, "html.parser").find_all("dd")

        assert [value.get_text(" ", strip=True) for value in values] == [
            "1500¢",
            "100¢",
        ]
        assert "Credits" not in drawn

    def test_inactive_tracking_explains_why_a_flow_cannot_start(
        self, client, hunt, counter_tracking
    ):
        counter_tracking.delete()
        client.force_login(hunt.owner)
        edit = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
        assert fighter_edit_props(edit)["activity"]["panels"] == []

        url = reverse("n26-action-start", args=[hunt.fighter.pk, hunt.action.pk])
        start_page = client.get(url)
        assert start_page.status_code == 200
        assert "This flow is temporarily unavailable." in start_page.content.decode()
        posted = post_action(
            client,
            url,
            {
                "request_key": str(uuid4()),
                "outcome": str(hunt.clear.pk),
                "allowance": "",
            },
        )
        assert posted.status_code == 200
        assert not ActionRecord.objects.filter(fighter=hunt.fighter).exists()

    def test_inactive_tracking_keeps_an_unfinished_flow_available_to_cancel(
        self, client, hunt, counter_tracking
    ):
        record, _, _ = start(client, hunt, hunt.upgrade)
        counter_tracking.delete()

        edit = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
        [panel] = fighter_edit_props(edit)["activity"]["panels"]
        [draft] = panel["drafts"]
        assert not panel["startHref"]
        assert draft["label"] == "Resume Suit Evolution flow"
        assert draft["href"] == reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "resume"]
        )

        cancel_url = reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "cancel"]
        )
        cancel_page = client.get(cancel_url).content.decode()
        assert "Save and return later" in cancel_page
        assert 'data-react-name="action-workflow"' in cancel_page
        cancelled = post_action(client, cancel_url)
        assert cancelled.status_code == 302
        record.refresh_from_db()
        assert record.state == ActionRecord.State.CANCELLED

    def test_inactive_tracking_does_not_expose_an_unassigned_action(
        self, client, hunt, counter_tracking
    ):
        hidden = a.create_action(
            "Hidden maintenance", "post_cycle", outcomes=[hunt.clear]
        )
        counter_tracking.delete()
        client.force_login(hunt.owner)

        response = client.get(
            reverse("n26-action-start", args=[hunt.fighter.pk, hidden.pk])
        )

        assert response.status_code == 404
        assert "Hidden maintenance" not in response.content.decode()

    def test_a_carried_item_is_reviewed_before_any_kills_are_spent(self, client, hunt):

        from n26.core.render import option_key
        from n26.tests.fixtures import island_props

        record, _, _ = start(client, hunt, hunt.upgrade)
        choose = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "choose"])
        response = client.get(choose)
        assert response.status_code == 200
        assert response.context["stage"] == "choose"
        assert (f"{hunt.item.pk}|{hunt.tiers[0].pk}", "Hunting rig: Tier 1") in (
            response.context["form"].fields["selection"].choices
        )
        assert response.context["cancel_href"] == reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "cancel"]
        )
        assert response.context["back_href"] == reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "outcome"]
        )
        assert response.context["submit_label"] == "Review"
        assert hunt.kills.counter_value.value == 6
        response = post_action(
            client, choose, {"selection": f"{hunt.item.pk}|{hunt.tiers[0].pk}"}
        )
        assert response.status_code == 302
        review = client.get(response.url)
        assert review.status_code == 200
        assert review.context["review_choice"]["title"] == "Hunting rig: Tier 1"
        assert review.context["change_href"] == choose
        assert [
            (fact.label, fact.value)
            for fact in review.context["payment_tallies"][0].facts
        ] == [
            ("Available", "6 Kill Count"),
            ("This action", "4 Kill Count"),
            ("Remaining", "2 Kill Count"),
        ]
        token = review.context["form"]["review"].value()
        confirmed = post_action(client, response.url, {"review": token})
        assert confirmed.status_code == 302
        receipt = client.get(confirmed.url)
        assert receipt.status_code == 200
        assert [(line.label, line.value) for line in receipt.context["receipt"]] == [
            ("Kill Count", "6 → 2"),
            ("Rating", "+20¢"),
        ]
        assert receipt.context["back_label"] == "Change result"
        assert receipt.context["back_href"] == reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "correct"]
        )
        assert receipt.context["done_href"] == reverse(
            "n26-edit-fighter", args=[hunt.fighter.pk]
        )
        assert receipt.context["stage"] == "done"
        rendered = receipt.context["action_props"]["facts"]
        assert (
            rendered["reviewChoice"]
            == review.context["action_props"]["facts"]["reviewChoice"]
        )
        assert (
            rendered["payments"] == review.context["action_props"]["facts"]["payments"]
        )
        assert rendered["back_href"] == receipt.context["back_href"]
        assert rendered["done_href"] == receipt.context["done_href"]
        assert (
            ActionRecord.objects.get(pk=record.pk).state == ActionRecord.State.COMPLETED
        )
        tier_slot = Assignment.objects.get(
            caused_by=hunt.item, slot__mode=Slot.Mode.TIER_LADDER, archived=False
        )
        key = f"{hunt.fighter.pk}:{tier_slot.pk}:{tier_slot.slot_id}"
        picker = reverse("n26-choose", args=[hunt.gang.pk, key])
        props = island_props(client.get(picker).content, "choice-workflow")
        assert (
            client.post(picker, {**props["values"], "thing": "none"}).status_code == 302
        )
        props = island_props(client.get(picker).content, "choice-workflow")
        assert (
            client.post(
                picker, {**props["values"], "thing": option_key(hunt.tiers[0])}
            ).status_code
            == 302
        )
        hunt.kills.refresh_from_db()
        assert hunt.kills.counter_value.value == 2
        assert ActionRecord.objects.filter(fighter=hunt.fighter).count() == 1
        assert client.get(confirmed.url).status_code == 200
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_clearing_glitches_and_repeating_confirmation_pays_once(self, client, hunt):
        record, start_url, payload = start(client, hunt, hunt.clear)
        review_url = reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "review"]
        )
        review = client.get(review_url)
        token = review.context["form"]["review"].value()
        confirmed = post_action(client, review_url, {"review": token})
        assert confirmed.status_code == 302
        done = client.get(confirmed.url).context["action_props"]["facts"]
        assert {"kind": "counter", "label": "Glitch Count", "value": "2 → 0"} in done[
            "receipt"
        ]
        assert done["payments"] == review.context["action_props"]["facts"]["payments"]
        assert post_action(client, review_url, {"review": token}).status_code == 302
        assert post_action(client, start_url, payload).status_code == 302
        hunt.kills.counter_value.refresh_from_db()
        hunt.glitches.counter_value.refresh_from_db()
        assert hunt.kills.counter_value.value == 2
        assert hunt.glitches.counter_value.value == 0
        assert ActionRecord.objects.filter(fighter=hunt.fighter).count() == 1
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    @pytest.mark.parametrize("destination", ["fighter", "stash", "weapon"])
    @pytest.mark.parametrize("item_kind", ["direct", "granted"])
    def test_an_augmented_rig_cannot_be_reassigned_through_a_direct_request(
        self, client, hunt, destination, item_kind
    ):
        from n26.core.card import build_card, build_modifier_index, carriers
        from n26.core.effects import compute
        from n26.core.render import build_model_card

        def statline():
            card = build_card(hunt.fighter, with_statlines=True)
            computed = compute(card, build_modifier_index(carriers(card)))
            return build_model_card(hunt.fighter, card=card, computed=computed).statline

        if item_kind == "granted":
            carrier = a.create_wargear("Rig carrier")
            a.add_built_in(carrier, hunt.item.wargear)
            moved_item = buy(hunt.fighter, thing=carrier, paid=0)
            hunt.item = Assignment.objects.get(
                caused_by=moved_item, wargear=hunt.item.wargear
            )
        else:
            moved_item = hunt.item
        record, _, _ = start(client, hunt, hunt.upgrade)
        with operation(hunt.gang, actor=hunt.owner) as op:
            record = op.review_action(
                record,
                outcome=hunt.upgrade,
                terms={
                    "item_assignment": str(hunt.item.pk),
                    "intended_pick": str(hunt.tiers[0].pk),
                },
            )
            record = op.complete_action(
                record,
                revision=record.revision,
                review=record.review,
                outcome=hunt.upgrade,
            )
            if destination != "stash":
                other = op.hire(
                    hunt.fighter.membership.profile, "Other hunter", paid=100
                )
            if destination == "weapon":
                weapon = op.give_weapon(other, a.create_weapon("Other weapon"), paid=0)
        before = statline()
        assert before.get("S").modified
        events = list(record.ledger_events.values_list("pk", flat=True))
        equip = reverse("n26-equip", args=[hunt.fighter.pk])
        body = client.get(equip).content.decode()
        assert f"reassign={moved_item.pk}" not in body
        assert (
            reverse("n26-reassign", args=[moved_item.pk])
            not in client.get(f"{equip}?reassign={moved_item.pk}").content.decode()
        )
        if destination == "fighter":
            payload = {"miniature": str(other.pk)}
        elif destination == "stash":
            payload = {"to": "stash"}
        else:
            payload = {"to": "weapon", "weapon": str(weapon.pk)}
        refused = post_action(
            client, reverse("n26-reassign", args=[moved_item.pk]), payload, follow=True
        )
        assert (
            "It has earned augmentations that cannot be transferred."
            in refused.content.decode()
        )
        hunt.item.refresh_from_db()
        assert hunt.item.miniature_root_id == hunt.fighter.pk
        assert statline() == before
        assert list(record.ledger_events.values_list("pk", flat=True)) == events
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    @pytest.mark.parametrize("lifecycle", ["death", "unpaid_ransom"])
    def test_death_stashes_augmented_kit_without_allowing_its_transfer(
        self, client, hunt, lifecycle
    ):
        from n26.core.status import Status

        item = buy(hunt.fighter, thing=hunt.item.wargear, paid=10)
        record, _, _ = start(client, hunt, hunt.upgrade)
        with operation(hunt.gang, actor=hunt.owner) as op:
            record = op.review_action(
                record,
                outcome=hunt.upgrade,
                terms={
                    "item_assignment": str(item.pk),
                    "intended_pick": str(hunt.tiers[0].pk),
                },
            )
            record = op.complete_action(
                record,
                revision=record.revision,
                review=record.review,
                outcome=hunt.upgrade,
            )
            other = op.hire(hunt.fighter.membership.profile, "Other hunter", paid=100)
            if lifecycle == "unpaid_ransom":
                op.set_status(hunt.fighter, Status.RANSOMED)
        events = list(record.ledger_events.values_list("pk", flat=True))
        if lifecycle == "unpaid_ransom":
            url = reverse("n26-pay-ransom", args=[hunt.fighter.pk])
            payload = {"outcome": "unpaid"}
        else:
            url = reverse("n26-mark-fighter", args=[hunt.fighter.pk])
            payload = {"status": "dead", "kit": "stash"}
        response = post_action(client, url, payload, follow=True)
        assert response.status_code == 200
        hunt.fighter.refresh_from_db()
        item.refresh_from_db()
        assert hunt.fighter.status == Status.DEAD
        assert item.stash_root_id == hunt.gang.stash.pk
        assert f"reassign={item.pk}" not in response.content.decode()
        sheet = reverse("n26-gang", args=[hunt.gang.pk])
        assert (
            reverse("n26-reassign", args=[item.pk])
            not in client.get(f"{sheet}?reassign={item.pk}").content.decode()
        )
        refused = post_action(
            client,
            reverse("n26-reassign", args=[item.pk]),
            {"miniature": str(other.pk)},
            follow=True,
        )
        assert (
            "earned augmentations that cannot be transferred"
            in refused.content.decode()
        )
        item.refresh_from_db()
        assert item.stash_root_id == hunt.gang.stash.pk
        assert list(record.ledger_events.values_list("pk", flat=True)) == events
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_a_changed_balance_requires_another_review(self, client, hunt):
        record, _, _ = start(client, hunt, hunt.clear)
        url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "review"])
        token = client.get(url).context["form"]["review"].value()
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.kills, 1)
        response = post_action(client, url, {"review": token})
        assert response.status_code == 200
        assert response.context["form"].non_field_errors()
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED
        assert not record.payment_id
        revisit = post_action(
            client,
            response.context["change_href"],
            {"outcome": str(hunt.clear.pk)},
            follow=True,
        )
        assert revisit.status_code == 200
        assert revisit.context["action_props"]["facts"]["changes"][0]["before"] == 2
        assert revisit.context["action_props"]["facts"]["changes"][0]["after"] == 0
        assert revisit.context["payment_tallies"][0].facts[0].value == "7 Kill Count"
        fresh_token = revisit.context["form"]["review"].value()
        assert post_action(client, url, {"review": fresh_token}).status_code == 302
        hunt.kills.counter_value.refresh_from_db()
        assert hunt.kills.counter_value.value == 3
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_resuming_after_a_glitch_shows_current_state_without_rewriting_the_draft(
        self, client, hunt
    ):
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.glitches, -2)
        record, _, _ = start(client, hunt, hunt.clear)
        url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "review"])
        original_review = record.review
        old_token = client.get(url).context["form"]["review"].value()
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.glitches, 1)
            op.tally(hunt.kills, 1)

        resumed = client.get(
            reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "resume"]),
            follow=True,
        )
        assert resumed.context["action_props"]["facts"]["changes"][0]["before"] == 1
        assert resumed.context["action_props"]["facts"]["changes"][0]["after"] == 0
        assert resumed.context["payment_tallies"][0].facts[0].value == "7 Kill Count"
        record.refresh_from_db()
        assert record.review == original_review
        fresh_token = resumed.context["form"]["review"].value()

        refused = post_action(client, url, {"review": old_token})
        assert refused.context["form"].non_field_errors()
        record.refresh_from_db()
        assert not record.payment_id
        assert post_action(client, url, {"review": fresh_token}).status_code == 302
        assert post_action(client, url, {"review": fresh_token}).status_code == 302
        hunt.glitches.counter_value.refresh_from_db()
        hunt.kills.counter_value.refresh_from_db()
        assert hunt.glitches.counter_value.value == 0
        assert hunt.kills.counter_value.value == 3
        record.refresh_from_db()
        assert record.review["target"][0]["before"] == 1
        assert (
            record.ledger_events.filter(
                kind=LedgerEvent.Kind.ACTION_USE_COMPLETED
            ).count()
            == 1
        )
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_clearing_no_glitches_explains_why_and_spends_nothing(self, client, hunt):
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.tally(hunt.glitches, -2)
        record, _, _ = start(client, hunt, hunt.clear)
        url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "review"])
        token = client.get(url).context["form"]["review"].value()
        refused = post_action(client, url, {"review": token})
        assert "This model has no glitches to clear." in refused.content.decode()
        record.refresh_from_db()
        hunt.kills.counter_value.refresh_from_db()
        assert not record.payment_id
        assert record.state == ActionRecord.State.STARTED
        assert hunt.kills.counter_value.value == 6
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_changing_the_outcome_keeps_one_unpaid_record(self, client, hunt):
        record, _, _ = start(client, hunt, hunt.upgrade)
        choose = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "choose"])
        post_action(client, choose, {"selection": f"{hunt.item.pk}|{hunt.tiers[0].pk}"})
        changed = post_action(
            client,
            reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "outcome"]),
            {"outcome": str(hunt.clear.pk)},
            follow=True,
        )
        assert changed.status_code == 200
        record.refresh_from_db()
        assert record.outcome == hunt.clear
        assert record.terms == {"outcome": str(hunt.clear.pk)}
        assert not record.payment_id
        assert ActionRecord.objects.filter(fighter=hunt.fighter).count() == 1

    def test_a_missing_price_counter_is_shown_on_outcome_and_item_pages(
        self, client, hunt
    ):
        record, _, _ = start(client, hunt, hunt.upgrade)
        hunt.kills.archived = True
        hunt.kills.save(update_fields=["archived"])
        for step in ("outcome", "choose"):
            response = client.get(
                reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, step])
            )
            assert response.status_code == 200
            assert "That counter is no longer available." in response.content.decode()

    def test_a_changed_item_is_shown_when_revisiting_a_completed_correction(
        self, client, hunt
    ):
        record, _, _ = start(client, hunt, hunt.upgrade)
        choose = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "choose"])
        review_url = post_action(
            client, choose, {"selection": f"{hunt.item.pk}|{hunt.tiers[0].pk}"}
        ).url
        review = client.get(review_url)
        confirmed = post_action(
            client, review_url, {"review": review.context["form"]["review"].value()}
        )
        assert confirmed.status_code == 302
        hunt.item.archived = True
        hunt.item.save(update_fields=["archived"])

        response = client.get(
            reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "correct"])
        )

        assert response.status_code == 200
        assert (
            "The original item or tier has changed. "
            "Review the change before continuing."
        ) in response.content.decode()

    def test_recent_history_shows_only_the_confirmed_augmentation_item(
        self, client, hunt
    ):
        spare = a.create_wargear("Spare rig", price=0)
        a.add_built_in(spare, hunt.item.caused.get(slot__isnull=False).slot)
        spare_item = buy(hunt.fighter, thing=spare, paid=0)
        record, _, _ = start(client, hunt, hunt.upgrade)
        choose = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "choose"])
        review_url = post_action(
            client, choose, {"selection": f"{hunt.item.pk}|{hunt.tiers[0].pk}"}
        ).url
        reviewed = client.get(review_url)
        assert (
            post_action(
                client,
                review_url,
                {"review": reviewed.context["form"]["review"].value()},
            ).status_code
            == 302
        )

        def history_detail():
            page = client.get(reverse("n26-edit-fighter", args=[hunt.fighter.pk]))
            panel = next(
                panel
                for panel in fighter_edit_props(page)["activity"]["actionHistory"]
                if panel["id"] == str(hunt.action.pk)
            )
            return panel["results"][0]["detail"]

        assert history_detail().startswith("Hunting rig: Tier 1. ")
        correction_url = post_action(
            client,
            reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "correct"]),
            {"selection": f"{spare_item.pk}|{hunt.tiers[0].pk}"},
        ).url
        correction = client.get(correction_url)
        assert history_detail() == "Hunting rig: Tier 1"

        assert (
            post_action(
                client,
                correction_url,
                {"review": correction.context["form"]["review"].value()},
            ).status_code
            == 302
        )
        assert history_detail() == "Spare rig: Tier 1"
        hunt.gang.refresh_from_db()
        assert_reconciled(hunt.gang)

    def test_another_owner_cannot_open_or_complete_the_flow(self, client, hunt):
        record, _, _ = start(client, hunt, hunt.clear)
        stranger = User.objects.create_user("other-flow-player")
        client.force_login(stranger)
        url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "review"])
        assert client.get(url).status_code == 404
        assert post_action(client, url, {"review": "anything"}).status_code == 404
        record.refresh_from_db()
        assert record.state == ActionRecord.State.STARTED

    def test_leaving_and_resuming_an_unpaid_selection_does_not_create_another_record(
        self, client, hunt
    ):
        record, start_url, payload = start(client, hunt, hunt.upgrade)
        assert post_action(client, start_url, payload).status_code == 302
        resume = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "resume"])
        response = client.get(resume, follow=True)
        assert response.status_code == 200
        assert response.context["stage"] == "choose"
        assert not Assignment.objects.filter(
            miniature_root=hunt.fighter, pickable__in=hunt.tiers
        ).exists()
        assert ActionRecord.objects.filter(fighter=hunt.fighter).count() == 1

    def test_an_outcome_less_draft_returns_to_selecting_its_result(self, client, hunt):
        with operation(hunt.gang, actor=hunt.owner) as op:
            record = op.start_action(hunt.fighter, hunt.action, uuid4())
        client.force_login(hunt.owner)
        outcome_url = reverse(
            "n26-action-flow", args=[hunt.fighter.pk, record.pk, "outcome"]
        )

        original = (record.state, record.revision, record.terms, record.review)
        for step, method in (("resume", "get"), ("roll", "get"), ("roll", "post")):
            url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, step])
            response = getattr(client, method)(url, follow=True)
            assert response.status_code == 200
            assert response.redirect_chain == [(outcome_url, 302)]
            assert response.context["stage"] == "start"
            record.refresh_from_db()
            assert (
                record.state,
                record.revision,
                record.terms,
                record.review,
            ) == original
            assert record.outcome_id is None
            assert record.payment_id is None
            assert not record.ledger_events.filter(
                kind=LedgerEvent.Kind.ROLLED
            ).exists()
        replay = post_action(
            client,
            reverse("n26-action-start", args=[hunt.fighter.pk, hunt.action.pk]),
            {"request_key": str(record.request_key)},
            follow=True,
        )
        assert replay.status_code == 200
        assert replay.context["stage"] == "start"
        chosen = post_action(client, outcome_url, {"outcome": str(hunt.upgrade.pk)})
        assert chosen.status_code == 302
        record.refresh_from_db()
        assert record.outcome_id == hunt.upgrade.pk
        assert ActionRecord.objects.filter(fighter=hunt.fighter).count() == 1

    @pytest.mark.parametrize("resume_draft", [False, True])
    @pytest.mark.parametrize("outcome_name", ["clear", "upgrade"])
    def test_a_single_result_opens_at_the_first_real_step(
        self, client, hunt, resume_draft, outcome_name
    ):
        outcome = getattr(hunt, outcome_name)
        action = a.create_action("Maintain suit", "post_cycle", outcomes=[outcome])
        with operation(hunt.gang, actor=hunt.owner) as op:
            op.assign(action, miniature=hunt.fighter)
            draft = (
                op.start_action(hunt.fighter, action, uuid4()) if resume_draft else None
            )
        client.force_login(hunt.owner)
        entry = (
            reverse("n26-action-flow", args=[hunt.fighter.pk, draft.pk, "resume"])
            if draft
            else reverse("n26-action-start", args=[hunt.fighter.pk, action.pk])
        )

        first = client.get(entry, follow=True)
        props = first.context["action_props"]
        assert props["facts"]["stage"] == (
            "review" if outcome_name == "clear" else "choose"
        )
        assert not props["facts"]["outcomes"]
        assert not props["facts"]["outcome_href"]
        assert "Choice" not in {step["label"] for step in props["facts"]["steps"]}
        if draft:
            draft.refresh_from_db()
            assert draft.outcome_id is None
        else:
            assert not ActionRecord.objects.filter(action=action).exists()

        if outcome_name == "clear":
            assert props["facts"]["changes"][0]["after"] == 0
            if not draft:
                mixed_request = {**props["values"], "request_key": str(uuid4())}
                assert (
                    client.post(props["commandHref"], mixed_request).status_code == 422
                )
                assert not ActionRecord.objects.filter(action=action).exists()
        else:
            response = client.post(
                props["commandHref"],
                {
                    **props["values"],
                    "selection": f"{hunt.item.pk}|{hunt.tiers[0].pk}",
                },
            )
            assert response.status_code == 200
            props = client.get(response.json()["nextUrl"]).context["action_props"]
            assert props["facts"]["stage"] == "review"
            assert props["facts"]["reviewChoice"]["title"] == "Hunting rig: Tier 1"

        assert client.post(props["commandHref"], props["values"]).status_code == 200
        assert client.post(props["commandHref"], props["values"]).json()["replayed"]
        record = ActionRecord.objects.get(action=action)
        assert record.state == ActionRecord.State.COMPLETED
        assert record.outcome_id == outcome.pk
        if draft:
            assert record.pk == draft.pk

    @pytest.mark.parametrize("outcome_name", ["upgrade", "clear"])
    def test_the_roll_route_keeps_non_advancement_flows_in_their_own_forms(
        self, client, hunt, outcome_name
    ):
        record, _, _ = start(client, hunt, getattr(hunt, outcome_name))
        url = reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "roll"])

        original = (
            record.state,
            record.revision,
            record.terms,
            record.review,
            record.payment_id,
        )
        for method in ("get", "post"):
            response = getattr(client, method)(url, follow=True)
            assert response.status_code == 200
            assert response.redirect_chain[0] == (
                reverse("n26-action-flow", args=[hunt.fighter.pk, record.pk, "choose"]),
                302,
            )
            assert response.context["stage"] == (
                "choose" if outcome_name == "upgrade" else "review"
            )
            record.refresh_from_db()
            assert (
                record.state,
                record.revision,
                record.terms,
                record.review,
                record.payment_id,
            ) == original
            assert not record.ledger_events.filter(
                kind=LedgerEvent.Kind.ROLLED
            ).exists()
