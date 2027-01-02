"""Capture the staff gallery and real player workflows in a disposable database.

Set N26_DESIGN_CAPTURE to a new output directory. N26_DESIGN_FULL=1 includes
every component and a tablet viewport. No production URL is accepted.
"""

import json
import os
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.urls import reverse
from playwright.sync_api import Page, expect, sync_playwright

from gyrinx.accounts.models import UserProfile
from n26.core.models import Campaign
from n26.core.reconcile import assert_reconciled
from n26.designsystem import catalog, pages
from n26.library.authoring import create_category
from n26.tests.sandbox.actions import (
    found_campaign,
    found_gang,
    hire_with_option,
    join_campaign,
    open_founding,
)

CAPTURE = os.environ.get("N26_DESIGN_CAPTURE")
FULL = os.environ.get("N26_DESIGN_FULL") == "1"
FOCUS = ("button", "layout", "typography", "radio", "record-table")
MEASURE = Path(__file__).with_name("design_measurements.js")
AXE = Path(settings.BASE_DIR) / "node_modules/axe-core/axe.min.js"
INSTANT = datetime(2026, 6, 18, 12, tzinfo=UTC)
# Floating gallery controls can cover a demo when Playwright scrolls it into view.
ISOLATE = """
body > [x-data^="cottonThemeBuilderWidget"],
header.sticky:has([aria-label="Open navigation"]) {
    visibility: hidden !important;
}
"""


def targets(gang, campaign):
    yield "gangs", reverse("n26-gangs"), None
    yield "dashboard", reverse("n26-dashboard"), None
    yield "gang", reverse("n26-gang", args=[gang.pk]), None
    yield "credits", reverse("n26-gang-credits", args=[gang.pk]), None
    yield "campaign", reverse("n26-campaign", args=[campaign.pk]), None
    yield "hire", reverse("n26-hire-fighter", args=[gang.pk]), None
    for name in pages.PAGES if FULL else ["index"]:
        if name == "gallery":
            continue
        yield f"gallery/{name}", reverse(f"designsystem:{name}"), None
    for level in catalog.LEVELS if FULL else [catalog.PRIMITIVES]:
        path = reverse("designsystem:gallery", query={"level": level.anchor})
        yield f"galleries/{level.anchor}", path, None
        if FULL and level.paired_components:
            path = reverse(
                "designsystem:gallery", query={"level": level.anchor, "compare": "1"}
            )
            yield f"galleries/compare-{level.anchor}", path, None
    if not FULL:
        path = reverse(
            "designsystem:gallery", query={"component": "button", "compare": "1"}
        )
        yield "galleries/compare-button", path, None
    for slug in ("button", "dialog", "owned-actions", "site-nav", "toast"):
        path = reverse("designsystem:gallery", query={"component": slug})
        yield f"galleries/{slug}", path, None
    yield "gallery/model-preview", reverse("designsystem:react_model_preview"), None
    for component in catalog.COMPONENTS:
        if FULL or component.slug in FOCUS:
            yield (
                f"components/{component.slug}",
                reverse("designsystem:component", args=[component.slug]),
                component,
            )


def screenshot(target, path):
    options = {
        "path": path.with_suffix(".png"),
        "animations": "disabled",
        "caret": "hide",
    }
    if isinstance(target, Page):
        target.screenshot(**options, full_page=True)
    else:
        target.screenshot(**options, style=ISOLATE)


def check_share_confirmation(page):
    page.evaluate("""() => {
        Object.defineProperties(navigator, {
            share: { value: undefined },
            clipboard: { value: { writeText: async () => {} } }
        })
    }""")
    share = page.get_by_role("link", name="Share", exact=True)
    share.focus()
    button = share.bounding_box()
    heading = page.get_by_role("heading", level=1)
    title = heading.bounding_box()
    share.press("Enter")
    notice = page.get_by_role("status").filter(has_text="Link copied.")
    expect(notice).to_be_in_viewport(ratio=1)
    expect(share).to_be_focused()
    assert share.bounding_box() == button
    assert heading.bounding_box() == title


def check_gang_values(row):
    # The icon and text labels should put all five values on the same line.
    tops = row.locator("dl dd").evaluate_all(
        "values => values.map(v => v.getBoundingClientRect().top)"
    )
    assert max(tops) - min(tops) <= 1, tops


def check_short_campaign_menu(page):
    # A fixed menu can receive keyboard focus below the bottom of the window.
    page.set_viewport_size({"width": 568, "height": 320})
    trigger = page.get_by_role("button", name="More actions", exact=True)
    trigger.evaluate("el => el.scrollIntoView({block: 'center', behavior: 'instant'})")
    trigger.press("ArrowUp")
    last = page.get_by_role("menuitem", name="Archive campaign", exact=True)
    expect(last).to_be_focused()
    expect(last).to_be_in_viewport(ratio=0.99)
    page.keyboard.press("Escape")
    expect(trigger).to_be_focused()


def check_gang_row_order(page, name):
    row = page.locator(".n26-gang-row").first
    check_gang_values(row)
    last_link = row.locator(".n26-gang-name a").last
    action = (
        row.get_by_role("link", name="View gang", exact=True)
        if name == "gangs"
        else row.get_by_role("button", name="Actions for")
    )
    first_figure = row.locator('dl [tabindex="0"]').first
    last_link.focus()
    page.keyboard.press("Tab")
    # The controls move above the figures on phones. On desktop, the
    # figures are between the name and the action.
    if page.viewport_size["width"] == 375:
        expect(action).to_be_focused()
        page.keyboard.press("Tab")
    expect(first_figure).to_be_focused()


def check_dashboard_grid(page):
    # Home narrows the list when the changelog moves alongside it.
    row = page.locator(".n26-gang-row").first
    menu = row.get_by_role("button", name="Actions for")
    original = page.viewport_size
    try:
        for width in (688, 1032, 544):
            page.set_viewport_size({**original, "width": width})
            name = row.locator(".n26-gang-name").bounding_box()
            figures = row.locator("dl").bounding_box()
            action = menu.bounding_box()
            if width == 544:
                # On a narrow row the menu stays with the name. All five
                # figures use the space below, including the artwork column.
                assert figures["y"] >= action["y"] + action["height"]
                assert abs(figures["x"] - name["x"]) <= 1
                assert (
                    abs(figures["x"] + figures["width"] - action["x"] - action["width"])
                    <= 1
                )
            else:
                # The figures sit between the name and menu on one row.
                assert name["x"] + name["width"] <= figures["x"]
                assert figures["x"] + figures["width"] <= action["x"]
                centre = figures["y"] + figures["height"] / 2
                for box in (name, action):
                    assert box["y"] <= centre <= box["y"] + box["height"]
            check_gang_values(row)
    finally:
        page.set_viewport_size(original)


def check_gang_rows(page):
    # The page can fit while wealth runs underneath an action or the Print link.
    rows = page.locator("#demo-menu .n26-gang-row, #demo-table .n26-gang-row")
    assert rows.count()
    for row in rows.all():
        check_gang_values(row)
        strip = row.locator("dl").locator("..")
        action = row.get_by_role("button", name="Actions for")
        if not action.count():
            action = row.get_by_role("link", name="View gang", exact=True).locator("..")
        assert strip.evaluate("el => el.scrollWidth <= el.clientWidth")
        # The page can shift to #demo-menu between separate browser calls.
        # Compare the figures and actions in the same frame.
        bounds, numbers, target = action.evaluate("""action => {
            const row = action.closest(".n26-gang-row")
            const strip = row.querySelector("dl").parentElement
            return [row, strip, action].map(el => el.getBoundingClientRect().toJSON())
        }""")
        assert numbers["right"] <= bounds["right"]
        assert numbers["right"] < target["left"] or numbers["top"] >= target["bottom"]

    menu = page.locator("#demo-menu .n26-gang-row")
    if page.viewport_size["width"] == 1440:
        # On wide rows the totals line up even when a type has no artwork.
        columns = menu.locator("dl").evaluate_all("""lists => lists.map(dl =>
            [...dl.querySelectorAll("dd")].map(value => {
                const {left, width} = value.getBoundingClientRect()
                return left + width / 2
            })
        )""")
        for values in zip(*columns, strict=True):
            assert max(values) - min(values) <= 1, values

        # Print needs room beside View gang at the point where Home can
        # already fit the figures alongside its single menu.
        listing = page.locator("#demo-table .n26-gang-row")
        group = listing.first.locator("..")
        group.evaluate("el => el.style.width = '36rem'")
        for row in listing.all():
            check_gang_values(row)
        group.evaluate("el => el.style.removeProperty('width')")

        # A wide row fits large balances in one line. Inside a phone the
        # same amounts must remain visible without swiping the row link.
        for selector in ("#demo-menu", "#demo-table"):
            row = page.locator(f"{selector} .n26-gang-row").first
            row.locator("dl dd").evaluate_all("""values => {
                const totals = ["10", "654321¢", "12275690¢", "45678¢", "12975689¢"]
                values.forEach((value, i) => value.textContent = totals[i])
            }""")
            check_gang_values(row)
            strip = row.locator("dl").locator("..")
            strip.evaluate("el => el.style.maxWidth = '280px'")
            assert strip.evaluate("""el =>
                el.scrollWidth <= el.clientWidth && el.scrollHeight <= el.clientHeight
            """)

    # Exercise a name with no word boundaries after capturing the normal demo.
    name = menu.last.locator(".n26-row-link")
    name.evaluate("el => el.append('Steel'.repeat(20))")
    assert name.evaluate("""el => {
        const column = el.closest(".n26-gang-row").firstElementChild
        const edge = column.getBoundingClientRect().right
        return [...el.getClientRects()].every(line => line.right <= edge + 1)
    }""")

    # An unbroken gang type or campaign name must stay clear of the artwork
    # and action, even when the row's own width looks correct.
    for label in (
        menu.first.locator(".n26-gang-name p"),
        page.locator("#demo-table").get_by_role("link", name="Dust Falls"),
    ):
        label.evaluate("el => el.append('Steel'.repeat(40))")
        assert label.evaluate("""el => {
            const cell = el.closest(".n26-gang-row").firstElementChild
            return cell.scrollWidth <= cell.clientWidth
        }""")


def check_pinned_tooltip(page):
    # The kit places the bubble under body. Code panels must not move the
    # trigger away from it or leave the bubble outside the photographed area.
    canvas = page.locator("#demo-options .demo-canvas")
    pinned = canvas.get_by_role("button", name="Pinned open")
    tooltip = page.get_by_role("tooltip", name="Always visible")

    def check_position():
        bounds = canvas.bounding_box()
        trigger = pinned.bounding_box()
        bubble = tooltip.bounding_box()
        assert bounds and trigger and bubble
        assert bounds["y"] <= bubble["y"]
        # The kit leaves its 4px offset plus 4px for the arrow.
        gap = trigger["y"] - (bubble["y"] + bubble["height"])
        assert gap == 8, (trigger, bubble)
        assert bounds["x"] <= bubble["x"]
        assert bubble["x"] + bubble["width"] <= bounds["x"] + bounds["width"]

    expect(tooltip).to_be_visible()
    check_position()
    positions = page.locator("#demo-basic")
    positions.get_by_role("button", name="Code", exact=True).press("Enter")
    expect(positions.locator("[data-demo-code]")).to_be_visible()
    check_position()


def button_states(page, directory):
    sizes = page.locator("#demo-sizes .demo-canvas button")
    heights = sizes.evaluate_all("buttons => buttons.map(b => b.offsetHeight)")
    assert len(heights) == 6 and heights == sorted(set(heights)), heights
    expect(page.locator("#demo-states .demo-canvas button").first).to_be_disabled()
    variants = page.locator("#demo-variants .demo-canvas")
    primary = variants.get_by_role("button", name="Primary", exact=True)
    variants.get_by_role("button", name="Default", exact=True).focus()
    page.keyboard.press("Tab")
    expect(primary).to_be_focused()
    page.wait_for_function("() => visibleFocusOutline(document.activeElement)")
    screenshot(variants, directory / "keyboard-focus")
    primary.blur()
    primary.hover()
    screenshot(variants, directory / "hover")
    check_button_feedback(page)

    # The gallery reads this signature from the same implementation the example imports.
    declaration = page.locator("#react-api details:has(> #Button)")
    declaration.locator("summary").focus()
    page.keyboard.press("Enter")
    expect(declaration.locator("pre").first).to_be_visible()
    expect(declaration).to_contain_text("export function Button(")
    assert declaration.evaluate("el => el.scrollWidth <= el.clientWidth")
    screenshot(declaration, directory / "react-props")


