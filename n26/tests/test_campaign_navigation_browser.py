"""Browser Back should keep the battle a player opened in the same place."""

from contextlib import contextmanager
from datetime import date

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.urls import reverse
from playwright.sync_api import expect, sync_playwright

from gyrinx.accounts.models import UserProfile
from n26.core.campaigns import campaign_operation
from n26.tests.sandbox.actions import found_campaign, found_gang, join_campaign
from n26.tests.test_campaign_cycles import (
    advance,
    start_campaign,
)
from n26.tests.test_campaign_cycles import campaign as campaign
from n26.tests.test_campaign_cycles import configured as configured
from n26.tests.test_campaign_cycles import opened as opened
from n26.tests.test_campaign_cycles import owner as owner
from n26.tests.test_campaign_cycles import player as player
from n26.tests.test_campaign_cycles import post_cycle_flag as post_cycle_flag
from n26.tests.test_campaign_cycles import template as template
from n26.tests.test_design_browser import CAPTURE, local_asset

pytestmark = [
    pytest.mark.skipif(
        not CAPTURE, reason="requires the design browser and stylesheet"
    ),
    pytest.mark.django_db(transaction=True),
]


@contextmanager
def _campaign_page(live_server, client, actor):
    UserProfile.objects.create(user=actor, timezone="UTC")
    client.force_login(actor)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(
            viewport={"width": 375, "height": 640}, reduced_motion="reduce"
        )
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        cookie = settings.SESSION_COOKIE_NAME
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        yield page
        browser.close()


def test_back_from_a_battle_keeps_the_row_in_place(
    live_server, client, campaign_type, gang_type
):
    owner = User.objects.create_user("arbitrator")
    player = User.objects.create_user("player")
    campaign = found_campaign("Iron March", campaign_type, owner=owner)
    with campaign_operation(campaign, actor=owner) as op:
        op.invite(player)
    with campaign_operation(campaign, actor=player) as op:
        op.answer_invitation(player, accepted=True)
    gangs = [
        found_gang(name, gang_type, owner=player)
        for name in ("Ashen Choir", "Rust Kings")
    ]
    for gang in gangs:
        join_campaign(gang, campaign)
    with campaign_operation(campaign, actor=owner) as op:
        op.record_battle(date(2026, 6, 17), gangs, scenario="Stand-off")

    with _campaign_page(live_server, client, player) as page:
        url = live_server.url + reverse("n26-campaign", args=[campaign.pk])
        page.goto(url)
        rows = page.locator("#gangs tbody")
        expect(rows).to_have_count(2)
        battle = page.locator("#battles").get_by_role("link", name="Stand-off")
        details = page.locator("#campaign-overview details")
        for expanded in (False, True):
            if expanded:
                details.locator("summary").first.click()
            battle.evaluate("el => el.scrollIntoView({block: 'center'})")
            before = battle.bounding_box()["y"]
            battle.click()
            expect(
                page.get_by_role("heading", name="Stand-off", exact=True)
            ).to_be_visible()
            page.go_back()
            expect(rows).to_have_count(2)
            assert battle.bounding_box()["y"] == pytest.approx(before, abs=1)
            expect(details).to_have_js_property("open", expanded)

        page.goto("about:blank")
        page.goto(url + "#battles")
        expect(rows).to_have_count(2)
        nav = page.get_by_role("navigation", name="Campaign sections")
        expect(nav.get_by_role("link", name="Battles")).to_have_attribute(
            "aria-current", "location"
        )
        edge = nav.bounding_box()["y"] + nav.bounding_box()["height"]
        assert page.locator("#battles").bounding_box()["y"] == pytest.approx(
            edge + 16, abs=1
        )

        # A resize invalidates the narrow table's height. Neither a wide
        # history traversal nor a reload should keep a mobile-sized gap.
        battle.click()
        page.set_viewport_size({"width": 1440, "height": 900})
        page.go_back()
        expect(rows).to_have_count(2)
        desktop = page.locator("#gangs").bounding_box()["height"]
        page.reload()
        expect(rows).to_have_count(2)
        assert page.locator("#gangs").bounding_box()["height"] == pytest.approx(
            desktop, abs=1
        )


def test_back_restores_campaign_and_post_cycle_disclosures_independently(
    live_server, client, post_cycle_flag, configured, campaign, owner, player, gang_type
):
    gangs = []
    for name, leader in (("Ash Lanterns", player), ("Iron Choir", owner)):
        gang = found_gang(name, gang_type, owner=leader, budget=1000)
        join_campaign(gang, campaign)
        gangs.append(gang)
    current = start_campaign(campaign, owner)
    with campaign_operation(campaign, actor=owner) as op:
        op.record_battle(date(2026, 11, 4), gangs, scenario="Stand-off")
    advance(campaign, owner, current)

    with _campaign_page(live_server, client, owner) as page:
        url = live_server.url + reverse("n26-campaign", args=[campaign.pk])
        rows = page.locator("#gangs tbody")
        battle = page.locator("#battles").get_by_role("link", name="Stand-off")
        details = page.locator("details:has(#n26-campaign-figures)")
        sequence = page.locator("details:has(#post-cycle)")
        for handoff, show_sequence, show_details in (
            (False, True, False),
            (True, False, True),
            (True, True, True),
        ):
            page.goto("about:blank")
            page.goto(url + ("?post_cycle=open#post-cycle" if handoff else ""))
            expect(rows).to_have_count(2)
            expect(sequence).to_have_js_property("open", handoff)
            if handoff != show_sequence:
                sequence.locator("summary").first.click()
            if show_details:
                details.locator("summary").first.click()
            expect(sequence).to_have_js_property("open", show_sequence)
            expect(details).to_have_js_property("open", show_details)
            battle.evaluate("el => el.scrollIntoView({block: 'center'})")
            before = battle.bounding_box()["y"]
            battle.click()
            expect(
                page.get_by_role("heading", name="Stand-off", exact=True)
            ).to_be_visible()
            page.go_back()
            expect(rows).to_have_count(2)
            expect(page).to_have_url(url + ("?post_cycle=open" if handoff else ""))
            expect(sequence).to_have_js_property("open", show_sequence)
            expect(details).to_have_js_property("open", show_details)
            assert battle.bounding_box()["y"] == pytest.approx(before, abs=1)
