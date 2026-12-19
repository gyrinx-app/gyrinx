"""Run the responsive section check with GYRINX_BROWSER_TESTS=1 and built N26 CSS."""

import os

import pytest
from django.contrib.staticfiles import finders
from django.template import Context, Template
from django_cotton.compiler_regex import CottonCompiler
from playwright.sync_api import sync_playwright


@pytest.mark.skipif(
    os.environ.get("GYRINX_BROWSER_TESTS") != "1",
    reason="set GYRINX_BROWSER_TESTS=1 to run Playwright layout tests",
)
def test_boxed_section_actions_wrap_before_they_squeeze_the_heading():
    source = """
        <c-n26.section :boxed="True" title="Latest activity" count="2 earlier acts not shown">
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
        <c-n26.section :boxed="True" :subsection="True"
                       title="LowerAshWasteWaterDistillationFacilitiesAndMarketPlaces" />
    """
    markup = Template(CottonCompiler().process(source)).render(Context())
    css = finders.find("designsystem/app.css")
    assert css, "Build the N26 stylesheet with npm run css-n26"

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 600})
        page.set_content(f"<!doctype html>{markup}")
        page.add_style_tag(path=css)
        activity = page.get_by_role(
            "heading", name="Latest activity 2 earlier acts not shown"
        )
        roll = page.get_by_role("link", name="Log a dice roll")

        title = activity.bounding_box()
        action = roll.bounding_box()
        assert title and action
        assert action["y"] >= title["y"] + title["height"]

        gangs = page.get_by_role("heading", name="Gangs 2 gangs").bounding_box()
        add = page.get_by_role("link", name="Add gang").bounding_box()
        assert gangs and add
        assert add["y"] <= gangs["y"] < add["y"] + add["height"]

        # A custom asset label can be a single word wider than the card.
        assert page.get_by_role("heading", level=3).evaluate(
            """heading => heading.getBoundingClientRect().right
                <= heading.closest("section").getBoundingClientRect().right"""
        )

        page.set_viewport_size({"width": 768, "height": 600})
        title = activity.bounding_box()
        action = roll.bounding_box()
        assert title and action
        assert action["y"] <= title["y"] < action["y"] + action["height"]
        browser.close()