def check_toggle_feedback(page: Page):
    """Either part of the ownership filter acts on the same switch."""
    track = page.get_by_role("switch", name="Your gangs only")
    words = page.get_by_text("Your gangs only", exact=True)
    page.add_style_tag(content='[role="switch"] { transition: none !important }')
    paint = "el => getComputedStyle(el).backgroundColor"
    for target in (track, words):
        page.mouse.move(0, 0)
        rest = track.evaluate(paint)
        target.hover()
        hover = track.evaluate(paint)
        page.mouse.down()
        try:
            pressed = track.evaluate(paint)
            assert len({rest, hover, pressed}) == 3, (target, rest, hover, pressed)
        finally:
            # A click would submit the filter and leave the page.
            page.mouse.move(0, 0)
            page.mouse.up()


def check_button_feedback(page: Page):
    """Every enabled style responds without shifting the surrounding controls."""
    matrix = page.locator("#demo-disabled .demo-canvas button")
    busy = page.locator('#demo-busy .demo-canvas button[data-busy="on"]')
    expect(matrix.first).to_be_visible()
    expect(busy.first).to_be_visible()
    link = page.locator("#demo-states").get_by_role("link", name="Link button")
    alert = page.locator("#demo-alert .demo-canvas [role=alert]")
    subtle = alert.get_by_role("link", name="Use a custom budget")
    expect(subtle).to_have_css(
        "color", alert.evaluate("el => getComputedStyle(el).color")
    )
    # Sample final colours even if the theme animates transitions.
    style = page.add_style_tag(
        content=".demo-canvas :is(button, a) { transition: none !important }"
    )
    paint = """el => {
        const s = getComputedStyle(el);
        return [[s.color, s.backgroundColor, s.borderColor, s.textDecorationLine,
                 s.textDecorationThickness], [el.offsetWidth, el.offsetHeight]];
    }"""
    failures = []

    def check(control):
        page.mouse.move(0, 0)
        label, available = control.evaluate("""el => [
            [...el.classList].filter(c => c.startsWith("n26-button-")).join(" ") || el.innerText.trim(),
            !el.disabled && el.dataset.busy !== "on" && el.ariaDisabled !== "true"
        ]""")
        rest, size = control.evaluate(paint)
        control.hover()
        hovered, hover_size = control.evaluate(paint)
        assert size == hover_size, (label, size, hover_size)
        if (rest != hovered) != available:
            failures.append((label, "hover" if available else "unavailable hover"))
        page.mouse.down()
        try:
            pressed, press_size = control.evaluate(paint)
            assert size == press_size, (label, size, press_size)
            if (hovered != pressed) != available:
                failures.append((label, "press" if available else "unavailable press"))
        finally:
            # Release away from the button so the link never navigates.
            page.mouse.move(0, 0)
            page.mouse.up()

    try:
        for control in [*matrix.all(), *busy.all(), link, subtle]:
            check(control)
        # PhaseSettings guards its links while a schedule edit is pending.
        for disabled in ("true", "false"):
            link.evaluate("(el, value) => el.ariaDisabled = value", disabled)
            check(link)
    finally:
        link.evaluate("el => el.removeAttribute('aria-disabled')")
        style.evaluate("el => el.remove()")
    assert not failures, f"Unexpected button feedback: {failures}"


def credit_states(page, directory, command):
    # Two choices fill the row on desktop and stack within it on phones.
    group = page.get_by_role("group", name="Add or remove *")
    remove = group.locator("label").filter(has_text="Remove credits")
    edge = remove.bounding_box()
    bounds = group.bounding_box()
    assert edge and bounds
    assert abs(edge["x"] + edge["width"] - bounds["x"] - bounds["width"]) <= 1
    page.get_by_text("Remove credits", exact=True).click()
    amount = page.locator("#credits-amount")
    neutral = amount.evaluate("el => getComputedStyle(el).borderColor")
    amount.fill("101")
    save = page.get_by_role("button", name="Save", exact=True)
    initial = save.bounding_box()
    # Hold the real request until the pending state has been inspected.
    held = []
    page.route(command, lambda route: held.append(route), times=1)
    save.click()
    expect(save).to_be_disabled()
    # The workflow freezes the whole fieldset while the save is in flight.
    add = group.locator("label").filter(has_text="Add credits")
    expect(add.get_by_role("radio")).to_be_disabled()
    background = """el => {
        el.getAnimations().forEach(animation => animation.finish());
        return getComputedStyle(el).backgroundColor;
    }"""
    resting = add.evaluate(background)
    add.hover()
    expect(add).to_have_css("cursor", "not-allowed")
    assert add.evaluate(background) == resting
    save.hover()
    pending = save.bounding_box()
    assert pending and initial
    for key in ("height", "width"):
        assert pending[key] == initial[key]
    screenshot(page, directory / "pending")
    with page.expect_response(command) as response:
        held[0].continue_()
    assert response.value.status == 422
    issues = page.get_by_role("alert", name="Form issues")
    expect(issues).to_be_focused()
    expect(issues).to_contain_text("1 issue")
    expect(amount).to_have_attribute("aria-invalid", "true")
    expect(amount).not_to_have_css("border-color", neutral)
    expect(save).to_be_enabled()
    expect(add).to_have_css("cursor", "pointer")
    screenshot(page, directory / "invalid")
    invalid = page.evaluate("measureDesign()")
    error_border = amount.evaluate("el => getComputedStyle(el).borderColor")
    amount.focus()
    expect(amount).to_have_css("border-color", error_border)
    amount.fill("25")
    amount.press("Tab")
    expect(amount).not_to_have_attribute("aria-invalid", "true")
    expect(amount).to_have_css("border-color", neutral)
    expect(issues).to_have_count(0)
    expect(page.get_by_text("75¢ after saving", exact=True)).to_be_visible()
    return invalid


def wait_for_gallery(page):
    frames = page.locator("main iframe")
    expect(frames.first).to_be_attached()
    frames.evaluate_all("frames => frames.forEach(frame => frame.loading = 'eager')")
    # Full-page screenshots include the examples below the fold. A frame can
    # have finished loading while its fallback is still on screen.
    page.wait_for_function(
        """() => [...document.querySelectorAll('main iframe')].every(frame => {
            const doc = frame.contentDocument;
            if (!doc?.querySelector('[data-gallery-example]') || !frame.height ||
                doc.readyState !== 'complete' || doc.fonts.status !== 'loaded' ||
                doc.documentElement.classList.contains('dark') !== document.documentElement.classList.contains('dark'))
                return false;
            // A lazy network frame can miss the init script's first snapshot.
            // The campaign regions appear only after their tables mount.
            const tables = doc.querySelectorAll('[data-react-name="campaign-gangs"], [data-react-name="campaign-assets"]');
            if (![...tables].every(host => host.querySelector('[role="region"]'))) return false;
            return frame.contentWindow.islandsReady?.() ?? tables.length > 0;
        })""",
        timeout=30000,
    )
    for frame in page.frames[1:]:
        expect(
            frame.locator("[data-react-error-message]"),
            frame.frame_element().get_attribute("title") or frame.url,
        ).to_have_count(0)


def check_gallery(page, name):
    frames = page.locator("main iframe")
    if name.startswith("galleries/compare-"):
        pairs = page.locator('main [role="group"]:has(> article iframe)')
        expect(pairs.first).to_be_visible()
        # The two frames must expose the same available width. Different
        # content heights are useful evidence and need not match.
        for pair in pairs.all():
            left, right = pair.locator("iframe").all()
            assert left.get_attribute("title").endswith(" · React")
            assert right.get_attribute("title").endswith(" · Cotton")
            expect(
                left.content_frame.locator('[data-react-name="gallery-examples"]')
            ).to_be_attached()
            a, b = left.bounding_box(), right.bounding_box()
            assert a and b and abs(a["width"] - b["width"]) <= 1
            if page.evaluate('matchMedia("(min-width: 48rem)").matches'):
                assert abs(a["y"] - b["y"]) <= 1 and b["x"] > a["x"], (a, b)
            else:
                assert b["y"] >= a["y"] + a["height"], (a, b)
        if name == "galleries/compare-primitives":
            check_error_pair(
                page,
                "input · Label, description and error",
                "Password",
                "Ensure this value has at least 12 characters (it has 5).",
            )
        if name == "galleries/compare-components":
            for implementation in ("React", "Cotton"):
                title = f"user-link · Long names in activity · {implementation}"
                frame = page.get_by_title(title, exact=True).content_frame
                link = frame.locator("[data-gallery-example] a")
                expect(link).to_be_visible()
                # A single unbroken player name must fit the activity column.
                assert link.evaluate(
                    "link => link.parentElement.scrollWidth <= link.parentElement.clientWidth"
                ), title
            check_error_pair(
                page,
                "field · Errors from a Django form",
                "Email",
                "Enter a valid email address.",
            )
        if name in ("galleries/compare-button", "galleries/compare-primitives"):
            check_button_pairs(page)
            check_paired_source(page)
    elif name == "galleries/patterns":
        # An inline example must not scroll the reader down to the hire form.
        assert page.evaluate("window.scrollY") == 0
        picker = page.get_by_title("profile-picker · Hiring a fighter").content_frame
        for profile in ("Matriarch", "Death Maiden", "Sharpshooter"):
            label = picker.get_by_text(profile, exact=True)
            expect(label).to_be_visible()
            # Text can paint over Show card even when the row itself still fits.
            assert label.evaluate("el => el.scrollWidth <= el.clientWidth"), profile
    elif name == "galleries/primitives":
        expect(frames).to_have_count(catalog.PRIMITIVES.count)
        page.get_by_label("Example for button", exact=True).select_option(label="Sizes")
        expect(
            frames.first.content_frame.get_by_role("button", name="2xl")
        ).to_be_visible()
        expect(page.get_by_label("React code for button · Sizes")).to_have_attribute(
            "href",
            reverse(
                "designsystem:component",
                args=["button"],
                query={"source": "sizes"},
                fragment="demo-sizes",
            ),
        )
    elif name == "galleries/button":
        # See every state together, including the bottom of the disabled matrix.
        disabled = page.get_by_title("button · Disabled buttons", exact=True)
        assert disabled.evaluate(
            """frame => frame.clientHeight >=
                frame.contentDocument.querySelector('[data-gallery-example]').offsetHeight"""
        )
        busy = page.get_by_title("button · Busy", exact=True)
        busy.scroll_into_view_if_needed()
        submit = busy.content_frame.get_by_role("button", name="Submit this form")
        link = busy.content_frame.get_by_role("link", name="Follow this link")
        submit.click()
        link.click()
        expect(submit).to_be_enabled()
        expect(link).not_to_have_attribute("data-busy", "on")
    elif name == "galleries/dialog":
        frame = frames.first.content_frame
        trigger = frame.get_by_role("button", name="Retire fighter")
        trigger.press("Enter")
        cancel = frame.get_by_role("button", name="Cancel", exact=True)
        expect(cancel).to_be_in_viewport(ratio=1)
        page.keyboard.press("Escape")
        expect(cancel).to_be_hidden()
        expect(trigger).to_be_focused()
    elif name == "galleries/owned-actions":
        frame = frames.first.content_frame
        more = frame.get_by_role("button", name="More for Meltagun")
        more.click()
        last = frame.get_by_role("menuitem", name="Delete")
        expect(last).to_be_in_viewport(ratio=1)
        page.keyboard.press("Escape")
        expect(more).to_be_focused()
        expect(last).to_be_hidden()
    elif name == "galleries/site-nav":
        preview = page.get_by_title("site-nav · Signed out", exact=True)
        preview.evaluate("frame => frame.scrollIntoView({block: 'start'})")
        height = preview.evaluate("frame => frame.clientHeight")
        frame = preview.content_frame
        trigger = frame.get_by_role("button", name="Open navigation menu")
        trigger.press("Enter")
        # The fixed drawer lives outside the sample. Its last link must fit
        # without scrolling through a strip the height of the closed bar.
        drawer = frame.get_by_role("dialog")
        expect(drawer).to_have_accessible_name("Navigation menu")
        last = drawer.get_by_role("link").last
        expect(last).to_be_in_viewport(ratio=1)
        page.keyboard.press("Escape")
        expect(last).to_be_hidden()
        expect(trigger).to_be_focused()
        expect(preview).to_have_css("height", f"{height}px")
    elif name == "galleries/toast":
        # The fixed dismiss button is inside the second frame, below the fold
        # on phones. Scroll its viewport into view before opening the toast.
        frames.last.scroll_into_view_if_needed()
        frame = frames.last.content_frame
        frame.get_by_role("button", name="Sticky").click()
        expect(frame.get_by_role("status")).to_contain_text("Sticky")
        frame.get_by_role("button", name="Dismiss").click()
        expect(frame.get_by_role("status")).to_be_hidden()


