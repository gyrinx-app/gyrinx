import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";
const browser = await chromium.launch({
    executablePath:
        process.env.CHROME_PATH ||
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    headless: true,
});
const base = process.env.BASE_URL || "http://127.0.0.1:8776";
mkdirSync("qa/latest-layout", { recursive: true });
const page = await browser.newPage({
        viewport: { width: 1440, height: 1050 },
        reducedMotion: "reduce",
    }),
    errors = [];
page.on("pageerror", (error) => errors.push(error.message));
const manager = page.getByRole("dialog", { name: "Card Manager", exact: true });
const row = (id) => manager.locator(`[data-card-id="${id}"]`);
const open = () =>
    page.getByRole("button", { name: "Card Manager", exact: true }).click();
try {
    await page.goto(`${base}/gang/?names=short`);
    await page
        .getByRole("button", { name: "Card Manager", exact: true })
        .waitFor();
    await page.evaluate(() => document.fonts.ready);
    const roster = await page
        .getByRole("region", { name: "Roster", exact: true })
        .boundingBox();
    const sidebar = await page
        .getByRole("complementary", { name: "Gang management", exact: true })
        .boundingBox();
    assert(
        sidebar.x > roster.x + roster.width,
        "The current wide-screen sidebar sits beside the roster.",
    );
    const nyx = page.locator('[data-flip="card-nyx"]');
    await nyx.getByRole("tab", { name: "Lore", exact: true }).click();
    await open();
    await row("nyx").getByRole("checkbox").check();
    await manager
        .getByRole("button", { name: "Move selected down", exact: true })
        .click();
    await manager.getByRole("button", { name: "Save", exact: true }).click();
    const order = await page
        .locator(".n26-roster-grid > [data-flip]")
        .evaluateAll((nodes) => nodes.map((n) => n.dataset.flip));
    assert(order.indexOf("card-nyx") > order.indexOf("card-ash"));
    assert.equal(
        await nyx
            .getByRole("tab", { name: "Lore", exact: true })
            .getAttribute("aria-selected"),
        "true",
        "The current card tabs keep their state after reordering.",
    );
    await open();
    await row("nyx").locator(".cm-visibility").click();
    await manager.getByRole("button", { name: "Save", exact: true }).click();
    assert.equal(await nyx.count(), 1);
    assert.equal(await nyx.isVisible(), false);
    await open();
    await row("nyx").locator(".cm-visibility").click();
    await manager.getByRole("button", { name: "Save", exact: true }).click();
    assert.equal(await nyx.isVisible(), true);
    assert.equal(
        await nyx
            .getByRole("tab", { name: "Lore", exact: true })
            .getAttribute("aria-selected"),
        "true",
    );
    await nyx.getByRole("tab", { name: "Card", exact: true }).click();
    await open();
    await row("nyx").getByRole("checkbox").check();
    await row("ash").getByRole("checkbox").check();
    await manager.getByRole("button", { name: "Group", exact: true }).click();
    const heading = manager
        .locator(".cm-group-header")
        .filter({ hasText: "Card group" });
    assert.equal(
        await heading
            .getByRole("button", { name: "Show group box", exact: true })
            .getAttribute("aria-pressed"),
        "true",
    );
    await heading
        .getByRole("button", {
            name: "Group colour for Card group",
            exact: true,
        })
        .click();
    await manager
        .getByRole("button", { name: "Violet group colour", exact: true })
        .click();
    await page.keyboard.press("Escape");
    await manager.getByRole("button", { name: "Save", exact: true }).click();
    await page
        .getByRole("button", { name: "Edit group Card group", exact: true })
        .waitFor();
    assert((await page.locator(".gang-group-box").count()) > 0);
    const colour = await page
        .getByRole("button", { name: "Edit group Card group", exact: true })
        .evaluate(
            (el) => getComputedStyle(el.closest(".gang-group-box")).color,
        );
    assert.notEqual(colour, "rgba(0, 0, 0, 0)");
    assert.equal(
        await page
            .locator(".latest-roster-wrap")
            .evaluate((el) => getComputedStyle(el).isolation),
        "isolate",
        "Group outline paths must remain above the page background.",
    );
    await page.screenshot({ path: "qa/latest-layout/desktop-light.png" });
    await page
        .getByRole("button", { name: "Toggle dark mode", exact: true })
        .click();
    await page.screenshot({ path: "qa/latest-layout/desktop-dark.png" });
    for (const width of [320, 390, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 1050 });
        await page.waitForTimeout(200);
        assert(
            await page.evaluate(
                () => document.documentElement.scrollWidth <= innerWidth + 1,
            ),
            `No page overflow at ${width}px.`,
        );
        await open();
        assert(
            await manager.evaluate(
                (el) => el.scrollWidth <= el.clientWidth + 1,
            ),
            `The manager fits at ${width}px.`,
        );
        if (width === 390)
            await manager.screenshot({
                path: "qa/latest-layout/manager-mobile-dark.png",
            });
        await manager
            .getByRole("button", { name: "Cancel", exact: true })
            .click();
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole("link", { name: "Stash", exact: true }).click();
    assert.equal(new URL(page.url()).hash, "#roster-stash");
    await page.screenshot({ path: "qa/latest-layout/sidebar-mobile-dark.png" });
    await page.reload();
    await page
        .getByRole("button", { name: "Edit group Card group", exact: true })
        .waitFor();
    assert.deepEqual(errors, []);
    console.log(
        "Latest layout passed: current shared cards and tabs, roster/sidebar composition, reorder and saved groups, visibility without remounting, section navigation, phone/tablet/desktop bounds and both themes.",
    );
} finally {
    await browser.close();
}
