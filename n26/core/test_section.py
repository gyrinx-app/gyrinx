"""Run the responsive section check with GYRINX_BROWSER_TESTS=1 and built N26 CSS."""

import os
from pathlib import Path

import pytest
from bs4 import BeautifulSoup
from django.contrib.staticfiles import finders
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler
from playwright.sync_api import sync_playwright

from n26.core.render import CampaignAssetEntry, CampaignAssetTable


def test_empty_inventory_keeps_the_count_target_without_repeating_the_empty_state():
    asset = CampaignAssetTable(asset_type_id="zone", label="Zone", plural="Zones")
    template = Template(
        CottonCompiler().process(
            '<c-n26.campaign-assets :table="asset" :subsection="True" />'
        )
    )

    def count():
        html = BeautifulSoup(template.render(Context({"asset": asset})), "html.parser")
        return html.select_one("h3 #holding-count-zone").get_text(strip=True)

    assert count() == ""
    asset.entries.extend(
        [
            CampaignAssetEntry("1", "Foundry", held=True),
            CampaignAssetEntry("2", "Mine"),
        ]
    )
    assert count() == "1 held, 1 unclaimed"


def test_section_preserves_explicit_heading_style_and_count():
    template = Template(
        CottonCompiler().process(
            '<c-n26.section title="Sequence" heading_class="text-sm" :subsection="True" count="Cycle 4" />'
        )
    )
    section = BeautifulSoup(template.render(Context()), "html.parser").section
    assert not section.has_attr("id")
    heading = section.h3
    assert "text-sm" in heading["class"]
    assert "text-base" not in heading["class"]
    assert "text-lg" not in heading["class"]
    assert heading.get_text(" ", strip=True) == "Sequence Cycle 4"


@pytest.mark.skipif(
    os.environ.get("GYRINX_BROWSER_TESTS") != "1",
    reason="set GYRINX_BROWSER_TESTS=1 to run Playwright layout tests",
)
def test_boxed_section_actions_wrap_before_they_squeeze_the_heading():
    source = """
        <c-n26.section :boxed="True" id="log" title="Latest activity" count="2 earlier acts not shown">
            <c-slot name="actions">
                <c-ui.button size="sm" href="#roll">Log a dice roll</c-ui.button>
                <c-ui.button size="sm" href="#history">Full log</c-ui.button>
            </c-slot>
        </c-n26.section>
        <c-n26.section :boxed="True" title="Gangs" count="2 gangs">
            <c-slot name="actions">
                <c-ui.button size="sm" href="#add">Add gang</c-ui.button>
            </c-slot>
        </c-n26.section>
        <c-n26.campaign-assets :subsection="True" :table="asset" />
    """
    asset = CampaignAssetTable(
        asset_type_id="zone",
        label="Zone",
        plural="LowerAshWasteWaterDistillationFacilitiesAndMarketPlaces",
        add_href="#add-zones",
        roll_href="#roll-zones",
    )
    markup = Template(CottonCompiler().process(source)).render(
        Context({"asset": asset})
    )
    css = finders.find("designsystem/app.css")
    assert css, "Build the N26 stylesheet with npm run css-n26"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(
            viewport={"width": 320, "height": 600}, java_script_enabled=False
        )
        page.set_content(
            f"<!doctype html><style>{Path(css).read_text()}</style>{markup}"
        )
        activity = page.get_by_role(
            "heading", name="Latest activity 2 earlier acts not shown"
        )
        roll = page.get_by_role("link", name="Log a dice roll")

        title = activity.bounding_box()
        action = roll.bounding_box()
        assert title and action
        assert page.locator("#log").evaluate(
            "el => parseFloat(getComputedStyle(el).scrollMarginTop) > 0"
        )
        assert action["y"] >= title["y"] + title["height"]

        gangs = page.get_by_role("heading", name="Gangs 2 gangs").bounding_box()
        add = page.get_by_role("link", name="Add gang").bounding_box()
        assert gangs and add
        assert add["y"] <= gangs["y"] < add["y"] + add["height"]

        # Inventory headings sit one level below campaign sections.
        size = "element => parseFloat(getComputedStyle(element).fontSize)"
        child = page.get_by_role("heading", level=3)
        assert activity.evaluate(size) > child.evaluate(size)
        assert child.get_by_text("0 held, 0 unclaimed").count() == 0

        # A custom asset label can be a single word wider than the card.
        assert page.get_by_role("heading", level=3).evaluate(
            """heading => heading.getBoundingClientRect().right
                <= heading.closest("section").getBoundingClientRect().right"""
        )

        # Keep both scriptless controls inside the card without shortening their names.
        for verb in ("Add", "Roll"):
            link = page.get_by_role(
                "link", name=f"{verb} {asset.plural.lower()}", exact=True
            )
            bounds = link.bounding_box()
            assert bounds and bounds["height"] == add["height"]
            assert link.evaluate(
                """link => link.getBoundingClientRect().right
                    <= link.closest("section").getBoundingClientRect().right"""
            )

        page.set_viewport_size({"width": 768, "height": 600})
        title = activity.bounding_box()
        action = roll.bounding_box()
        assert title and action
        assert action["y"] <= title["y"] < action["y"] + action["height"]
        browser.close()