def check_button_pairs(page):
    # Busy controls keep their labels in the DOM. Compare both the action
    # and its footprint, including links that look like buttons.
    for demo in catalog.BY_SLUG["button"].paired_demos:
        rows = []
        for kind in ("Cotton", "React"):
            title = f"button · {demo.title} · {kind}"
            frame = page.get_by_title(title, exact=True).content_frame
            controls = frame.locator("[data-gallery-example] :is(button, a)")
            expect(controls.first).to_be_visible()
            rows.append(
                # An inline link can include the space before the next word.
                # Its type and padding should match even when that space moves.
                controls.evaluate_all("""buttons => buttons.map(b => {
                    const style = getComputedStyle(b)
                    return [
                        b.tagName, b.type, b.textContent.trim(), !!b.disabled,
                        b.dataset.busy ?? null, style.fontSize, style.padding,
                        style.display === "inline" ? null : b.offsetWidth, b.offsetHeight
                    ]
                })""")
            )
        cotton, react = rows
        assert cotton and cotton == react, (demo.slug, cotton, react)


def check_error_pair(page, title, label, message):
    # An unassociated label or error can look identical to a working one.
    for kind in ("Cotton", "React"):
        frame = page.get_by_title(f"{title} · {kind}", exact=True).content_frame
        control = frame.get_by_label(label, exact=True)
        expect(control).to_have_attribute("aria-invalid", "true")
        expect(control).to_have_accessible_description(message)


def check_paired_source(page):
    page.get_by_role("link", name="Code for button · Variants · React").click()
    demo = page.locator("#demo-variants")
    code = demo.locator("code")
    toggle = demo.locator("button[aria-controls='demo-variants-source']")
    expect(code).to_be_visible()
    expect(code).to_contain_text("export default function Example")
    expect(demo.get_by_role("button", name="Subtle", exact=True)).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    assert demo.locator("pre").evaluate("el => el.scrollWidth <= el.clientWidth")
    # A floating launcher used to cover Copy when scrolling between examples.
    brush = page.get_by_role("button", name="Open theme builder", exact=True)
    expect(brush).to_be_visible()
    bounds = brush.bounding_box()
    nav = page.get_by_role("button", name="Open navigation")
    if nav.is_visible():
        header = page.locator("header.sticky").bounding_box()
        assert bounds["y"] + bounds["height"] <= header["y"] + header["height"]
    else:
        assert (
            bounds["x"] + bounds["width"]
            <= page.locator("#content").bounding_box()["x"]
        )

    # Switching source must keep the example under the same heading.
    def example_offset():
        return demo.evaluate(
            "el => el.querySelector('.demo-canvas').getBoundingClientRect().top"
            " - el.getBoundingClientRect().top"
        )

    react_offset = example_offset()
    toggle.click()
    expect(code).to_be_hidden()
    demo.get_by_role("link", name="Cotton", exact=True).click()
    expect(code).to_contain_text("<c-ui.button")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(code).to_be_hidden()
    assert abs(example_offset() - react_offset) <= 1
    toggle.click()
    expect(code).to_be_visible()
    demo.get_by_role("link", name="React", exact=True).click()
    expect(code).to_contain_text("export default function Example")
    expect(code).to_be_visible()


def visit(page, url, theme):
    response = page.goto(url)
    assert response and response.status == 200 and page.url == url, (url, page.url)
    page.evaluate("document.fonts.ready")
    page.wait_for_function("() => window.islandsReady()")
    if page.locator('[data-react-name="gallery"]').count():
        wait_for_gallery(page)
    expect(page.locator("[data-react-error-message]")).to_have_count(0)
    expect(page.locator("html")).to_have_css("color-scheme", theme)
    page.add_script_tag(path=AXE)
    page.add_script_tag(path=MEASURE)
    result = page.evaluate("measureDesign()")
    assert result["accent"], "Build the N26 stylesheet with npm run css-n26"
    return result


def local_asset(route, server):
    if route.request.url.startswith(server + "/"):
        route.continue_()
    elif route.request.url == "https://i.pravatar.cc/96?img=12":
        route.fulfill(
            content_type="image/svg+xml",
            body='<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96"><circle cx="48" cy="48" r="48" fill="#854d0e"/></svg>',
        )
    else:
        route.abort()


def check_workflow(name, theme, result):
    assert result["overflow"] == 0, name
    findings = Counter((item["id"], item["label"]) for item in result["violations"])
    allowed = Counter()
    # Linux fallback fonts leave only 21.8px between the gang and owner
    # targets in both the compact and the wide campaign table.
    if name == "campaign" and sys.platform == "linux":
        allowed.update([("target-size", "Ashen Choir")])
    assert not findings - allowed, (name, findings - allowed)


def check_short_category_menu(page):
    # The menu can be inside the viewport but behind the site header after rotation.
    trigger = page.get_by_role("button", name="Category", exact=True)
    trigger.press("Enter")
    panel = page.get_by_role("group", name="Filter: Category")
    expect(panel).to_be_visible()
    page.set_viewport_size({"width": 568, "height": 210})
    panel.get_by_role("button", name="None", exact=True).click()
    panel.get_by_role("button", name="All", exact=True).click()
    page.keyboard.press("Escape")
    expect(trigger).to_be_focused()


def check_hire_price(page):
    page.get_by_role("link", name="Hire Sister", exact=True).first.click()
    price = page.get_by_role("textbox", name="Price", exact=True)
    expect(price).to_be_visible()
    page.evaluate("document.documentElement.style.fontSize = '200%'")
    for width in (320, 375):
        page.set_viewport_size({"width": width, "height": 812})
        price.fill("100000")
        # The difference from the quote must leave room for the full payment.
        assert price.evaluate("""input => {
            const style = getComputedStyle(input)
            const ctx = document.createElement('canvas').getContext('2d')
            ctx.font = style.fontSize + ' ' + style.fontFamily
            const space = input.getBoundingClientRect().width -
                parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) - 2
            return space >= ctx.measureText(input.value).width
        }"""), width
        dialog = page.get_by_role("dialog")
        assert dialog.evaluate("e => e.scrollWidth <= e.clientWidth"), width
        assert price.evaluate("""input => {
            const field = input.getBoundingClientRect()
            if (field.left < 0 || field.right > window.innerWidth) return false
            // A sibling can be wider than its container in a fallback font.
            // Check whether any scrollport actually clips the price.
            for (let el = input.parentElement; el; el = el.parentElement) {
                if (getComputedStyle(el).overflowX !== 'visible') {
                    const left = el.getBoundingClientRect().left + el.clientLeft
                    if (field.left < left - 1 ||
                        field.right > left + el.clientWidth + 1) return false
                }
                if (el.tagName === 'DIALOG') break
            }
            return input.scrollLeft === 0
        }"""), width
        price.fill("")


def check_live_search(page):
    field = page.get_by_role("searchbox")
    clear = page.get_by_role("button", name="Clear search")
    field.fill("Sister")
    expect(clear).to_be_visible()

    # A second, native clear icon would disappear when we hide it here.
    before = field.screenshot(caret="hide")
    style = page.add_style_tag(
        content="input::-webkit-search-cancel-button { display: none !important }"
    )
    assert field.screenshot(caret="hide") == before
    style.evaluate("el => el.remove()")

    field.press("Tab")
    expect(clear).to_be_focused()
    # The field's border clips everything outside the button.
    assert clear.evaluate("""button => {
        const css = getComputedStyle(button)
        const width = parseFloat(css.outlineWidth)
        return width > 0 && parseFloat(css.outlineOffset) <= -width
    }""")
    page.keyboard.press("Enter")
    expect(field).to_be_empty()
    expect(field).to_be_focused()
    expect(clear).to_be_hidden()


def check_narrow_figures(page, name, gang):
    figures = page.locator('dl[aria-label="Gang figures"]')
    headings = figures.locator("dt")
    labels = ["TP", "R", "Cr", "Eq", "W"]
    assert headings.all_inner_texts() == labels
    # A non-overlay scrollbar can reserve 15px on a 375px screen.
    gutter = page.add_style_tag(content="body { max-width: 360px }")
    assert headings.all_inner_texts() == labels
    gutter.evaluate("style => style.remove()")
    # Enlarging text can leave the header in its desktop layout on a narrow screen.
    page.set_viewport_size({"width": 640, "height": 900})
    scale = page.add_style_tag(content=":root { font-size: 200% }")
    assert headings.all_inner_texts() == labels
    assert figures.evaluate("dl => dl.getBoundingClientRect().right <= innerWidth")
    scale.evaluate("style => style.remove()")
    page.set_viewport_size({"width": 320, "height": 900})
    assert page.evaluate(
        "document.documentElement.scrollWidth <= document.documentElement.clientWidth"
    ), name
    assert headings.all_inner_texts() == labels
    expect(figures).to_have_css("height", "48px")
    if name == "hire":
        # A page can fit while the last figure is hidden in an inner scroller.
        # A normal four-digit balance should be readable before any interaction.
        figures.locator("dd").evaluate_all("""values => {
            const balances = ["3", "1120¢", "1255¢", "1625¢", "4000¢"]
            values.forEach((dd, i) => {
                (dd.querySelector("a") ?? dd).textContent = balances[i]
            })
        }""")
        viewport = figures.locator("..")
        assert viewport.evaluate("el => el.scrollWidth <= el.clientWidth")
        # Keep the count alongside the balances even with a scrollbar at 320px.
        gutter = page.add_style_tag(content="body { max-width: 305px }")
        assert viewport.evaluate("el => el.scrollWidth <= el.clientWidth")
        tops = figures.evaluate("""dl => {
            const count = document.querySelector('[aria-label^="Roster breakdown"] .tabular-nums')
            return [count, ...dl.querySelectorAll("dd")].map(el => {
                const text = document.createRange()
                text.selectNodeContents(el.querySelector("a") ?? el)
                return text.getBoundingClientRect().top
            })
        }""")
        assert max(tops) - min(tops) <= 1, tops
        gutter.evaluate("style => style.remove()")
        for label, route in (
            ("TP (Trade points)", "n26-gang-trade-points"),
            ("Cr (Credits)", "n26-gang-credits"),
        ):
            figures.get_by_role("button", name=label).focus()
            link = figures.locator(f'a[href="{reverse(route, args=[gang.pk])}"]')
            page.keyboard.press("Tab")
            expect(link).to_be_focused()
            page.wait_for_function("() => visibleFocusOutline(document.activeElement)")
        # Even an unusually large balance must be reachable by keyboard.
        figures.locator("dd").evaluate_all("""values => {
            for (const dd of values.slice(1)) {
                (dd.querySelector("a") ?? dd).textContent = "12345678¢"
            }
        }""")
        assert viewport.evaluate("el => el.scrollWidth > el.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        figures.get_by_role(
            "button", name="Eq (Stashed equipment value)", exact=True
        ).focus()
        page.keyboard.press("Tab")
        wealth = figures.get_by_role("button", name="W (Wealth)", exact=True)
        expect(wealth).to_be_focused()
        expect(wealth).to_be_in_viewport(ratio=1)
        assert viewport.evaluate("el => el.scrollLeft > 0")
        page.keyboard.press("Enter")
        expect(wealth).to_have_attribute("aria-expanded", "true")
        # The explanation should leave the balance it describes visible.
        panel = page.get_by_role("dialog", name="W (Wealth)")
        expect(panel).to_be_visible()
        box = panel.bounding_box()
        assert box["y"] + box["height"] <= figures.bounding_box()["y"]
        page.keyboard.press("Escape")
        expect(wealth).to_have_attribute("aria-expanded", "false")
        expect(wealth).to_be_focused()


def check_long_gang_names(page):
    # A single unbroken name must fit beside the share and switcher buttons.
    def check(label):
        assert label.evaluate("""el => {
            el.textContent = "Longshanks".repeat(5);
            const box = el.closest("nav") || el.parentElement;
            return box.scrollWidth <= box.clientWidth + 1;
        }"""), label

    trail = page.get_by_role("navigation", name="Breadcrumb")
    current = trail.locator('[aria-current="page"]')
    check(current)
    # The name is repeated in full directly below this breadcrumb.
    assert current.evaluate(
        "el => el.getBoundingClientRect().height <= parseFloat(getComputedStyle(el).lineHeight) + 1"
    )
    check(page.get_by_role("heading", level=1))
    page.get_by_role("link", name="Active", exact=True).click()
    dialog = page.get_by_role("dialog")
    check(dialog.get_by_role("heading", level=2))
    check(dialog.locator("h2 + p"))
    page.keyboard.press("Escape")


