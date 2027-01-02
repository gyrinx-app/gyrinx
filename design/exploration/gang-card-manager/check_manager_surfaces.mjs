import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";
const browser = await chromium.launch({
    executablePath:
        process.env.CHROME_PATH ||
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    headless: true,
});
mkdirSync("qa/manager-repair", { recursive: true });
async function opaque(element, name) {
    const alpha = await element.evaluate((el) => {
        const canvas = document.createElement("canvas");
        canvas.width = canvas.height = 1;
        const context = canvas.getContext("2d");
        context.fillStyle = getComputedStyle(el).backgroundColor;
        context.fillRect(0, 0, 1, 1);
        return context.getImageData(0, 0, 1, 1).data[3];
    });
    assert.equal(alpha, 255, `${name} must paint an opaque surface.`);
}
try {
    for (const mode of ["light", "dark"]) {
        const page = await browser.newPage({
                viewport: { width: 1440, height: 1050 },
            }),
            errors = [];
        page.on("pageerror", (error) => errors.push(error.message));
        await page.goto(
            `${process.env.BASE_URL || "http://127.0.0.1:8776"}/gang/?names=short`,
        );
        if (mode === "dark")
            await page
                .getByRole("button", { name: "Toggle dark mode", exact: true })
                .click();
        await page
            .getByRole("button", { name: "Card Manager", exact: true })
            .click();
        const dialog = page.getByRole("dialog", {
            name: "Card Manager",
            exact: true,
        });
        await opaque(dialog, `${mode} manager`);
        const row = (id) => dialog.locator(`[data-card-id="${id}"]`);
        await row("nyx").getByRole("checkbox").check();
        await opaque(row("nyx").locator(".cm-row"), `${mode} selected row`);
        await dialog.getByRole("button", { name: "None", exact: true }).click();
        // A held drag must visibly advertise grouping, then keep the resulting boundary.
        const from = await row("nyx")
            .getByRole("button", { name: "Drag Nyx", exact: true })
            .boundingBox();
        const to = await row("ash").boundingBox();
        await page.mouse.move(
            from.x + from.width / 2,
            from.y + from.height / 2,
        );
        await page.mouse.down();
        await page.mouse.move(to.x + to.width * 0.5, to.y + to.height * 0.5, {
            steps: 12,
        });
        await dialog.locator('[data-card-id="ash"].cm-drop-merge').waitFor();
        assert.equal(
            await row("ash").evaluate(
                (el) => getComputedStyle(el).outlineWidth,
            ),
            "2px",
        );
        await page.screenshot({
            path: `qa/manager-repair/hold-to-group-${mode}.png`,
        });
        await page.mouse.up();
        const group = dialog
            .locator(".cm-group-header")
            .filter({ hasText: "Card group" });
        await group.waitFor();
        await opaque(group, `${mode} group heading`);
        assert.equal(
            await group
                .getByRole("button", { name: "Show group box", exact: true })
                .getAttribute("aria-pressed"),
            "true",
        );
        await group
            .getByRole("button", {
                name: "Group colour for Card group",
                exact: true,
            })
            .click();
        await opaque(
            dialog.getByRole("group", { name: "Group colour", exact: true }),
            `${mode} colour palette`,
        );
        await dialog
            .getByRole("button", { name: "Violet group colour", exact: true })
            .click();
        await page.keyboard.press("Escape");
        assert.notEqual(
            await group.evaluate((el) => getComputedStyle(el).borderTopColor),
            "rgba(0, 0, 0, 0)",
        );
        await dialog.screenshot({
            path: `qa/manager-repair/grouped-${mode}.png`,
        });
        // The management header has no global controls; holding one panel never merges it.
        const section = dialog.locator("[data-panel-section]");
        assert.equal(await section.locator("button,input").count(), 0);
        const panelFrom = await row("stash")
            .getByRole("button", { name: "Drag Gang stash", exact: true })
            .boundingBox();
        const panelTo = await row("campaign").boundingBox();
        await page.mouse.move(
            panelFrom.x + panelFrom.width / 2,
            panelFrom.y + panelFrom.height / 2,
        );
        await page.mouse.down();
        await page.mouse.move(
            panelTo.x + panelTo.width * 0.5,
            panelTo.y + panelTo.height * 0.5,
            { steps: 10 },
        );
        await page.waitForTimeout(750);
        assert.equal(
            await dialog
                .locator('[data-card-id="campaign"].cm-drop-merge')
                .count(),
            0,
        );
        assert.equal(
            await dialog
                .locator('[data-card-id="campaign"].cm-waiting')
                .count(),
            0,
        );
        await page.mouse.up();
        await dialog.getByRole("button", { name: "Save", exact: true }).click();
        const label = page.getByRole("button", {
            name: "Edit group Card group",
            exact: true,
        });
        await label.waitFor();
        await label.click();
        const editor = page.getByRole("dialog", {
            name: "Edit group",
            exact: true,
        });
        await opaque(editor, `${mode} roster group editor`);
        await editor
            .getByRole("button", { name: "Close", exact: true })
            .click();
        const groupId = await label.evaluate(
            (el) => el.closest("[data-roster-group]").dataset.rosterGroup,
        );
        const boundary = page
            .locator(`[data-roster-group="${groupId}"]`)
            .first();
        const stroke = await boundary
            .locator(".gang-group-box-outline")
            .evaluate((el) => getComputedStyle(el).stroke);
        assert.notEqual(stroke, "none");
        assert.notEqual(stroke, "rgba(0, 0, 0, 0)");
        await boundary.screenshot({
            path: `qa/manager-repair/roster-group-${mode}.png`,
        });
        assert.deepEqual(errors, []);
        await page.close();
    }
    console.log(
        "Surfaces/group effects passed in both themes: opaque manager, selection, held-merge cue, group boundaries, palette, roster editor and coloured roster outlines; panels never merge.",
    );
} finally {
    await browser.close();
}
