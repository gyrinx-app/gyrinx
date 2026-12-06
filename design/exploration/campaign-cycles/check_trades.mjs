const origin = process.env.CAMPAIGN_ORIGIN || "http://127.0.0.1:8768";
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "playwright";
import { defaults } from "./src/campaign-data.js";
import * as T from "./src/trade-model.js";
const sample = () => T.initialiseTrades(defaults());
const market = sample();
market.tradingEnabled = true;
const listedOffer = { credits: 20, holdings: ["nightshade-gear-0"] };
const wanted = {
    credits: 0,
    holdings: [
        { kind: "Equipment", name: "Mesh armour", quantity: 2 },
        { kind: "Equipment", name: "Frag grenades", quantity: 1 },
    ],
};
assert.throws(
    () => T.publishOpenTrade(market, "mira", "nightshade", listedOffer, wanted),
    /gang you own/,
);
assert.throws(
    () =>
        T.publishOpenTrade(
            market,
            "louis",
            "nightshade",
            T.emptyOffer(),
            wanted,
        ),
    /Offer some/,
);
assert.throws(
    () =>
        T.publishOpenTrade(
            market,
            "louis",
            "nightshade",
            listedOffer,
            T.emptyOffer(),
        ),
    /Request credits/,
);
assert.throws(
    () =>
        T.publishOpenTrade(
            market,
            "louis",
            "nightshade",
            { credits: 10, holdings: [] },
            { credits: 5, holdings: [] },
        ),
    /only one side/,
);
assert.throws(
    () =>
        T.publishOpenTrade(market, "louis", "nightshade", listedOffer, {
            ...wanted,
            credits: 5,
        }),
    /only one side/,
);
assert.throws(
    () =>
        T.publishOpenTrade(market, "louis", "nightshade", listedOffer, {
            credits: 0,
            holdings: [
                {
                    kind: "Assets / resources",
                    name: "Promethium cache",
                    quantity: 1,
                },
            ],
        }),
    /piece of gear/,
);
assert.throws(
    () =>
        T.publishOpenTrade(
            market,
            "louis",
            "nightshade",
            { ...listedOffer, credits: 186 },
            wanted,
        ),
    /available balance/,
);
const listing = T.publishOpenTrade(
    market,
    "louis",
    "nightshade",
    listedOffer,
    wanted,
);
assert.equal(T.availableCredits(market, "nightshade"), 165);
assert.ok(
    !T.availableHoldings(market, "nightshade").some(
        (h) => h.id === "nightshade-gear-0",
    ),
);
assert.throws(
    () => T.openTrade(market, "louis", "nightshade", "iron", listedOffer),
    /no longer available/,
);
assert.equal(T.matchingOffer(market, "iron", wanted), null);
market.tradeHoldings.push({
    ...market.tradeHoldings.find((h) => h.id === "iron-gear-1"),
    id: "iron-second-armour",
});
const payment = T.matchingOffer(market, "iron", wanted);
const accept = (
    offer = payment,
    actor = "mira",
    gangId = "iron",
    revision = market.trades[0].revision,
) =>
    T.actOnTrade(market, listing, actor, "accept-open", {
        gangId,
        offer,
        revision,
    });