def check_narrow_card_choices(page):
    page.set_viewport_size({"width": 320, "height": 900})
    pair = page.locator('[data-stored-example="vesna-krail-equip-crowded"]')
    for side in ("reference", "react"):
        card = pair.locator(f"[data-preview-{side}]")
        choose = card.get_by_role("link", name="Choose primary skill")
        group = card.locator(".n26-choice-actions").filter(
            has_text="Choose primary skill"
        )
        dismiss = group.get_by_role("button", name="Dismiss", exact=False)
        expect(choose).to_be_visible()
        expect(dismiss).to_be_visible()
        expect(dismiss).to_be_enabled()
        assert group.evaluate("""el => {
            const row = el.closest("dd")
            const box = row.getBoundingClientRect()
            const line = parseFloat(getComputedStyle(row).lineHeight)
            if (el.getBoundingClientRect().left !== el.parentElement.getBoundingClientRect().left) return false
            return [...el.querySelectorAll("a, button")].every(control => {
                const rect = control.getBoundingClientRect()
                return rect.left >= box.left && rect.right <= box.right &&
                    control.scrollWidth <= control.clientWidth &&
                    (control.matches("button")
                        ? rect.height <= line && rect.width >= 24
                        : rect.height === el.getBoundingClientRect().height)
            })
        }"""), side
        # A short prompt fits one line even on touch screens.
        short = (
            card.locator(".n26-choice-actions")
            .get_by_role("link", name="Choose", exact=True)
            .first
        )
        assert short.evaluate("""el => el.getBoundingClientRect().height <=
            parseFloat(getComputedStyle(el.closest("dd")).lineHeight)"""), side
        choose.evaluate("el => el.scrollIntoView({block: 'center'})")
        choose.focus()
        page.keyboard.press("Tab")
        expect(dismiss).to_be_focused()
        expect(dismiss).to_be_in_viewport(ratio=1)
        # Measure the words themselves. The rename link shares the name's line.
        rename = card.get_by_role("link", name="Rename")
        for pencil in (rename, card.get_by_role("link", name="Edit skills & powers")):
            assert pencil.evaluate("""el => {
                const box = el.getBoundingClientRect()
                const icon = el.querySelector("svg").getBoundingClientRect()
                return box.width >= 24 && box.height >= 24 &&
                    icon.width === 12 && icon.height === 12
            }"""), side
        for label in (
            rename.locator(".."),
            card.get_by_text("Escher Gang Queen", exact=True),
        ):
            assert label.evaluate("""el => {
                const name = [...el.childNodes].find(node =>
                    node.nodeType === Node.TEXT_NODE && node.textContent.trim()
                )
                name.textContent = "Longshanks".repeat(5)
                const word = document.createRange()
                word.selectNodeContents(name)
                const column = el.closest("div").getBoundingClientRect()
                const edit = el.querySelector("a")?.getBoundingClientRect()
                const first = word.getClientRects()[0]
                return word.getBoundingClientRect().right <= column.right + 1 &&
                    (!edit || (first.right <= edit.left + 1 && edit.top < first.bottom))
            }"""), side
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def capture(context, server, directory, theme, gang, campaign):
    directory.mkdir(parents=True)
    errors = []
    results = {}
    for name, path, component in targets(gang, campaign):
        print(directory.name, name, flush=True)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: (
                errors.append(message.text)
                if "React island failed to load" in message.text
                else None
            ),
        )
        results[name] = visit(page, server + path, theme)
        destination = directory / name
        if component:
            assert component.demos
            for demo in component.demos:
                canvas = page.locator(f"section#{demo.dom_id} .demo-canvas")
                screenshot(canvas, destination / demo.slug)
            if component.slug == "button":
                button_states(page, destination)
            elif component.slug == "tooltip":
                check_pinned_tooltip(page)
            elif component.slug == "record-table":
                check_gang_rows(page)
                page.locator("#demo-menu").get_by_role(
                    "link", name="Cotton", exact=True
                ).click()
                # Cotton opens a new document. Its rows can be visible before
                # the stylesheet lays out the five figures.
                page.wait_for_load_state()
                expect(
                    page.locator("#demo-menu [data-record-row]").first
                ).to_be_visible()
                check_gang_rows(page)
            elif component.slug == "filter-form":
                history = page.locator("#demo-search-and-filter .demo-canvas")
                field = history.get_by_role("searchbox")
                field.fill("Mara")
                history.get_by_label("Action type").select_option("hire")
                expect(history.get_by_role("listitem")).to_have_count(3)
                field.press("Enter")
                expect(history.get_by_role("listitem")).to_have_text(["Hired Mara"])
                history.get_by_role("link", name="Clear filters").click()
                expect(field).to_have_value("")
                expect(history.get_by_role("listitem")).to_have_count(3)
                battles = page.locator("#demo-no-matches .demo-canvas")
                expect(battles.get_by_role("status")).to_have_text(
                    "No battles match these filters."
                )
                battles.get_by_role("link", name="Clear filters").click()
                expect(battles.get_by_role("listitem")).to_have_count(2)
            elif component.slug == "search-bar":
                example = page.locator("#demo-live-filter .demo-canvas")
                field = example.get_by_role("searchbox", name="Filter fighters")
                field.fill("vEx")
                field.press("Enter")
                expect(example.get_by_role("listitem")).to_have_text(["Vex"])
                field.fill("missing")
                expect(example.get_by_text("No fighters match.")).to_be_visible()
                example.get_by_role("button", name="Clear search").click()
                expect(field).to_be_focused()
                expect(example.get_by_role("listitem")).to_have_count(3)
        else:
            screenshot(page, destination)
            if name == "gallery/model-preview" and page.viewport_size["width"] == 375:
                check_narrow_card_choices(page)
            if name in ("gangs", "dashboard"):
                check_gang_row_order(page, name)
            if name == "dashboard" and page.viewport_size["width"] == 1440:
                check_dashboard_grid(page)
            if name == "gangs":
                check_toggle_feedback(page)
            if name == "gang":
                sections = page.get_by_role("tablist", name="Gang sections")
                if sections.is_visible():
                    sections.get_by_role("tab", name="Actions").click()
                # Wrapping the explanation must leave the action at the row's end.
                post_battle = page.locator("#roster-activities").get_by_role(
                    "link", name="Post-battle", exact=True
                )
                expect(post_battle).to_be_visible()
                inset = post_battle.evaluate("""link =>
                    link.parentElement.getBoundingClientRect().right -
                    link.getBoundingClientRect().right
                """)
                assert abs(inset) <= 1, ("Post-battle", inset)
                if sections.is_visible():
                    sections.get_by_role("tab", name="Roster").click()
            if name in ("campaign", "gang"):
                check_share_confirmation(page)
            if name == "campaign":
                # A link to a section must leave its title below the sticky header.
                for target in ("gangs", "battles", "assets", "log", "players"):
                    title = page.locator(f"#{target} h2").first
                    page.locator(f"#{target}").evaluate(
                        "el => el.scrollIntoView({behavior: 'instant'})"
                    )
                    assert title.evaluate(
                        """h => h.getBoundingClientRect().top >=
                            document.querySelector('.n26-site-nav').getBoundingClientRect().bottom"""
                    ), target
                # A gang name without spaces must fit beside the log time.
                label = page.locator("#log").get_by_text(gang.name, exact=True).first
                assert label.evaluate("""el => {
                    el.textContent = "Orlock".repeat(15);
                    return el.scrollWidth <= el.clientWidth;
                }""")
                if page.viewport_size["width"] == 375:
                    check_short_campaign_menu(page)
            if name.startswith("galleries/"):
                assert results[name]["overflow"] == 0
                check_gallery(page, name)
            if name in ("gang", "hire") and page.viewport_size["width"] == 375:
                check_narrow_figures(page, name, gang)
                if name == "gang":
                    check_long_gang_names(page)
            if name == "hire":
                check_live_search(page)
                check_short_category_menu(page)
                if directory.name == "375-light":
                    check_hire_price(page)
            if name == "credits":
                command = reverse("n26-gang-credits-command", args=[gang.pk])
                results["credits/invalid"] = credit_states(
                    page, destination, server + command
                )
        expect(page.locator("[data-react-error-message]")).to_have_count(0)
        assert not errors, (name, errors)
        page.close()
    (directory / "measurements.json").write_text(json.dumps(results, indent=2))
    return results


def check_authoring_header(context, server, directory, theme):
    """The named kinds switcher must leave the edition links reachable."""
    page = context.new_page()
    path = reverse("authoring-index")
    visit(page, server + path, theme)
    header = page.locator(".n26-site-nav")
    link = header.get_by_role("link", name="Content management", exact=True)
    expect(link).to_have_attribute("href", path)
    expect(link).to_have_attribute("title", "Content management")
    switch = header.get_by_label("Switch kind")
    for width in (305, 320, 375):
        page.set_viewport_size({"width": width, "height": 900})
        screenshot(header, directory / "authoring" / f"header-{width}-{theme}")
        trigger = switch.bounding_box()
        edition = header.get_by_role("group", name="Edition").bounding_box()
        assert (
            trigger and edition and trigger["x"] + trigger["width"] <= edition["x"]
        ), (
            width,
            trigger,
            edition,
        )
        link.click(trial=True)
        switch.click(trial=True)
    page.keyboard.press("Alt+Shift+f")
    expect(page.get_by_role("menu", name="Kinds of content")).to_be_visible()
    page.keyboard.press("Escape")
    expect(switch).to_be_focused()
    page.close()


def check_guest_nav_demo(context, server, directory, theme):
    """A second layer of canvas padding can put the menu outside a phone."""
    page = context.new_page()
    page.set_viewport_size({"width": 320, "height": 900})
    visit(page, server + reverse("designsystem:component", args=["site-nav"]), theme)
    demo = page.locator("#demo-signed-out")
    screenshot(demo, directory / "components" / f"site-nav-320-{theme}")
    header = demo.locator(".n26-site-nav")
    # Exercise the tighter embed even when the browser uses overlay scrollbars.
    for width in (320, 305):
        page.set_viewport_size({"width": width, "height": 900})
        client, content = header.evaluate("el => [el.clientWidth, el.scrollWidth]")
        assert content <= client, (width, client, content)
    header.get_by_role("button", name="Open navigation menu").click()
    drawer = page.get_by_role("dialog")
    expect(drawer.get_by_role("link", name="Campaigns", exact=True)).to_be_visible()
    expect(drawer.get_by_role("link", name="Gyrinx", exact=True)).to_be_visible()
    # The drawer opens outside the demo canvas measured on page load.
    current = drawer.get_by_role("link", name="Home", exact=True)
    expect(current).to_have_attribute("aria-current", "page")
    expect(current).to_be_in_viewport(ratio=1)
    failures = current.evaluate("""async link => {
        const {violations, incomplete} = await axe.run(link, {runOnly: ["color-contrast"]});
        return [...violations, ...incomplete].flatMap(v => v.nodes.map(node => node.failureSummary));
    }""")
    assert not failures, failures
    page.close()


