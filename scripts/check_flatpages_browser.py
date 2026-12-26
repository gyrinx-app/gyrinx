#!/usr/bin/env python3
"""Exercise a running Help page in Google Chrome, or Playwright's Chromium without it.

Run through .codex/run.sh against the worktree server. Optional screenshots are
saved locally; this command neither seeds data nor changes application records.
"""

import argparse
from pathlib import Path

from playwright.sync_api import Error, expect, sync_playwright


def check(
    page,
    url,
    width,
    screenshot_dir=None,
    theme="light",
    with_toc=True,
    check_hierarchy=False,
):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # The initial article position and visible branches must survive Alpine startup.
    page.add_init_script(
        """(() => {
            window.flatpageLayout = () => ({
                headingOffset: document.querySelector('.flatpage-header').getBoundingClientRect().top
                    - document.querySelector('.flatpage-main').getBoundingClientRect().top,
                links: [...document.querySelectorAll('.flatpage-help-nav a')]
                    .filter(link => link.getClientRects().length)
                    .map(link => link.pathname),
            });
            document.addEventListener('alpine:init', () => {
                window.initialLayout = window.flatpageLayout();
            });
        })()"""
    )
    page.goto(url)
    page.wait_for_function("window.Alpine !== undefined")
    page.locator(".flatpage-prose").wait_for()
    initial = page.evaluate("window.initialLayout")
    settled = page.evaluate("window.flatpageLayout()")
    assert initial == settled, (width, initial, settled)
    # The toolbar is a developer control, not part of the application layout.
    page.add_style_tag(content="#djDebugRoot { display: none !important; }")
    assert page.locator("main").count() == 1
    assert not page.evaluate("document.documentElement.scrollWidth > innerWidth"), width

    if width < 1024:
        expect(page.locator(".flatpage-help-nav")).not_to_be_visible()
        browse = page.get_by_role("button", name="Help & documentation", exact=True)
        expect(browse).to_be_visible()
        assert (
            abs(
                browse.bounding_box()["x"]
                - page.locator(".flatpage-main").bounding_box()["x"]
            )
            < 2
        ), "The menu stays at the left edge, including pages without a ToC."
        browse.focus()
        browse.press("Enter")
        drawer = page.get_by_role("dialog", name="Help & documentation", exact=True)
        expect(drawer).to_be_visible()
        expect(drawer.locator('a[aria-current="page"]')).to_be_visible()
        expect(drawer.get_by_role("button", name="Close", exact=True)).to_be_focused()
        page.keyboard.press("Tab")
        assert drawer.evaluate("element => element.contains(document.activeElement)")
        if screenshot_dir and width == 375:
            page.wait_for_timeout(350)  # Finish the drawer transition before capture.
            page.screenshot(path=str(screenshot_dir / f"help-drawer-{theme}.png"))
        page.keyboard.press("Escape")
        expect(drawer).not_to_be_visible()
        expect(browse).to_be_focused()
    else:
        expect(page.locator(".flatpage-help-nav")).to_be_visible()
        expect(page.locator(".flatpage-layout")).to_have_css("display", "grid")

    if check_hierarchy:
        hierarchy = page.evaluate(
            """() => {
                const article = document.querySelector('.flatpage-prose');
                const header = document.querySelector('.flatpage-header');
                const sections = [...article.querySelectorAll(':scope > h2')];
                const h4 = article.querySelector('h4');
                const accentProbe = document.createElement('span');
                accentProbe.style.color = 'var(--color-accent-text)';
                document.body.append(accentProbe);
                const result = {
                    sectionCount: sections.length,
                    headerBorder: getComputedStyle(header).borderBottomWidth,
                    headerWidth: header.getBoundingClientRect().width,
                    articleWidth: article.getBoundingClientRect().width,
                    firstElementIsH2: article.firstElementChild === sections[0],
                    firstSectionBorder: sections[0]
                        ? getComputedStyle(sections[0]).borderTopWidth
                        : null,
                    secondSectionBorder: sections[1]
                        ? getComputedStyle(sections[1]).borderTopWidth
                        : null,
                    h4Color: h4 ? getComputedStyle(h4).color : null,
                    accentColor: getComputedStyle(accentProbe).color,
                };
                accentProbe.remove();
                return result;
            }"""
        )
        assert hierarchy["sectionCount"] >= 2, hierarchy
        assert hierarchy["headerBorder"] != "0px", hierarchy
        assert abs(hierarchy["headerWidth"] - hierarchy["articleWidth"]) < 1, hierarchy
        if hierarchy["firstElementIsH2"]:
            assert hierarchy["firstSectionBorder"] == "0px", hierarchy
        assert hierarchy["secondSectionBorder"] != "0px", hierarchy
        assert hierarchy["h4Color"] == hierarchy["accentColor"], hierarchy

    if not with_toc:
        expect(
            page.get_by_role("button", name="On this page", exact=True)
        ).to_have_count(0)
        expect(page.locator(".flatpage-toc")).to_have_count(0)
    elif width < 1280:
        trigger = page.get_by_role("button", name="On this page", exact=True)
        expect(trigger).to_be_visible()
        trigger.focus()
        trigger.press("Enter")
        panel = page.get_by_role("dialog", name="On this page", exact=True)
        expect(panel).to_be_visible()
        first_link = panel.locator('a[href^="#"]').first
        expect(first_link).to_be_focused()
        bounds = panel.bounding_box()
        assert bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= width + 1
        assert bounds["y"] >= 0 and bounds["y"] + bounds["height"] <= 951
        if screenshot_dir and width == 375:
            expect(panel).to_have_css("opacity", "1")
            page.screenshot(path=str(screenshot_dir / f"help-toc-{theme}.png"))
        page.keyboard.press("Escape")
        expect(panel).not_to_be_visible()
        expect(trigger).to_be_focused()
        trigger.press("Enter")
        last_link = panel.locator('a[href^="#"]').last
        target = last_link.get_attribute("href")
        last_link.click()
        expect(panel).not_to_be_visible()
        expect(trigger).to_be_focused()
        assert page.evaluate("location.hash") == target
        heading_top = page.evaluate(
            "document.getElementById(decodeURIComponent(location.hash.slice(1)))"
            ".getBoundingClientRect().top"
        )
        tools_bottom = (
            page.locator(".flatpage-mobile-tools").bounding_box()["y"]
            + page.locator(".flatpage-mobile-tools").bounding_box()["height"]
        )
        assert heading_top < page.evaluate("innerHeight"), (
            "Returning focus must not scroll away from the selected section."
        )
        assert heading_top >= tools_bottom - 1, (
            "The selected heading must sit below the sticky mobile tools bar."
        )
        expect(
            page.locator(f'.flatpage-toc-list a[href="{target}"]').first
        ).to_have_attribute("aria-current", "location")
        page.evaluate("window.scrollTo(0, 900)")
        tools = page.locator(".flatpage-mobile-tools")
        expect(tools).to_have_css("position", "sticky")
        sticky_box = tools.bounding_box()
        nav_bottom = page.locator(".n26-site-nav").bounding_box()
        assert abs(sticky_box["y"] - (nav_bottom["y"] + nav_bottom["height"])) < 2, (
            "The mobile tools bar stays under the sticky site header while scrolling."
        )
    else:
        expect(
            page.get_by_role("button", name="On this page", exact=True)
        ).not_to_be_visible()
        toc = page.locator(".flatpage-toc")
        expect(toc).to_be_visible()
        if check_hierarchy:
            sticky = toc.locator(".flatpage-sticky-nav")
            page.evaluate("window.scrollTo(0, 1200)")
            expect(sticky).to_have_css("position", "sticky")
            assert abs(sticky.bounding_box()["y"] - 80) < 2
            page.evaluate("window.scrollTo(0, 0)")
        links = toc.locator('a[href^="#"]')
        link = links.nth(1) if check_hierarchy else links.last
        target = link.get_attribute("href")
        link.click()
        assert page.evaluate("location.hash") == target
        expect(link).to_have_attribute("aria-current", "location")

    page.evaluate("window.scrollTo(0, 0)")
    if screenshot_dir:
        page.screenshot(path=str(screenshot_dir / f"help-{width}-{theme}.png"))
    assert not errors, errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", help="Local Help page with at least two h2/h3 headings.")
    parser.add_argument("--screenshots", type=Path)
    toc_mode = parser.add_mutually_exclusive_group()
    toc_mode.add_argument(
        "--no-toc",
        action="store_true",
        help="Check a page with fewer than two h2/h3 headings.",
    )
    toc_mode.add_argument(
        "--check-hierarchy",
        action="store_true",
        help="Require h2 section dividers, an accent h4 and a sticky desktop ToC.",
    )
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        # Prefer the installed Google Chrome: it updates itself, so it gets
        # browser security fixes before Playwright bundles them.
        try:
            browser = playwright.chromium.launch(channel="chrome")
        except Error:
            browser = playwright.chromium.launch()
        for theme in ("light", "dark"):
            for width in (375, 768, 1024, 1440):
                context = browser.new_context(
                    viewport={"width": width, "height": 950}, color_scheme=theme
                )
                page = context.new_page()
                check(
                    page,
                    args.url,
                    width,
                    args.screenshots,
                    theme,
                    with_toc=not args.no_toc,
                    check_hierarchy=args.check_hierarchy,
                )
                context.close()
                print(f"PASS {width}px {theme}")
        context = browser.new_context(
            viewport={"width": 375, "height": 950}, java_script_enabled=False
        )
        page = context.new_page()
        page.goto(args.url)
        expect(page.locator(".flatpage-mobile-tools")).not_to_be_visible()
        labels = (
            ("Help & documentation",)
            if args.no_toc
            else ("Help & documentation", "On this page")
        )
        for label in labels:
            disclosure = page.locator(".flatpage-noscript-nav").filter(
                has=page.locator("summary", has_text=label)
            )
            disclosure.locator("summary").click()
            expect(disclosure.locator("a").first).to_be_visible()
            expect(disclosure.locator("a:visible")).to_have_count(
                disclosure.locator("a").count()
            )
        assert not page.evaluate("document.documentElement.scrollWidth > innerWidth")
        context.close()
        browser.close()
        print("PASS JavaScript disabled")


if __name__ == "__main__":
    main()