const posted = structuredClone(market);
const legacy = structuredClone(posted);
legacy.trades[0].requested.credits = 5;
assert.throws(
    () =>
        T.actOnTrade(legacy, listing, "mira", "accept-open", {
            gangId: "iron",
            offer: { ...payment, credits: 5 },
            revision: 0,
        }),
    /only one side/,
);
assert.equal(T.availableCredits(legacy, "nightshade"), 165);
T.actOnTrade(legacy, listing, "louis", "edit-open", {
    offer: listedOffer,
    requested: wanted,
    revision: 0,
});
assert.equal(legacy.trades[0].requested.credits, 0);
assert.throws(() => accept({ ...payment, credits: 6 }), /match/);
assert.throws(
    () => accept({ ...payment, holdings: payment.holdings.slice(1) }),
    /match/,
);
assert.throws(() => accept(payment, "louis", "nightshade"), /another player/);
assert.throws(() => accept(payment, "tom"), /gang you own/);
assert.deepEqual(market, posted);
const secondArmour = market.tradeHoldings.find(
    (h) => h.id === "iron-second-armour",
);
secondArmour.assignedTo = "fighter";
assert.throws(() => accept(), /no longer available/);
assert.equal(market.trades[0].status, "open");
assert.equal(T.availableCredits(market, "nightshade"), 165);
secondArmour.assignedTo = null;
const edit = (offer, actor = "louis", revision = 0) =>
    T.actOnTrade(market, listing, actor, "edit-open", {
        offer,
        requested: wanted,
        revision,
    });
const revisedOffer = { credits: 30, holdings: ["nightshade-gear-1"] };
assert.throws(
    () =>
        T.actOnTrade(market, listing, "louis", "edit-open", {
            offer: revisedOffer,
            requested: { ...wanted, credits: 5 },
            revision: 0,
        }),
    /only one side/,
);
assert.throws(() => edit(revisedOffer, "mira"), /can edit it/);
assert.throws(
    () => edit({ ...revisedOffer, credits: 200 }),
    /available balance/,
);
assert.equal(T.availableCredits(market, "nightshade"), 165);
edit(revisedOffer);
assert.equal(T.availableCredits(market, "nightshade"), 155);
assert.ok(
    T.availableHoldings(market, "nightshade").some(
        (h) => h.id === "nightshade-gear-0",
    ),
);
assert.ok(
    !T.availableHoldings(market, "nightshade").some(
        (h) => h.id === "nightshade-gear-1",
    ),
);
assert.throws(() => edit(listedOffer), /terms changed/);
assert.throws(() => accept(payment, "mira", "iron", 0), /terms changed/);
accept();
assert.equal(market.trades[0].status, "completed");
assert.deepEqual(
    market.gangs.slice(0, 2).map((g) => g.credits),
    [posted.gangs[0].credits - 30, posted.gangs[1].credits + 30],
);
assert.equal(
    market.tradeHoldings.find((h) => h.id === "nightshade-gear-1").owner,
    "iron",
);
assert.ok(
    payment.holdings.every(
        (id) =>
            market.tradeHoldings.find((h) => h.id === id).owner ===
            "nightshade",
    ),
);
assert.equal(market.tradeNotifications[0].owner, "louis");
assert.throws(() => accept(), /ended/);
T.actOnTrade(market, listing, "mira", "undo-request");
T.actOnTrade(market, listing, "louis", "undo-accept", market.trades[0].undo.id);
assert.equal(market.trades[0].status, "undone");
const cancelled = T.publishOpenTrade(
    market,
    "louis",
    "nightshade",
    { ...listedOffer, credits: 0 },
    { credits: 5, holdings: [] },
);
market.tradingEnabled = false;
assert.throws(
    () =>
        T.actOnTrade(market, cancelled, "mira", "accept-open", {
            gangId: "iron",
            offer: { credits: 5, holdings: [] },
        }),
    /disabled/,
);
assert.throws(
    () => T.actOnTrade(market, cancelled, "mira", "cancel-open"),
    /gang that posted/,
);
T.actOnTrade(market, cancelled, "louis", "cancel-open");
assert.equal(T.availableCredits(market, "nightshade"), 185);
assert.ok(
    T.availableHoldings(market, "nightshade").some(
        (h) => h.id === "nightshade-gear-0",
    ),
);