def check_public_headers(context, server, directory, theme, gang):
    """Check the anonymous controls before this browser signs in."""
    page = context.new_page()
    paths = {
        "gang": reverse("n26-gang", args=[gang.pk]),
        "changelog": reverse("changelog"),
    }
    for width in (320, 375):
        page.set_viewport_size({"width": width, "height": 900})
        for name, path in paths.items():
            visit(page, server + path, theme)
            header = page.locator(".n26-site-nav")
            screenshot(header, directory / "public" / f"{name}-{width}-{theme}")
            # On phones the page carries the full name. The bar has room for actions.
            title = gang.name if name == "gang" else "Changelog"
            expect(page.locator("h1").first).to_contain_text(title)
            expect(header.get_by_text(title, exact=True)).to_be_hidden()
            for label in ("Sign In", "Sign Up"):
                expect(
                    header.get_by_role("link", name=label, exact=True)
                ).to_be_visible()
            for label in ("Toggle dark mode", "Open navigation menu"):
                expect(header.get_by_label(label)).to_be_visible()

            # A click in the centre can still succeed when the neighbouring
            # control covers part of the target.
            assert header.evaluate("el => el.scrollWidth <= el.clientWidth"), (
                name,
                width,
            )
            blocked = header.locator("a:visible, button:visible").evaluate_all("""
                controls => controls.filter((el, i) => {
                    const box = el.getBoundingClientRect()
                    const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2)
                    return !el.contains(hit) ||
                        (i > 0 && controls[i - 1].getBoundingClientRect().right > box.left)
                }).map(el => el.ariaLabel || el.innerText)
            """)
            assert not blocked, (name, width, theme, blocked)
            if name == "changelog":
                page.keyboard.press("Alt+Shift+f")
                expect(page.get_by_role("menu", name="Pages")).to_be_visible()
                page.keyboard.press("Escape")
                expect(header.get_by_label("Go to another page")).to_be_focused()
    page.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_sign_in_and_home_search_use_larger_text_only_on_touch_screens(
    live_server, client
):
    owner = User.objects.create_user("design-reader", is_staff=True)
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for touch, size in ((True, "16px"), (False, "14px")):
            page = browser.new_page(
                viewport={"width": 375, "height": 812}, has_touch=touch
            )
            page.route("**/*", lambda route: local_asset(route, live_server.url))
            page.goto(live_server.url + reverse("account_login"))
            for name in ("login", "password"):
                field = page.locator(f'input[name="{name}"]')
                expect(field).to_have_css("font-size", size)
                expect(field).to_have_css("line-height", "20px")

            page.context.add_cookies(
                [
                    {
                        "url": live_server.url,
                        "name": cookie,
                        "value": client.cookies[cookie].value,
                    }
                ]
            )
            page.goto(live_server.url + reverse("n26-dashboard"))
            search = page.get_by_role("searchbox", name="Search gangs")
            expect(search).to_have_css("font-size", size)
            expect(search).to_have_css("line-height", "20px")
            button = page.get_by_role("button", name="Search", exact=True)
            expect(button).to_have_css("font-size", "14px")
            page.goto(
                live_server.url + reverse("designsystem:component", args=["input"])
            )
            compact = page.get_by_placeholder("xs", exact=True)
            expect(compact).to_have_css("font-size", "16px" if touch else "12px")
            expect(compact).to_have_css("height", "26px")
            expect(page.get_by_placeholder("xl", exact=True)).to_have_css(
                "font-size", "18px"
            )
            page.context.close()
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("javascript", [True, False])
def test_fighter_header_opens_edit_for_owners_only(
    live_server, client, gang_type, make_profile, make_statline, javascript
):
    from n26.core.operations import operation
    from n26.core.status import Status
    from n26.library.authoring import (
        add_built_in,
        create_counter,
        create_hidden,
        ef_contributes_to_counter,
        targets_model,
    )
    from n26.library.standard_content import FOUNDING_BUDGET_COUNTER

    owner = User.objects.create_user("card-owner")
    gang = found_gang("Ashen Choir", gang_type, owner=owner, budget=1000)
    profile = make_profile("Sister", price=50)
    make_statline(profile)
    counter = create_counter(FOUNDING_BUDGET_COUNTER)
    allowance = create_hidden(
        "Founding allowance",
        effects=[(targets_model(), ef_contributes_to_counter(counter, 3))],
    )
    add_built_in(profile, allowance)
    name = "Aster of the Northern Industrial District Exchange"
    fighter = hire_with_option(gang, profile, name)
    dead = hire_with_option(gang, profile, "Briar" * 14)
    with operation(gang, actor=owner) as op:
        op.set_status(dead, Status.DEAD)
    open_founding(gang)
    sheet = live_server.url + reverse("n26-gang", args=[gang.pk])
    edit = reverse("n26-edit-fighter", args=[fighter.pk])
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(
            java_script_enabled=javascript, viewport={"width": 320, "height": 812}
        )
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        headers = page.locator(".n26-model-header")
        for signed_in in (False, True):
            if signed_in:
                page.context.add_cookies(
                    [
                        {
                            "url": live_server.url,
                            "name": cookie,
                            "value": client.cookies[cookie].value,
                        }
                    ]
                )
            page.goto(sheet)
            if javascript:
                page.get_by_role("tab", name="Card", exact=True).first.wait_for()
            expect(headers).to_have_count(2)
            for model in (fighter, dead):
                header = headers.filter(has_text=model.name)
                if javascript:
                    expect(header.locator(".n26-texture > svg")).to_be_visible()
                else:
                    expect(header).not_to_have_css("background-image", "none")
                expect(header).to_contain_text("¢")
                assert header.evaluate("el => el.scrollWidth <= el.clientWidth")
                link = header.get_by_role("link", name=f"Edit {model.name}", exact=True)
                if signed_in:
                    expect(link).to_have_attribute(
                        "href", reverse("n26-edit-fighter", args=[model.pk])
                    )
                    expect(link).to_have_css("text-wrap-style", "balance")
                else:
                    expect(link).to_have_count(0)
            expect(headers.filter(has_text=dead.name)).to_contain_text("Dead")

            if not signed_in:
                expect(headers.filter(has_text="3 TP")).to_have_count(0)

        if not javascript:
            # Playwright checks the pointer hits the trigger, not the stretched link.
            points = headers.get_by_title(
                "This model can spend these Trade Points at the Trading Post while the Spend founding TP action is open."
            )
            expect(points).to_contain_text("3 TP")
            points.hover()
            points.click()
            expect(page).to_have_url(sheet)

        headers.filter(has_text=name).click(position={"x": 3, "y": 3})
        expect(page).to_have_url(live_server.url + edit)
        expect(
            headers.get_by_role("link", name=f"Edit {name}", exact=True)
        ).to_have_count(0)
        page.goto(sheet)
        headers.get_by_role("link", name=f"Edit {dead.name}", exact=True).press("Enter")
        expect(page).to_have_url(
            live_server.url + reverse("n26-edit-fighter", args=[dead.pk])
        )
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_roster_precedes_management_and_keeps_models_comparable(
    live_server,
    client,
    gang_type,
    campaign_type,
    counter_tracking,
    make_profile,
    make_statline,
):
    owner = User.objects.create_user("roster-owner")
    campaign = found_campaign("Dust Falls", campaign_type, owner=owner)
    gang = found_gang("Ashen Choir", gang_type, owner=owner, budget=1000)
    profile = make_profile("Sister", price=50)
    make_statline(profile)
    for name in ("Aster", "Briar of the Northern Industrial District Exchange", "Cleo"):
        hire_with_option(gang, profile, name)
    join_campaign(gang, campaign)
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 812})
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        page.goto(live_server.url + reverse("n26-gang", args=[gang.pk]))
        nav = page.get_by_role("tablist", name="Gang sections")
        roster = nav.get_by_role("tab", name="Roster")
        stash = nav.get_by_role("tab", name="Stash")
        actions = nav.get_by_role("tab", name="Actions")
        state = nav.get_by_role("tab", name="Campaign")
        expect(roster).to_have_attribute("aria-selected", "true")
        models = page.locator("#roster > [id^='model-']")
        expect(models).to_have_count(3)
        page.evaluate("document.fonts.ready")
        first = models.first
        # The body texture fills the space below the last stat, up to the border.
        texture = first.locator(".n26-model-card-panel-tabs > .n26-texture")
        expect(texture.locator("svg")).to_be_visible()
        assert texture.evaluate("""layer => {
            const card = layer.closest(".n26-model-card");
            const border = parseFloat(getComputedStyle(card).borderBottomWidth);
            return card.getBoundingClientRect().bottom - border - layer.getBoundingClientRect().bottom;
        }""") == pytest.approx(0, abs=0.5)
        for width in (320, 375):
            page.set_viewport_size({"width": width, "height": 812})
            page.evaluate("scrollTo(0, 0)")
            expect(first.get_by_role("tab", name="Card", exact=True)).to_be_in_viewport(
                ratio=1
            )
            assert first.bounding_box()["x"] == page.locator("h1").bounding_box()["x"]
            expect(page.locator("#gang-management")).to_be_hidden()
            for tab in (stash, state, actions, roster):
                tab.press("Enter")
                expect(tab).to_be_focused()
                expect(tab).to_have_attribute("aria-selected", "true")
                panels = page.locator(
                    ".n26-sheet-layout > [role=tabpanel]:visible, #gang-management > [role=tabpanel]:visible"
                )
                expect(panels).to_have_count(1)
                expect(panels).to_have_id(tab.get_attribute("aria-controls"))
                assert page.evaluate("scrollY") == 0
                assert (
                    panels.bounding_box()["y"]
                    > tab.bounding_box()["y"] + tab.bounding_box()["height"]
                )
                page.keyboard.press("Tab")
                expect(panels).to_be_focused()
                page.keyboard.press("Shift+Tab")
                expect(tab).to_be_focused()
            roster.press("End")
            expect(nav.get_by_role("tab").last).to_be_focused()
            page.keyboard.press("ArrowRight")
            expect(roster).to_be_focused()
            expect(first.get_by_role("tab", name="Card", exact=True)).to_be_in_viewport(
                ratio=1
            )

        page.evaluate("scrollTo(0, 0)")
        state.click()
        roster.click()
        page.go_back()
        expect(state).to_have_attribute("aria-selected", "true")
        assert page.evaluate("scrollY") == 0
        page.go_forward()
        expect(roster).to_have_attribute("aria-selected", "true")

        page.set_viewport_size({"width": 375, "height": 480})
        page.evaluate("scrollTo(0, 750)")
        expect(actions).to_be_in_viewport(ratio=1)
        actions.click()
        expect(page.locator("#roster-activities h2").first).to_be_in_viewport(ratio=1)
        assert (
            page.locator("#roster-activities").bounding_box()["y"]
            >= actions.bounding_box()["y"] + actions.bounding_box()["height"]
        )
        stash.click()
        page.go_back()
        expect(actions).to_have_attribute("aria-selected", "true")
        page.go_forward()
        expect(stash).to_have_attribute("aria-selected", "true")
        page.reload()
        expect(stash).to_have_attribute("aria-selected", "true")
        expect(first).to_be_hidden()
        roster.click()

        page.evaluate("scrollTo(0, 0)")
        for width in (768, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 900})
            # Allow for a reserved scrollbar on a 768px tablet.
            if width == 768:
                gutter = page.add_style_tag(content="body { max-width: 753px }")
            other = models.nth(1)
            assert first.bounding_box()["x"] < other.bounding_box()["x"]
            assert first.bounding_box()["y"] == other.bounding_box()["y"]
            tabs = first.get_by_role("tab", name="Card", exact=True)
            assert (
                tabs.bounding_box()["y"]
                == other.get_by_role("tab", name="Card", exact=True).bounding_box()["y"]
            )
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if width == 768:
                gutter.evaluate("style => style.remove()")
            if width <= 1024:
                expect(nav).to_be_visible()
                expect(page.locator("#gang-management")).to_be_hidden()
                state.click()
                expect(first).to_be_hidden()
                expect(page.locator("#n26-campaign-state")).to_be_visible()
                roster.click()
            else:
                expect(nav).to_be_hidden()
                expect(page.locator("#gang-management")).to_be_visible()
        # An enlarged characteristics table must be keyboard-scrollable.
        stats = first.get_by_role("table", name="Characteristics")
        area = stats.locator("..")
        expect(area).not_to_have_attribute("tabindex", "0")
        wide = page.add_style_tag(
            content='table[aria-label="Characteristics"] { min-width: 60rem }'
        )
        expect(area).to_have_attribute("tabindex", "0")
        area.press("ArrowRight")
        page.wait_for_function("el => el.scrollLeft > 0", arg=area.element_handle())
        wide.evaluate("style => style.remove()")
        expect(area).not_to_have_attribute("tabindex", "0")
        # A tall stash must never determine the height of the first pair.
        expect(nav).to_be_hidden()
        skip = page.get_by_role("link", name="Skip to gang management")
        skip.focus()
        expect(skip).to_be_in_viewport(ratio=1)
        skip.press("Enter")
        expect(page.locator("#gang-management")).to_be_focused()
        row = models.nth(2).bounding_box()
        page.locator("#roster-stash").evaluate("el => el.style.minHeight = '1200px'")
        assert models.nth(2).bounding_box() == row

        fallback = browser.new_page(
            viewport={"width": 375, "height": 812}, java_script_enabled=False
        )
        fallback.route("**/*", lambda route: local_asset(route, live_server.url))
        fallback.context.add_cookies(page.context.cookies())
        fallback.goto(live_server.url + reverse("n26-gang", args=[gang.pk]))
        native = fallback.get_by_label("Gang sections", exact=True)
        expect(fallback.locator("#roster")).to_be_visible()
        expect(fallback.locator("#gang-management")).to_be_hidden()
        for fragment in ("roster-stash", "stash", "n26-campaign-state", "campaign"):
            fallback.goto(
                live_server.url + reverse("n26-gang", args=[gang.pk]) + "#" + fragment
            )
            expect(fallback.locator("#roster")).to_be_hidden()
            target = "#roster-stash" if "stash" in fragment else "#n26-campaign-state"
            expect(fallback.locator(target)).to_be_visible()
        native.get_by_text("Actions", exact=True).click()
        expect(fallback.locator("#roster")).to_be_hidden()
        expect(fallback.locator("#roster-stash")).to_be_hidden()
        expect(fallback.locator("#roster-activities")).to_be_visible()
        fallback.set_viewport_size({"width": 1440, "height": 900})
        expect(fallback.locator("#roster")).to_be_visible()
        expect(fallback.locator("#roster-stash")).to_be_visible()
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_a_roster_card_without_an_action_leaves_no_gap_under_the_header(
    live_server,
    client,
    gang_type,
    campaign_type,
    counter_tracking,
    make_profile,
    make_statline,
):
    """A neighbour's available action must not reserve an empty band on this card."""
    from uuid import uuid4

    from n26.core.operations import operation
    from n26.library.authoring import apply_changes, create_action, create_outcome
    from n26.tests.sandbox.actions import hire

    owner = User.objects.create_user("roster-action-owner")
    campaign = found_campaign("Dust Falls", campaign_type, owner=owner)
    gang = found_gang("Ashen Choir", gang_type, owner=owner, budget=1000)
    profile = make_profile("Sister", price=50)
    make_statline(profile)
    hire(gang, profile, "Aster")
    busy = hire(gang, profile, "Briar")
    join_campaign(gang, campaign)
    outcome = create_outcome("Stand down", apply_changes())
    action = create_action("Brief the gang", "post_cycle", outcomes=[outcome])
    with operation(gang, actor=owner) as op:
        op.assign(action, miniature=busy)
        op.start_action(busy, action, uuid4())
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1100, "height": 900})
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        page.goto(live_server.url + reverse("n26-gang", args=[gang.pk]))
        expect(
            page.get_by_role("link", name="Actions available for Briar: Brief the gang")
        ).to_be_visible()
        idle_card = page.get_by_role("region", name="Aster model card")
        busy_card = page.get_by_role("region", name="Briar model card")
        idle_gap = idle_card.evaluate(
            """card => {
                const header = card.querySelector(".n26-model-header");
                const tabs = card.querySelector(".n26-model-card-panel-tabs");
                return tabs.getBoundingClientRect().top - header.getBoundingClientRect().bottom;
            }"""
        )
        busy_gap = busy_card.evaluate(
            """card => {
                const header = card.querySelector(".n26-model-header");
                const tabs = card.querySelector(".n26-model-card-panel-tabs");
                return tabs.getBoundingClientRect().top - header.getBoundingClientRect().bottom;
            }"""
        )
        assert idle_gap < 2, idle_gap
        assert busy_gap > 20, busy_gap
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_campaign_names_fit_and_different_statuses_keep_the_counts_aligned(
    live_server, client, campaign_type
):
    owner = User.objects.create_user("OverseerOfTheNorthernPromethiumExchange")
    UserProfile.objects.create(user=owner, timezone="UTC")
    long_name = "NorthernIndustrialDistrictFerrymenChampionship"
    found_campaign(long_name, campaign_type, owner=owner)
    found_campaign(
        "Sump Wars", campaign_type, owner=owner, status=Campaign.Status.IN_PROGRESS
    )
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        for path in (
            reverse("n26-dashboard", query={"tab": "Campaigns"}),
            reverse("n26-campaigns"),
        ):
            page.goto(live_server.url + path)
            expect(page.get_by_role("link", name=long_name)).to_be_visible()
            page.evaluate("document.fonts.ready")
            for width in (320, 1032, 1440):
                page.set_viewport_size({"width": width, "height": 900})
                for label in ("0 gangs", "0 battles"):
                    counts = page.get_by_text(label, exact=True).filter(visible=True)
                    expect(counts).to_have_count(2)
                    first, second = [item.bounding_box() for item in counts.all()]
                    assert abs(first["x"] - second["x"]) <= 1, (path, width, label)
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= innerWidth"
                ), (path, width)
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_search_keeps_room_for_the_query_at_large_text_sizes(
    live_server, client, gang_type
):
    owner = User.objects.create_user("Rook")
    found_gang("Ash Street Choir", gang_type, owner=owner)
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 320, "height": 812})
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        for view in ("n26-dashboard", "n26-gangs"):
            page.goto(live_server.url + reverse(view))
            page.evaluate("document.documentElement.style.fontSize = '200%'")
            field = page.get_by_role("searchbox", name="Search gangs")
            field.fill("Ash")
            clear = page.get_by_role("button", name="Clear search")
            expect(clear).to_be_visible()
            # The submit button and both icons used to squeeze the input to zero.
            assert field.evaluate("""e => {
                const css = getComputedStyle(e)
                const width = e.clientWidth - parseFloat(css.paddingLeft) - parseFloat(css.paddingRight)
                return width >= 3 * parseFloat(css.fontSize)
            }"""), view
            clear.click()
            expect(field).to_be_focused()
            expect(field).to_be_empty()
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_site_navigation_with_enlarged_text(live_server, client, gang_type):
    owner = User.objects.create_user("OverseerOfTheNorthernPromethiumExchange")
    gang = found_gang("Industrial District Ferrymen", gang_type, owner=owner)
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 812})
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        gang_path = reverse("n26-gang", args=[gang.pk])
        for signed_in, path in (
            (False, gang_path),
            (False, reverse("changelog")),
            (True, gang_path),
        ):
            if signed_in:
                page.context.add_cookies(
                    [
                        {
                            "url": live_server.url,
                            "name": cookie,
                            "value": client.cookies[cookie].value,
                        }
                    ]
                )
            with patch(
                "gyrinx.context_processors.Notification.objects.unread_count_for",
                return_value=103,
            ):
                page.goto(live_server.url + path)
            header = page.locator(".n26-site-nav")
            drawer = header.get_by_role("button", name="Open navigation menu")
            expect(drawer).to_be_visible()
            page.evaluate("document.documentElement.style.fontSize = '200%'")
            page.evaluate("document.fonts.ready")
            for width in (320, 375, 640, 768, 1440):
                page.set_viewport_size({"width": width, "height": 812})
                assert header.evaluate("e => e.scrollWidth <= e.clientWidth"), (
                    signed_in,
                    width,
                )
                if signed_in:
                    expect(header.get_by_role("group", name="Edition")).to_be_visible()
                    expect(
                        header.get_by_label("Switch to another gang")
                    ).to_be_visible()
                    account = header.get_by_label("Open account menu")
                    expect(account).to_be_visible()
                    badge = account.get_by_text("99+", exact=True)
                    expect(badge).to_be_visible()
                    # The count belongs to the account, even on two rows.
                    assert badge.evaluate("""badge => {
                        const a = badge.getBoundingClientRect();
                        const controls = badge.closest("header").querySelectorAll("a, button");
                        return [...controls].every(el => {
                            const b = el.getBoundingClientRect();
                            return el.contains(badge) || !b.width || a.right <= b.left
                                || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom;
                        });
                    }"""), width
                else:
                    expect(header.get_by_label("Toggle dark mode")).to_be_visible()
                    for label in ("Sign In", "Sign Up"):
                        expect(
                            header.get_by_role("link", name=label, exact=True)
                        ).to_be_visible()
                # Neighbouring members of a button group share one border.
                assert header.locator("a:visible, button:visible").evaluate_all("""items => {
                    const boxes = items.map(el => el.getBoundingClientRect());
                    const bar = items[0].closest("header").getBoundingClientRect();
                    return boxes.every((a, i) => a.left >= 0 && a.right <= innerWidth
                        && a.top >= bar.top && a.bottom <= bar.bottom
                        && items[i].contains(document.elementFromPoint(a.x+a.width/2, a.y+a.height/2))
                        && boxes.every((b,j) => i===j || a.left >= b.right-1 || b.left >= a.right-1
                            || a.top >= b.bottom || b.top >= a.bottom));
                }"""), (signed_in, width)
                expect(drawer).to_be_in_viewport(ratio=1)
            page.set_viewport_size({"width": 320, "height": 812})
            if signed_in:
                account = header.get_by_label("Open account menu")
                account.press("Enter")
                menu = header.get_by_role("menu")
                expect(menu).to_be_visible()
                assert menu.evaluate("el => el.scrollWidth <= el.clientWidth")
                page.keyboard.press("Escape")
                expect(account).to_be_focused()
            drawer.click()
            dialog = page.get_by_role("dialog", name="Navigation menu")
            expect(dialog).to_be_visible()
            brand = dialog.get_by_role("link", name="Gyrinx", exact=True)
            dice = dialog.get_by_role("link", name="Dice roller", exact=True)
            expect(dice).to_be_in_viewport(ratio=1)
            # Compare both boxes in one frame while the drawer slides in.
            assert brand.evaluate(
                "(brand, dice) => brand.getBoundingClientRect().right <= dice.getBoundingClientRect().left",
                dice.element_handle(),
            )
            page.keyboard.press("Escape")
            expect(drawer).to_be_focused()
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="set N26_DESIGN_CAPTURE to capture the gallery")
@pytest.mark.django_db(transaction=True)
def test_n26_examples_and_player_workflows_render_in_both_themes(
    live_server, client, gang_type, campaign_type, counter_tracking, make_profile
):
    assert CAPTURE
    assert set(FOCUS) <= catalog.BY_SLUG.keys()
    directory = Path(CAPTURE)
    directory.mkdir(parents=True, exist_ok=False)
    owner = User.objects.create_user("design-reader", is_staff=True)
    # The account badge needs a profile even on the very first page.
    UserProfile.objects.create(user=owner, timezone="UTC")
    # Campaign history displays creation times. Session expiry must use real time.
    with patch("django.utils.timezone.now", return_value=INSTANT):
        campaign = found_campaign("Dust Falls", campaign_type, owner=owner)
        gang = found_gang("Ashen Choir", gang_type, owner=owner, budget=235)
        leader = create_category("Fighters", "Leader")
        ganger = create_category("Fighters", "Ganger")
        queen = make_profile("Gang Queen", price=135, category=leader)
        hire_with_option(gang, queen, "Yolanda")
        make_profile("Sister", price=50, category=ganger)
        join_campaign(gang, campaign)
    client.force_login(owner)
    cookie = settings.SESSION_COOKIE_NAME
    widths = [375, 768, 1440] if FULL else [375, 1440]
    with (
        sync_playwright() as playwright,
        patch("n26.designsystem.sampledata.timezone") as clock,
    ):
        clock.now.return_value = INSTANT
        # Software rasterisation avoids GPU-dependent differences in glyph edges.
        browser = playwright.chromium.launch(
            args=["--disable-gpu", "--force-color-profile=srgb"]
        )
        (directory / "browser.txt").write_text(browser.version + "\n")
        workflows = []
        for width in widths:
            reports = {}
            for theme in ("light", "dark"):
                context = browser.new_context(
                    viewport={"width": width, "height": 900},
                    color_scheme=theme,
                    reduced_motion="reduce",
                    locale="en-GB",
                    timezone_id="UTC",
                    device_scale_factor=1,
                )
                # Snapshot fallbacks after parsing and before deferred modules mount.
                context.add_init_script("""
                    document.addEventListener("readystatechange", () => {
                        if (document.readyState === "interactive") {
                            const hosts = [...document.querySelectorAll("[data-react-module]")]
                                .map(host => [host, host.firstChild]);
                            window.islandsReady = () => hosts.every(([host, first]) => {
                                if (!host.isConnected) return true;
                                // Cotton cards paint through portals into the header and body.
                                if (host.dataset.reactName === "surface-texture" &&
                                    host.parentElement.matches(".n26-model-header"))
                                    return host.parentElement.querySelector(":scope > .n26-texture > svg");
                                return host.firstChild !== first;
                            });
                        }
                    });
                """)
                context.clock.set_fixed_time(INSTANT)
                # Use the system fallback font and keep test sessions on this server.
                context.route("**/*", lambda route: local_asset(route, live_server.url))
                if width == 375:
                    check_public_headers(
                        context, live_server.url, directory, theme, gang
                    )
                context.add_cookies(
                    [
                        {
                            "url": live_server.url,
                            "name": cookie,
                            "value": client.cookies[cookie].value,
                        }
                    ]
                )
                if width == 375:
                    check_authoring_header(context, live_server.url, directory, theme)
                    check_guest_nav_demo(context, live_server.url, directory, theme)
                reports[theme] = capture(
                    context,
                    live_server.url,
                    directory / f"{width}-{theme}",
                    theme,
                    gang,
                    campaign,
                )
                for name in (
                    "dashboard",
                    "gang",
                    "credits",
                    "credits/invalid",
                    "campaign",
                    "hire",
                ):
                    workflows.append((name, theme, reports[theme][name]))
                context.close()
            for name, light in reports["light"].items():
                dark = reports["dark"][name]
                assert dark["accent"] != light["accent"], name
                assert dark["background"] != light["background"], name
        browser.close()
    # Preserve all viewports for review even if an early one has a new finding.
    for name, theme, result in workflows:
        check_workflow(name, theme, result)
    gang.refresh_from_db()
    assert gang.credits == 100
    assert_reconciled(gang)