const s = sample();
assert.equal(s.tradingEnabled, false);
assert.throws(() =>
    T.openTrade(s, "louis", "nightshade", "iron", T.emptyOffer(), ""),
);
s.tradingEnabled = true;
const id = T.openTrade(
    s,
    "louis",
    "nightshade",
    "iron",
    { credits: 50, holdings: ["nightshade-gear-0", "territory-0"] },
    "Meet at the crossing.",
);
assert.equal(s.tradeNotifications[0].owner, "mira");
assert.throws(() => T.actOnTrade(s, id, "tom", "accept"));
assert.throws(() =>
    T.actOnTrade(s, id, "mira", "offer", {
        credits: 0,
        holdings: ["nightshade-gear-0"],
    }),
);
T.actOnTrade(s, id, "mira", "offer", {
    credits: 20,
    holdings: ["iron-resource"],
});
T.actOnTrade(s, id, "louis", "accept");
assert.throws(() => T.actOnTrade(s, id, "mira", "withdraw"));
T.actOnTrade(s, id, "louis", "withdraw");
assert.deepEqual(s.trades[0].accepted, []);
assert.equal(T.availableCredits(s, "nightshade"), 185);
T.actOnTrade(s, id, "louis", "accept");
assert.throws(() => T.actOnTrade(s, id, "louis", "note", "Unagreed terms"));
assert.equal(T.availableCredits(s, "nightshade"), 135);
assert.throws(() => T.actOnTrade(s, id, "mira", "offer", T.emptyOffer()));
assert.throws(() =>
    T.openTrade(
        s,
        "louis",
        "nightshade",
        "sump",
        { credits: 136, holdings: [] },
        "",
    ),
);
assert.throws(() =>
    T.openTrade(
        s,
        "louis",
        "nightshade",
        "sump",
        { credits: 0, holdings: ["nightshade-gear-0"] },
        "",
    ),
);
T.actOnTrade(s, id, "mira", "counter");
assert.deepEqual(s.trades[0].accepted, []);
T.actOnTrade(s, id, "mira", "offer", {
    credits: 30,
    holdings: ["iron-resource"],
});
T.actOnTrade(s, id, "mira", "accept");
T.actOnTrade(s, id, "louis", "accept");
assert.equal(s.trades[0].status, "completed");
assert.equal(s.gangs[0].credits, 165);
assert.equal(s.gangs[1].credits, 140);
assert.equal(s.tradeHoldings.find((h) => h.id === "territory-0").owner, "iron");
assert.equal(
    s.tradeHoldings.find((h) => h.id === "iron-resource").owner,
    "nightshade",
);
assert.throws(() => T.actOnTrade(s, id, "louis", "accept"));
assert.equal(s.trades[0].offers.nightshade.note, "Meet at the crossing.");
assert.equal(s.trades[0].transfers[0].note, "Meet at the crossing.");
assert.equal(s.entries.filter((e) => e.trade === id).length, 2);
assert.ok(s.trades[0].events.length > 2);
assert.throws(() => T.actOnTrade(s, id, "louis", "withdraw"));
const netState = structuredClone(s);
netState.gangs[0].credits = 0;
netState.gangs[1].credits = 20;
T.actOnTrade(netState, id, "louis", "undo-request");
T.actOnTrade(netState, id, "mira", "undo-accept", netState.trades[0].undo.id);
assert.equal(netState.gangs[0].credits, 20);
assert.equal(netState.gangs[1].credits, 0);
const undoState = structuredClone(s),
    undoTrade = undoState.trades[0];
const originalOfferEvent = undoTrade.events.find((e) => e.kind === "opened");
assert.equal(originalOfferEvent.details.credits, 50);
assert.equal(originalOfferEvent.details.holdings[0].name, "Lasgun");
assert.equal(originalOfferEvent.details.note, "Meet at the crossing.");
assert.ok(undoTrade.openedAt);
assert.ok(undoTrade.closedAt);
assert.throws(() => T.actOnTrade(undoState, id, "tom", "undo-request"));
T.actOnTrade(undoState, id, "louis", "undo-request");
assert.equal(undoState.entries[0].tradeEvent, "undo-requested");
assert.equal(undoState.entries[0].trade, id);
assert.ok(T.isCampaignEntry(undoState.entries[0]));
const legacyRequest = structuredClone(undoState);
legacyRequest.entries = legacyRequest.entries.filter(
    (e) => e.tradeEvent !== "undo-requested",
);
delete legacyRequest.trades[0].campaignUndoRequestsVersion;
T.initialiseTrades(legacyRequest);
T.initialiseTrades(legacyRequest);
assert.equal(
    legacyRequest.entries.filter((e) => e.tradeEvent === "undo-requested")
        .length,
    1,
);
assert.equal(undoState.gangs[0].credits, 165);
let request = undoTrade.undo.id;
assert.throws(() =>
    T.actOnTrade(undoState, id, "louis", "undo-accept", request),
);
T.actOnTrade(undoState, id, "mira", "undo-decline", request);
assert.equal(undoTrade.status, "completed");
T.actOnTrade(undoState, id, "louis", "undo-request");
assert.throws(() =>
    T.actOnTrade(undoState, id, "mira", "undo-accept", request),
);
request = undoTrade.undo.id;
T.actOnTrade(undoState, id, "louis", "undo-cancel", request);
T.actOnTrade(undoState, id, "louis", "undo-request");
request = undoTrade.undo.id;
const returnedGear = undoState.tradeHoldings.find(
    (h) => h.id === "nightshade-gear-0",
);
returnedGear.location = "fighter";
returnedGear.assignedTo = "leader";
let before = JSON.stringify(undoState);
assert.throws(() =>
    T.actOnTrade(undoState, id, "mira", "undo-accept", request),
);
assert.equal(JSON.stringify(undoState), before);
returnedGear.location = "stash";
returnedGear.assignedTo = null;
undoState.gangs[1].credits = 0;
before = JSON.stringify(undoState);
assert.throws(() =>
    T.actOnTrade(undoState, id, "mira", "undo-accept", request),
);
assert.equal(JSON.stringify(undoState), before);
undoState.gangs[1].credits = 140;
const reservedTrade = T.openTrade(undoState, "mira", "iron", "sump", {
    credits: 0,
    holdings: ["nightshade-gear-0"],
    note: "",
});
T.actOnTrade(undoState, reservedTrade, "mira", "accept");
before = JSON.stringify(undoState);
assert.throws(() =>
    T.actOnTrade(undoState, id, "mira", "undo-accept", request),
);
assert.equal(JSON.stringify(undoState), before);
T.actOnTrade(undoState, reservedTrade, "tom", "decline");
T.actOnTrade(undoState, id, "mira", "undo-accept", request);
assert.equal(undoTrade.status, "undone");
assert.equal(undoState.gangs[0].credits, 185);
assert.equal(undoState.gangs[1].credits, 120);
assert.equal(returnedGear.owner, "nightshade");
assert.equal(
    undoState.tradeHoldings.find((h) => h.id === "territory-0").owner,
    "nightshade",
);
assert.equal(
    undoState.tradeHoldings.find((h) => h.id === "iron-resource").owner,
    "iron",
);
assert.ok(
    undoState.entries.some((e) => e.trade === id && e.tradeEvent === "undone"),
);
assert.throws(() =>
    T.actOnTrade(undoState, id, "mira", "undo-accept", request),
);
assert.equal(undoTrade.transfers[0].holdings[0].name, "Lasgun");
const declined = T.openTrade(
    s,
    "louis",
    "nightshade",
    "iron",
    T.emptyOffer(),
    "",
);
s.tradingEnabled = false;
T.actOnTrade(s, declined, "mira", "decline");
assert.equal(s.trades[0].status, "declined");
const stash = sample();
stash.tradingEnabled = true;
stash.tradeHoldings.push(
    {
        id: "carried",
        owner: "nightshade",
        name: "Carried boltgun",
        kind: "Equipment",
        location: "fighter",
        assignedTo: "leader",
    },
    {
        id: "assigned",
        owner: "nightshade",
        name: "Assigned armour",
        kind: "Equipment",
        location: "stash",
        assignedTo: "champion",
    },
);
for (const holding of ["carried", "assigned"])
    assert.throws(() =>
        T.openTrade(stash, "louis", "nightshade", "iron", {
            credits: 0,
            holdings: [holding],
            note: "",
        }),
    );