@pytest.mark.parametrize("name", ["credits", "credits/invalid"])
def test_dark_save_contrast_cannot_regress(name):
    result = {
        "layoutWidth": 375,
        "overflow": 0,
        "violations": [{"id": "color-contrast", "label": "Save"}],
    }
    with pytest.raises(AssertionError, match="Save"):
        check_workflow(name, "dark", result)


def test_a_new_contrast_failure_cannot_replace_an_allowed_one():
    result = {
        "layoutWidth": 375,
        "overflow": 0,
        "violations": [{"id": "color-contrast", "label": "Cancel"}],
    }
    with pytest.raises(AssertionError, match="Cancel"):
        check_workflow("credits", "dark", result)


def test_a_single_pixel_of_page_overflow_fails_the_workflow_check():
    with pytest.raises(AssertionError, match="campaign"):
        check_workflow(
            "campaign", "light", {"layoutWidth": 375, "overflow": 1, "violations": []}
        )


def test_the_gang_must_fit_even_with_a_browser_scrollbar():
    result = {"layoutWidth": 360, "overflow": 5, "violations": []}
    with pytest.raises(AssertionError, match="gang"):
        check_workflow("gang", "light", result)


def test_a_small_credits_target_fails_on_the_hire_page():
    result = {
        "overflow": 0,
        "violations": [{"id": "target-size", "label": "Credits"}],
        "layoutWidth": 375,
    }
    with pytest.raises(AssertionError, match="Credits"):
        check_workflow("hire", "light", result)