const pending = T.openTrade(
    stash,
    "louis",
    "nightshade",
    "iron",
    T.emptyOffer(),
);
const old = stash.trades[0];
delete old.offerNotesVersion;
old.notes = [
    { actor: "louis", text: "Owes one favour.", at: new Date().toISOString() },
];
old.accepted = ["nightshade"];
T.initialiseTrades(stash);
assert.equal(old.offers.nightshade.note, "Owes one favour.");
assert.deepEqual(old.accepted, []);
assert.ok(
    T.isCampaignEntry({
        trade: pending,
        text: "Nightshade Coven opened a trade with Iron Vultures.",
    }),
);
assert.ok(
    !T.isCampaignEntry({
        trade: pending,
        text: "Nightshade Coven accepted the trade.",
    }),
);
old.status = "completed";
delete old.offerNotesVersion;
old.notes = [{ actor: "mira", text: "An earlier note." }];
T.initialiseTrades(stash);
assert.equal(old.offers.iron.note, "");
assert.equal(old.notes[0].text, "An earlier note.");
console.log(
    "Trade model: permissions, reservations, counter-offers, completion and decline passed.",
);
mkdirSync("qa", { recursive: true });
const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH || undefined,
    headless: true,
});
const context = await browser.newContext({
    viewport: { width: 1440, height: 1100 },
});
const page = await context.newPage();
const errors = [];
async function screenshot(path, fullPage = true) {
    await page.evaluate(async () => {
        scrollTo({ top: 0, behavior: "instant" });
        await document.fonts.ready;
        const root = document.querySelector("#campaign-root").shadowRoot;
        await Promise.allSettled(
            root
                .getAnimations()
                .filter((a) => a.effect?.getTiming().iterations !== Infinity)
                .map((a) => a.finished),
        );
    });
    await page.screenshot({ path, fullPage });
}
page.on("pageerror", (e) => errors.push(e.message));
await page.goto(`${origin}/campaign/`);
const ui = page.locator("#campaign-root");
const button = (name) => ui.getByRole("button", { name, exact: true });
await ui.locator('summary[aria-label="More actions"]').click();
assert.equal(await button("Trades").isDisabled(), true);
await button("Edit campaign").click();
await ui.getByLabel("Allow trades between campaign gangs").check();
await button("Save").click();
await button("Back to campaign").click();
await ui.locator('summary[aria-label="More actions"]').click();
await button("Trades").click();
await button("Start a trade").click();
await ui.getByLabel("Credits", { exact: true }).fill("50");
await ui.getByLabel("Lasgun", { exact: true }).check();
await ui.getByLabel("Toll Crossing", { exact: true }).check();
await ui
    .getByLabel("Offer note (optional)", { exact: true })
    .fill("Meet at Toll Crossing after the next battle.");
await button("Open trade").click();
await button("Accept").waitFor();
const tradeUrl = page.url();
await ui.getByLabel("Demo account").selectOption("mira");
await ui.locator('summary[aria-label="Notifications"]').click();
await ui
    .getByRole("button", { name: /Unread · Nightshade Coven has begun/ })
    .click();
await button("Edit offer").click();
await ui.getByLabel("Credits", { exact: true }).fill("20");
await ui.getByLabel("Promethium cache", { exact: true }).check();
await ui
    .getByLabel("Offer note (optional)", { exact: true })
    .fill("IOU: one favour at the next battle.");
await button("Save offer").click();
await button("Accept").click();
await button("Cancel acceptance").click();
await button("Save offer").waitFor();
assert.equal(
    await ui.getByLabel("Offer note (optional)", { exact: true }).inputValue(),
    "IOU: one favour at the next battle.",
);
await ui
    .getByLabel("Offer note (optional)", { exact: true })
    .fill("IOU: two favours at the next battle.");
await button("Save offer").click();
await button("Accept").click();
await ui.getByLabel("Demo account").selectOption("louis");
await button("Counter-offer").click();
await button("Save offer").waitFor();
await button("Save offer").click();
await button("Accept").click();
await button("Cancel acceptance").waitFor();
assert.equal(await ui.locator(".tr-offer-accepted").count(), 1);
assert.equal((await ui.innerText()).includes("[object Object]"), false);
await screenshot("qa/trade-preview.png", false);
await screenshot("qa/trade-desktop.png");
await ui.getByLabel("Demo account").selectOption("mira");
await button("Accept").click();
await ui.getByText("Trade completed", { exact: true }).waitFor();
await page.reload();
await ui.getByText("Trade completed", { exact: true }).waitFor();
assert.equal(await button("Accept").count(), 0);
assert.equal(await button("Cancel acceptance").count(), 0);
assert.equal(await ui.locator(".tr-banner.tr-completed").count(), 1);
assert.equal(
    await ui
        .locator(".tr-transfer-summary")
        .getByText("IOU: two favours at the next battle.", { exact: true })
        .count(),
    1,
);
assert.equal(await ui.locator(".tr-offer-accepted").count(), 2);
assert.equal(
    await ui
        .locator(".tr-heading")
        .getByText("Completed", { exact: true })
        .count(),
    1,
);
assert.equal(await ui.locator(".tr-dates time").count(), 2);
assert.match(
    await ui.locator(".tr-events li").first().innerText(),
    /completed their trade/,
);
assert.equal(
    (await ui
        .locator(".tr-event-offer")
        .getByText("Lasgun × 1", { exact: true })
        .count()) > 0,
    true,
);
assert.equal(
    await ui.locator(".tr-transfer-summary .tr-gang-icon img").count(),
    4,
);
await screenshot("qa/trade-completed.png");
await page.setViewportSize({ width: 390, height: 844 });
await screenshot("qa/trade-mobile.png");
assert.equal(
    await ui
        .locator(".tr-workspace")
        .evaluate((el) => el.scrollWidth > el.clientWidth),
    false,
);
await button("Toggle theme").click();
await screenshot("qa/trade-mobile-dark.png");
await button("Back to campaign").click();
await button("Full log").click();
assert.equal((await ui.innerText()).includes("updated their offer"), false);
assert.equal((await ui.innerText()).includes("accepted the trade"), false);
assert.equal(await button("View trade record").count(), 2);
await ui
    .getByRole("button", { name: "View trade record", exact: true })
    .first()
    .click();
await ui.getByText("Trade completed", { exact: true }).waitFor();
await button("Request undo").click();
await button("Back to campaign").click();
await button("Full log").click();
await ui.getByText(/requested an undo\. The other gang must accept/).waitFor();
await button("View trade record").first().click();

await button("Cancel undo request").waitFor();
assert.equal(await button("Accept undo").count(), 0);
await ui.getByLabel("Demo account").selectOption("louis");
await button("Decline undo").click();
await button("Request undo").waitFor();
await button("Request undo").click();
await ui.getByLabel("Demo account").selectOption("mira");
await button("Accept undo").click();
await ui.getByText("Trade undone", { exact: true }).waitFor();
assert.match(
    await ui.locator(".tr-events li").first().innerText(),
    /trade was undone/,
);
assert.equal(await ui.locator(".tr-dates time").count(), 3);
await page.reload();
await ui.getByText("Trade undone", { exact: true }).waitFor();
assert.equal(await button("Request undo").count(), 0);
await screenshot("qa/trade-undone.png");
await page.goto(tradeUrl.replace("account=louis", "account=visitor"));
await ui
    .getByText(
        "Only the owners of these two gangs can interact with the trade.",
    )
    .waitFor();