def test_a_second_small_campaign_link_fails_even_with_linux_fonts(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    result = {
        "layoutWidth": 1425,
        "overflow": 0,
        "violations": [{"id": "target-size", "label": "Ashen Choir"}],
    }
    check_workflow("campaign", "light", result)
    result["violations"].append({"id": "target-size", "label": "Invite players"})
    with pytest.raises(AssertionError, match="Invite players"):
        check_workflow("campaign", "light", result)


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_card_lab_keeps_actions_inline_and_equipment_in_sync(live_server, client):
    client.force_login(User.objects.create_user("lab-reader", is_staff=True))
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 375, "height": 812}, has_touch=True)
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        page.goto(live_server.url + reverse("designsystem:card_lab"))
        current = page.locator(".n26-lab-grid > section").first
        row = current.locator(".n26-inset-tabs")
        stripes = page.get_by_role("checkbox", name="Pixel stripes")
        header = current.locator(".n26-model-header")
        pattern = header.locator(".n26-texture > svg")
        for dark in (False, True):
            page.evaluate(
                "dark => document.documentElement.classList.toggle('dark', dark)", dark
            )
            expect(header).to_have_css("background-color", "rgb(0, 0, 0)")
            expect(header).to_have_css("color", "rgb(255, 255, 255)")
            expect(header.locator(".n26-model-profile")).to_have_css(
                "color", "rgb(255, 255, 255)"
            )
            expect(pattern).to_be_visible()
        page.emulate_media(media="print")
        expect(pattern).to_be_hidden()
        expect(header).to_have_css("background-image", "none")
        expect(header).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        page.emulate_media(media="screen")
        expect(stripes).to_be_checked()
        expect(pattern).to_be_visible()
        expect(header).to_have_css("background-image", "none")
        stripes.uncheck()
        expect(pattern).to_be_hidden()
        expect(header).to_have_css("background-color", "rgb(0, 0, 0)")
        expect(header).to_have_css("background-image", "none")
        page.get_by_role("button", name="Reset", exact=True).first.click()
        expect(stripes).to_be_checked()
        expect(pattern).to_be_visible()
        expect(header).to_have_css("background-image", "none")
        for width in (260, 290, 322, 358):
            page.get_by_role("slider", name="Card width").fill(str(width))
            expect(row).to_have_css("width", f"{width - 2}px")
            assert row.evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1 && el.offsetHeight < 40"
            )
        current.get_by_role("tab", name="Notes").click()
        expect(current.get_by_text("Keep the crew together.")).to_be_visible()
        page.locator("#lab-model").select_option(label="Nyx · Champion")
        page.get_by_role("slider", name="Card width").fill("260")
        weapons = current.locator(".n26-model-weapons")
        expect(weapons).to_have_css("width", "258px")
        assert weapons.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        page.get_by_role("slider", name="Card width").fill("480")
        stats = current.get_by_role("table", name="Characteristics")
        for table in (stats, weapons):
            widths = table.locator("tr:first-child th[title]").evaluate_all(
                "cells => cells.map(cell => cell.offsetWidth)"
            )
            assert max(widths) - min(widths) <= 1
            expect(table.locator("td:not(:first-child)").first).to_have_css(
                "vertical-align", "top"
            )
        for heading in stats.locator("th").all():
            expect(heading).to_have_css("border-bottom-width", "1px")
        for kit, rating in (("Breach", 205), ("Light kit", 190)):
            page.locator("#lab-kit").select_option(label=f"{kit} · {rating}¢")
            expect(current).to_contain_text(f"{rating}¢")
            expect(page.locator(".n26-print-card-badge")).to_have_text(f"{rating}¢")
        page.locator("#lab-view").select_option(label="Logged out")
        expect(current.get_by_role("button", name="More actions for")).to_have_count(0)
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
def test_catalogue_remembers_desktop_collapse_without_hiding_mobile_navigation(
    live_server, client
):
    client.force_login(User.objects.create_user("catalogue-reader", is_staff=True))
    cookie = settings.SESSION_COOKIE_NAME
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 800})
        page.route("**/*", lambda route: local_asset(route, live_server.url))
        page.context.add_cookies(
            [
                {
                    "url": live_server.url,
                    "name": cookie,
                    "value": client.cookies[cookie].value,
                }
            ]
        )
        page.goto(live_server.url + reverse("designsystem:index"))
        page.get_by_role("button", name="Collapse sidebar").press("Enter")
        expect(page.locator("#component-filter")).to_be_hidden()
        page.goto(live_server.url + reverse("designsystem:card_lab"))
        expand = page.get_by_role("button", name="Expand sidebar")
        expect(expand).to_have_attribute("aria-expanded", "false")
        page.set_viewport_size({"width": 375, "height": 800})
        page.get_by_role("button", name="Open navigation").click()
        expect(page.locator("#component-filter")).to_be_visible()
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 1280, "height": 800})
        expand.click()
        expect(page.locator("#component-filter")).to_be_visible()
        browser.close()