await page.goto(`${origin}/campaign/?view=trade&account=louis`);
await ui.getByLabel("Trade with").selectOption("sump");
const cawdor = ui.locator(
    '.tr-gang-icon img[src="/static/history/cawdor.svg"]',
);
await cawdor.waitFor();
assert.equal(
    await cawdor.evaluate(async (img) => {
        await img.decode();
        return img.naturalWidth > 0;
    }),
    true,
);
await page.evaluate(() => {
    const key = "gyrinx-campaign-periods-v1";
    const s = JSON.parse(localStorage.getItem(key));
    s.tradeHoldings.push({
        id: "carried-test",
        name: "Carried boltgun",
        owner: "nightshade",
        kind: "Equipment",
        location: "fighter",
        assignedTo: "leader",
    });
    localStorage.setItem(key, JSON.stringify(s));
});
await page.reload();
assert.equal(
    await ui.getByLabel("Carried boltgun", { exact: true }).count(),
    0,
);
assert.deepEqual(errors, []);

await page.setViewportSize({ width: 390, height: 844 });
await page.goto(`${origin}/campaign/?view=trades&account=louis`);
assert.deepEqual(
    (
        await ui.locator(".tr-workspace").getByRole("heading").allTextContents()
    ).map((title) => title.trim()),
    ["Your trades", "Open trades"],
);
await button("Post an open trade").click();
await ui
    .getByRole("navigation", { name: /breadcrumb/i })
    .getByRole("link", { name: "Trades", exact: true })
    .waitFor();
await ui.getByLabel("Credits offered", { exact: true }).fill("20");
await ui
    .getByRole("heading", { name: "You give", exact: true })
    .locator("..")
    .locator("..")
    .getByLabel("Lasgun", { exact: true })
    .check();
assert.equal(
    await ui
        .locator(".tr-listing-terms")
        .last()
        .getByLabel("Toll Crossing", { exact: true })
        .count(),
    0,
);
assert.equal(
    await ui.getByLabel("Credits requested", { exact: true }).isDisabled(),
    true,
);
await ui
    .getByRole("heading", { name: "You receive", exact: true })
    .locator("..")
    .locator("..")
    .getByLabel("Mesh armour", { exact: true })
    .check();
const quantity = ui.getByLabel("Quantity of Mesh armour");
await quantity.fill("2");
await quantity.fill("1");
await screenshot("qa/open-trade-draft-mobile.png");
await button("Post trade").click();
await button("Cancel listing").waitFor();
const listingUrl = page.url();
assert.equal(await button("Accept trade").count(), 0);
await button("Edit offer").click();
assert.equal(
    await ui.getByLabel("Credits offered", { exact: true }).inputValue(),
    "20",
);
await ui.getByLabel("Credits offered", { exact: true }).fill("25");
assert.equal(
    await ui.getByLabel("Credits requested", { exact: true }).isDisabled(),
    true,
);
await button("Save offer").click();
await ui.getByText("Open trade updated.", { exact: true }).waitFor();
await ui
    .getByRole("navigation", { name: /breadcrumb/i })
    .getByRole("link", { name: "Trades", exact: true })
    .click();
await ui.getByRole("columnheader", { name: "Gang" }).waitFor();
assert.deepEqual(await ui.getByRole("columnheader").allTextContents(), [
    "Gang",
    "Owner",
    "Offers",
    "Wants",
]);
assert.match(
    await ui.getByRole("row").last().innerText(),
    /25¢, Lasgun\s+Mesh armour/,
);
const listingRow = ui.getByRole("row").last();
assert.equal(
    (await listingRow.getByRole("cell").nth(1).innerText()).trim(),
    "louis",
);
assert.equal(
    await listingRow.locator("img").evaluate(async (icon) => {
        await icon.decode();
        return icon.src.endsWith("/escher.svg") && icon.naturalWidth > 0;
    }),
    true,
);
await listingRow
    .getByRole("link", { name: "View open trade from Nightshade Coven" })
    .press("Enter");