@pytest.mark.skipif(not CAPTURE, reason="requires the design browser and stylesheet")
@pytest.mark.django_db(transaction=True)
class TestPageDrafts:
    @pytest.fixture
    def editor(self, live_server, admin_user, client, settings, site):
        settings.FLATPAGE_EDITOR_ENABLED = True
        settings.ADMIN_REQUIRE_MFA = False
        client.force_login(admin_user)
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(
                viewport={"width": 390, "height": 844}, reduced_motion="reduce"
            )
            context.route("**/*", lambda route: local_asset(route, live_server.url))
            page = context.new_page()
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

    def test_changelog_draft_survives_reload_before_publication(
        self, editor, live_server, settings
    ):
        settings.CHANGELOG_EDITOR_ENABLED = True
        editor.goto(live_server.url + reverse("changelog-list"))
        editor.get_by_role("link", name="New entry", exact=True).click()
        title = editor.get_by_label("Entry title", exact=True)
        title.fill("Outpost improvements")
        editor.locator(".fp-body").click()
        editor.keyboard.type("Visit the trading post.")
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        expect(editor).to_have_url(re.compile("/drafts/[^/]+/edit/$"))
        editor.reload()
        expect(title).to_have_value("Outpost improvements")
        expect(editor.locator(".fp-body")).to_contain_text("Visit the trading post.")
        reader = editor.context.browser.new_page()
        index = live_server.url + reverse("changelog")
        assert "Outpost improvements" not in reader.request.get(index).text()
        editor.get_by_role("button", name="Publish…", exact=True).click()
        editor.get_by_role("button", name="Publish entry", exact=True).click()
        expect(editor).to_have_url(re.compile("/changelog/[^/]+/edit/$"))
        entry_id = editor.url.split("/")[-3]
        reader.goto(live_server.url + reverse("changelog-entry", args=[entry_id]))
        expect(
            reader.get_by_text("Visit the trading post.", exact=True)
        ).to_be_visible()
        reader.close()

    def test_a_writer_can_resume_a_new_page_and_restore_work_without_changing_the_live_copy(
        self, editor, live_server
    ):
        def click(name):
            editor.get_by_role("button", name=name, exact=True).click()

        editor.goto(live_server.url + reverse("flatpage-new"))
        title = editor.get_by_label("Page title", exact=True)
        title.fill("Outpost guide")
        editor.locator(".fp-body").click()
        editor.keyboard.type("Find the trading post.")
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        expect(editor).to_have_url(re.compile("/drafts/[^/]+/edit/$"))
        draft_url = editor.url
        editor.reload()
        expect(title).to_have_value("Outpost guide")
        expect(editor.locator(".fp-body")).to_contain_text("Find the trading post.")
        live = live_server.url + "/outpost-guide/"
        reader = editor.context.browser.new_page()
        assert reader.request.get(live).status == 404
        click("Publish…")
        editor.get_by_label("Who can read this page?", exact=True).select_option(
            "public"
        )
        click("Publish page")
        expect(editor).to_have_url(re.compile("/pages/[0-9]+/edit/$"))
        live_editor = editor.url
        editor.goto(draft_url)
        expect(editor).to_have_url(live_editor)
        assert "Outpost guide" in reader.request.get(live).text()

        title.fill("The market")
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        assert "The market" not in reader.request.get(live).text()
        click("Publish…")
        with editor.expect_navigation():
            click("Publish changes")
        assert "The market" in reader.request.get(live).text()

        click("Page actions")
        editor.get_by_role("menuitem", name="Version history").click()
        click("Preview version 1")
        expect(
            editor.frame_locator(".fp-preview").get_by_text("Outpost guide", exact=True)
        ).to_be_visible()
        click("Restore")
        with editor.expect_navigation():
            click("Restore draft")
        expect(title).to_have_value("Outpost guide")
        assert "The market" in reader.request.get(live).text()
        assert editor.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def test_paste_and_format_a_carousel_answer_then_reopen_the_draft(
        self, editor, live_server
    ):
        def paste(target, html):
            target.click()
            target.evaluate(
                """(node, html) => {
                    const clipboardData = new DataTransfer();
                    clipboardData.setData("text/html", html);
                    clipboardData.setData("text/plain", "Plain fallback");
                    node.dispatchEvent(new ClipboardEvent("paste", {
                        clipboardData, bubbles: true, cancelable: true,
                    }));
                }""",
                html,
            )

        editor.goto(live_server.url + reverse("flatpage-new"))
        editor.get_by_label("Page title", exact=True).fill("The market")
        body = editor.get_by_label("Page content", exact=True)
        paste(
            body,
            '<p>Visit the <a href="/help/">market</a>.</p><ol><li>Trade</li><li>Sell</li></ol>',
        )
        expect(body.locator("ol li")).to_have_count(2)
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        editor.get_by_role("button", name="Insert", exact=True).click()
        editor.get_by_role("option", name="FAQ carousel").click()
        dialog = editor.get_by_role("dialog")
        dialog.get_by_label("Heading", exact=True).fill("Trading")
        dialog.get_by_label("Question 1", exact=True).fill("What should I bring?")
        answer = dialog.get_by_label("Answer 1", exact=True)
        paste(
            answer,
            "<p>Bring <strong>credits</strong></p><ul><li>Cash</li><li>Gear</li></ul>",
        )
        expect(answer.locator("ul li")).to_have_count(2)
        answer.get_by_text("Gear", exact=True).dblclick()
        editor.keyboard.press("ArrowRight")
        editor.keyboard.press("Enter")
        editor.keyboard.type("Supplies")
        expect(answer.locator("ul li")).to_have_text(["Cash", "Gear", "Supplies"])
        answer.get_by_text("credits", exact=True).dblclick()
        dialog.get_by_role("button", name="Link", exact=True).click()
        link = dialog.get_by_label("Link URL")
        link.fill("/credits/")
        expect(dialog.get_by_role("button", name="Apply", exact=True)).to_be_disabled()
        expect(dialog.get_by_role("button", name="Add question")).to_be_disabled()
        link.press("Enter")
        expect(answer.locator(".fp-link")).to_have_text("credits")
        answer.get_by_text("credits", exact=True).dblclick()
        dialog.get_by_role("button", name="Highlight colour").click()
        dialog.get_by_text("Green", exact=True).click()
        expect(answer.locator(".fp-link mark.highlight-green")).to_have_text("credits")
        dialog.get_by_role("button", name="Apply", exact=True).click()
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        editor.reload()
        expect(body.locator(".slides .fp-link mark")).to_have_text("credits")
        editor.get_by_role("button", name="Preview", exact=True).click()
        reader = editor.frame_locator(".fp-preview")
        expect(reader.locator('a[href="/help/"]')).to_have_text("market")
        expect(
            reader.locator('.slides a[href="/credits/"] strong mark.highlight-green')
        ).to_have_text("credits")
        expect(reader.locator(".slides ul li")).to_have_text(
            ["Cash", "Gear", "Supplies"]
        )
        assert editor.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def test_mobile_preview_can_show_a_full_width_image_with_a_separate_cover(
        self, editor, live_server, settings, tmp_path
    ):
        from io import BytesIO

        from PIL import Image

        settings.MEDIA_ROOT = tmp_path
        settings.MEDIA_URL = "/media/"
        settings.CDN_DOMAIN = ""
        settings.STORAGES = {
            **settings.STORAGES,
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        }
        editor.set_viewport_size({"width": 1120, "height": 840})
        editor.goto(live_server.url + reverse("flatpage-new"))
        editor.get_by_label("Page title", exact=True).fill("The outpost")
        editor.get_by_role("button", name="Insert", exact=True).click()
        editor.get_by_role("option", name="Image", exact=True).click()
        dialog = editor.get_by_role("dialog")
        dialog.get_by_label("Image URL", exact=True).fill(
            "/static/n26/scenarios/deployment-1.png"
        )
        dialog.get_by_label("Alternative text", exact=True).fill("The gate")
        dialog.get_by_label("Desktop width", exact=True).fill("66%")
        dialog.get_by_label("Mobile width", exact=True).select_option(
            label="Full width"
        )
        dialog.get_by_role("button", name="Apply").click()
        editor.get_by_role("button", name="Page actions").click()
        editor.get_by_role("menuitem", name="Social cover").click()
        data = BytesIO()
        Image.new("RGB", (1200, 630), "navy").save(data, format="PNG")
        dialog.get_by_label("Upload cover").set_input_files(
            {"name": "sky.png", "mimeType": "image/png", "buffer": data.getvalue()}
        )
        dialog.get_by_label("Alternative text", exact=True).fill("Night sky")
        dialog.get_by_role("button", name="Apply").click()
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        editor.reload()
        editor.get_by_role("button", name="Preview", exact=True).click()
        frame = editor.frame_locator(".fp-preview")
        image = frame.get_by_alt_text("The gate")
        expect(image).to_have_attribute("width", "66%")
        expect(frame.locator("img")).to_have_count(1)
        ratio = "el => el.getBoundingClientRect().width / el.parentElement.getBoundingClientRect().width"
        assert image.evaluate(ratio) == pytest.approx(0.66, abs=0.01)
        editor.get_by_role("button", name="Mobile preview").click()
        expect(editor.locator(".fp-preview")).to_have_attribute("data-mobile", "true")
        assert image.evaluate(ratio) == pytest.approx(1, abs=0.01)
        editor.get_by_role("button", name="Page actions").click()
        editor.get_by_role("menuitem", name="Social cover").click()
        expect(dialog.get_by_alt_text("Night sky")).to_have_attribute(
            "src", re.compile("^/media/")
        )
        expect(dialog.locator("input[type=file]")).to_have_count(0)

    def test_two_tabs_cannot_confirm_different_audiences_for_the_same_text(
        self, editor, live_server
    ):
        def details(tab, audience):
            tab.get_by_role("button", name="Page actions").click()
            tab.get_by_role("menuitem", name="Page details").click()
            tab.get_by_label("Page path", exact=True).fill("/meeting/")
            tab.get_by_label("Who can read this page?", exact=True).select_option(
                audience
            )
            with tab.expect_response("**/drafts/*/save/") as saved:
                tab.get_by_role("dialog").get_by_role(
                    "button", name="Save draft"
                ).click()
            assert saved.value.status == 200
            expect(tab.get_by_role("dialog")).to_have_count(0)

        editor.on("dialog", lambda dialog: dialog.accept())
        editor.goto(live_server.url + reverse("flatpage-new"))
        title = editor.get_by_label("Page title", exact=True)
        title.fill("Meeting")
        editor.locator(".fp-body").click()
        editor.keyboard.type("Meet at the gate.")
        editor.keyboard.press("Control+s")
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        details(editor, "signed-in")
        other = editor.context.new_page()
        other.goto(editor.url)
        other.get_by_label("Page title", exact=True).fill("Meeting time")
        details(other, "public")

        title.fill("Meeting time")
        with editor.expect_response("**/drafts/*/save/") as stale:
            editor.keyboard.press("Control+s")
        assert stale.value.status == 409
        expect(editor.get_by_role("button", name="Publish…")).to_be_disabled()
        expect(editor.get_by_role("button", name="Retry save")).to_have_count(0)
        local = editor.get_by_label("Unsaved text")
        expect(local).to_have_value(re.compile("Meeting time"))
        assert editor.request.get(live_server.url + "/meeting/").status == 404

        other.get_by_role("button", name="Publish…").click()
        other.get_by_role("button", name="Publish page").click()
        expect(other).to_have_url(re.compile("/pages/[0-9]+/edit/$"))
        editor.reload()
        expect(editor).to_have_url(other.url)
        expect(
            editor.get_by_text("This page was published", exact=False)
        ).to_be_visible()
        expect(local).to_have_value(re.compile("Meet at the gate"))
        expect(editor.get_by_role("button", name="Retry save")).to_have_count(0)
        assert editor.evaluate("document.documentElement.scrollWidth <= innerWidth")

    def test_returning_from_preview_keeps_the_writing_position(
        self, editor, live_server
    ):
        editor.goto(live_server.url + reverse("flatpage-new"))
        editor.get_by_label("Page title", exact=True).fill("Market days")
        editor.locator(".fp-body").click()
        editor.keyboard.insert_text("The market opens on Friday. " * 120)
        scroll = editor.evaluate(
            "() => { window.scrollTo(0, 950); return window.scrollY; }"
        )
        assert scroll > 500
        editor.get_by_role("button", name="Preview", exact=True).click()
        expect(editor.locator(".fp-preview")).to_be_visible()
        assert editor.evaluate("window.scrollY") == 0
        editor.get_by_role("button", name="Write", exact=True).click()
        expect(editor.locator(".fp-body")).to_be_visible()
        assert abs(editor.evaluate("window.scrollY") - scroll) <= 1
        editor.get_by_role("button", name="Preview", exact=True).click()
        expect(editor.locator(".fp-preview")).to_be_visible()
        expect(
            editor.get_by_role("button", name="Mobile preview", exact=True)
        ).to_be_hidden()
        editor.set_viewport_size({"width": 1280, "height": 760})
        editor.get_by_role("button", name="Mobile preview", exact=True).click()
        assert editor.locator(".fp-preview").evaluate("node => node.offsetWidth") == 390

    def test_retry_after_publication_loses_its_response(self, editor, live_server):
        published = []

        def lose_confirmation(route):
            response = route.fetch()
            assert response.status == 200
            published.append(response.json()["edit"])
            route.abort()

        editor.goto(live_server.url + reverse("flatpage-new"))
        editor.get_by_label("Page title", exact=True).fill("Market guide")
        editor.locator(".fp-body").click()
        editor.keyboard.type("Bring a roster.")
        editor.get_by_role("button", name="Publish…", exact=True).click()
        editor.get_by_label("Who can read this page?", exact=True).select_option(
            "public"
        )
        publish = editor.get_by_role("button", name="Publish page", exact=True)
        editor.route("**/drafts/*/publish/", lose_confirmation, times=1)
        publish.click()
        expect(
            editor.get_by_text("Could not confirm publication.", exact=False)
        ).to_be_visible()
        reader = editor.context.browser.new_page()
        assert (
            "Bring a roster."
            in reader.request.get(live_server.url + "/market-guide/").text()
        )
        publish.click()
        expect(editor).to_have_url(live_server.url + published[0])
        editor.get_by_role("button", name="Page actions").click()
        editor.get_by_role("menuitem", name="Version history").click()
        expect(
            editor.get_by_role("button", name=re.compile(r"Preview version "))
        ).to_have_count(1)

    def test_autosave_leaves_the_caret_alone_and_preserves_later_edits(
        self, editor, live_server
    ):
        delayed = []
        editor.route("**/drafts/*/save/", lambda route: delayed.append(route), times=1)
        editor.goto(live_server.url + reverse("flatpage-new"))
        title = editor.get_by_label("Page title", exact=True)
        title.fill("Market guide")
        body = editor.locator(".fp-body")
        body.click()
        editor.keyboard.type("Bring a roster")
        expect(editor.get_by_text("Saving…", exact=True)).to_be_visible(timeout=8000)
        expect(body).to_be_focused()
        editor.keyboard.type(" and a pencil.")
        expect(body).to_contain_text("Bring a roster and a pencil.")
        delayed[0].continue_()
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible(
            timeout=8000
        )
        expect(body).to_be_focused()
        editor.reload()
        expect(body).to_contain_text("Bring a roster and a pencil.")
        reader = editor.context.browser.new_page()
        assert reader.request.get(live_server.url + "/market-guide/").status == 404

    @pytest.mark.parametrize("long_page", [False, True], ids=["empty", "long"])
    def test_slash_menu_and_block_form_survive_an_interrupted_autosave(
        self, editor, live_server, long_page
    ):
        delayed = []
        editor.route("**/drafts/*/save/", lambda route: delayed.append(route), times=1)
        editor.goto(live_server.url + reverse("flatpage-new"))
        prompt = editor.get_by_text("Start writing or type / to insert a block")
        expect(prompt).to_be_visible()
        editor.get_by_label("Page title", exact=True).fill("Outpost directions")
        expect(editor.get_by_text("Saving…", exact=True)).to_be_visible(timeout=8000)
        editor.locator(".fp-body").click()
        if long_page:
            editor.keyboard.insert_text("Follow the road. " * 150)
            editor.keyboard.press("Enter")
        editor.keyboard.press("/")
        picker = editor.get_by_role("combobox", name="Find a block")
        expect(picker).to_be_focused()
        picker.fill("Question")
        picker.press("Enter")
        field = editor.get_by_role("textbox", name="Question", exact=True)
        field.fill("Where is the gate?")
        delayed[0].abort()
        expect(editor.get_by_text("Save interrupted", exact=True)).to_be_visible()
        expect(field).to_be_focused()
        expect(field).to_have_value("Where is the gate?")
        editor.get_by_role("button", name="Apply", exact=True).click()
        review = editor.get_by_role("button", name="Review text", exact=True)
        expect(review).to_be_in_viewport()
        review.click()
        expect(editor.get_by_label("Unsaved text")).to_have_value(
            re.compile("Where is the gate")
        )
        with editor.expect_navigation():
            editor.get_by_role("button", name="Retry save", exact=True).click()
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        expect(
            editor.get_by_role("button", name="Edit Where is the gate?")
        ).to_be_visible()
        expect(prompt).to_have_count(0)

    @pytest.fixture
    def new_session(self, admin_user, settings):
        from django.test import Client

        login = Client()
        login.force_login(admin_user)
        return login.cookies[settings.SESSION_COOKIE_NAME].value

    def test_reauthentication_retries_the_same_save_after_losing_its_receipt(
        self, new_session, editor, live_server, settings
    ):
        attempts = []

        def lose_receipt(route):
            attempts.append(route.request)
            response = route.fetch()
            assert response.status == 200
            route.abort()

        editor.on("dialog", lambda dialog: dialog.accept())
        editor.route("**/drafts/*/save/", lose_receipt, times=1)
        editor.goto(live_server.url + reverse("flatpage-new"))
        title = editor.get_by_label("Page title", exact=True)
        title.fill("Interrupted work")
        expect(editor.get_by_text("Save interrupted", exact=True)).to_be_visible(
            timeout=8000
        )
        expect(editor).to_have_url(re.compile(r"/new/\?resume="))
        editor.context.clear_cookies()
        editor.context.add_cookies(
            [
                {
                    "name": settings.SESSION_COOKIE_NAME,
                    "value": new_session,
                    "url": live_server.url,
                }
            ]
        )
        editor.reload()
        expect(editor).to_have_url(re.compile("/drafts/[^/]+/edit/$"))
        expect(title).to_have_value("Interrupted work")
        expect(editor.get_by_text("Save interrupted", exact=True)).to_be_visible()
        with editor.expect_response("**/drafts/*/save/") as retried:
            editor.get_by_role("button", name="Retry save").click()
        response = retried.value
        assert response.status == 200
        assert response.request.url == attempts[0].url
        assert response.request.post_data == attempts[0].post_data
        assert (
            response.request.headers["x-csrftoken"]
            != attempts[0].headers["x-csrftoken"]
        )
        expect(editor.get_by_text("Draft saved", exact=True)).to_be_visible()
        assert (
            editor.evaluate(
                "Object.keys(sessionStorage).filter(key=>key.startsWith('page-draft:'))"
            )
            == []
        )