await button("Edit offer").waitFor();
await button("Back to trades").click();
await ui.getByRole("columnheader", { name: "Owner" }).waitFor();
await screenshot("qa/open-trades-table-mobile.png");
await page.goto(`${origin}/campaign/?view=trades&account=mira`);
await listingRow.getByRole("cell", { name: "Mesh armour" }).waitFor();
const wantsCell = await listingRow
    .getByRole("cell", { name: "Mesh armour" })
    .boundingBox();
await page.mouse.click(
    wantsCell.x + wantsCell.width / 2,
    wantsCell.y + wantsCell.height / 2,
);
await button("Accept trade").waitFor();
assert.equal(await button("Accept trade").isEnabled(), true);
assert.equal(
    await ui
        .locator(".tr-workspace")
        .evaluate(
            (workspace) => workspace.scrollWidth <= workspace.clientWidth,
        ),
    true,
);
await screenshot("qa/open-trade-review-mobile.png");
const otherBuyer = await context.newPage();
const otherAccept = otherBuyer
    .locator("#campaign-root")
    .getByRole("button", { name: "Accept trade", exact: true });
await otherBuyer.goto(listingUrl.replace("account=louis", "account=tom"));
await otherAccept.waitFor();
assert.equal(await otherAccept.isEnabled(), true);
await otherBuyer.screenshot({
    path: "qa/open-trade-review-desktop.png",
    fullPage: true,
});
// Hold the normal write lock so both tabs submit while the listing is still open.
await page.evaluate(
    () =>
        new Promise((locked) => {
            navigator.locks.request(
                "gyrinx-campaign-periods-v1",
                () =>
                    new Promise((release) => {
                        window.releaseTradeTestLock = release;
                        locked();
                    }),
            );
        }),
);
await button("Accept trade").click();
await otherAccept.click();
await page.evaluate(() => window.releaseTradeTestLock());
await ui.getByText("Trade completed", { exact: true }).first().waitFor();
await otherBuyer
    .getByRole("alert")
    .filter({ hasText: "This trade has ended." })
    .waitFor();
await otherBuyer.close();
await ui.getByRole("heading", { name: "What changed hands" }).waitFor();
await page.goto(listingUrl);
await button("Request undo").waitFor();
await page.goto(`${origin}/campaign/?view=trade&trade=new-open&account=louis`);
const creditsOffered = ui.getByLabel("Credits offered", { exact: true });
const creditsRequested = ui.getByLabel("Credits requested", { exact: true });
await creditsOffered.fill("10");
assert.equal(await creditsRequested.isDisabled(), true);
assert.equal(
    await creditsRequested.inputValue(),
    "Clear credits offered to request credits.",
);
await creditsOffered.fill("");
await creditsRequested.fill("5000");
assert.equal(await creditsOffered.isDisabled(), true);
assert.equal(
    await creditsOffered.inputValue(),
    "Clear credits requested to offer credits.",
);
await ui
    .locator(".tr-listing-terms")
    .first()
    .getByLabel("Frag grenades", { exact: true })
    .check();
await button("Post trade").click();
await button("Cancel listing").waitFor();
const unfilledUrl = page.url();
await ui.getByLabel("Demo account").selectOption("mira");
await button("Accept trade").waitFor();
assert.equal(await button("Accept trade").isDisabled(), true);
await ui.getByText(/does not have all the requested/).waitFor();
await page.goto(unfilledUrl);
await button("Cancel listing").click();
await ui.getByText("Cancelled", { exact: true }).waitFor();
assert.deepEqual(errors, []);
await browser.close();
console.log(
    "Trade browser: direct trade, open trade posting and acceptance, cancellation, records, responsive and dark layouts passed.",
);
