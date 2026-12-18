import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { CampaignTable, type CampaignTableProps } from "./CampaignTable";

const page: CampaignTableProps = {
    title: "Dust Falls Turf",
    lead: "Rolled with a D3. Every roll the die can make should land on exactly one territory: give each territory the lowest and highest roll that lands on it.",
    action: "/n26/campaigns/dust/tables/turf/",
    csrfToken: "csrf",
    submitLabel: "Add territory",
    submitVariant: "success",
    cancelUrl: "/n26/campaigns/dust/tables/manage/",
    cancelLabel: "Manage tables",
    recoveryKey: "n26-campaign-table:dust:1",
    breadcrumbs: [{ label: "Dust Falls Turf" }],
    errors: {},
    values: { request_key: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200", asset: "" },
    rolled: true,
    listTitle: "Territories",
    emptyList: "No territories yet. Add the territories a roll can land on.",
    removeTitle: "Remove this territory",
    rows: [
        {
            entry: "ruins-row",
            band: "1-3",
            label: "Old Ruins",
            removeLabel: "Remove Old Ruins",
            requestKey: "11111111-1111-4111-8111-111111111111",
            removeHref:
                "/n26/campaigns/dust/tables/turf/entries/ruins-row/remove/",
        },
    ],
    coverage: {
        tone: "success",
        summary: "3 of 3 rolls covered.",
        lines: [],
    },
    addTitle: "Add a territory",
    assetLegend: "Territory",
    assetDescription: "The territories available to this campaign.",
    assets: [{ value: "chem", label: "Chem Pit" }],
    nothingTitle: "Nothing to add",
    nothingBody:
        "This campaign has no territories yet. Create one from the campaign page first.",
    lowLabel: "Lowest roll",
    lowDescription: "The lowest roll that lands here.",
    highLabel: "Highest roll",
    highDescription:
        "The highest roll that lands here. Leave blank for a band of one roll.",
};

const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
});

test("adds the chosen asset and roll band with the request key", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<CampaignTable {...page} onNavigate={navigate} />);
    await userEvent.click(screen.getByRole("radio", { name: "Chem Pit" }));
    await userEvent.type(
        screen.getByRole("spinbutton", { name: "Lowest roll" }),
        "1",
    );
    await userEvent.type(
        screen.getByRole("spinbutton", { name: "Highest roll" }),
        "3",
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Add territory" }),
    );
    expect(navigate).toHaveBeenCalledWith(page.action);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(fetch.mock.calls[0][0]).toBe(page.action);
    expect(body.get("asset")).toBe("chem");
    expect(body.get("roll_low")).toBe("1");
    expect(body.get("roll_high")).toBe("3");
    expect(body.get("request_key")).toBe(page.values.request_key);
    expect(
        screen
            .getByRole("link", { name: "Manage tables" })
            .getAttribute("href"),
    ).toBe(page.cancelUrl);
});

test("removes a row with its request key and opens the returned page", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<CampaignTable {...page} onNavigate={navigate} />);
    await userEvent.click(
        screen.getByRole("button", { name: "Remove Old Ruins" }),
    );
    expect(navigate).toHaveBeenCalledWith(page.action);
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(false);
    expect(sessionStorage.getItem(`${page.recoveryKey}:remove`)).toBeNull();
    expect(fetch.mock.calls[0][0]).toBe(page.rows[0].removeHref);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("request_key")).toBe(page.rows[0].requestKey);
    expect(body.get("asset")).toBeNull();
});

test("retries a lost removal with the same request key", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("network"))
        .mockResolvedValueOnce(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<CampaignTable {...page} onNavigate={navigate} />);
    await userEvent.click(
        screen.getByRole("button", { name: "Remove Old Ruins" }),
    );
    const retry = await screen.findByRole("button", { name: "Retry save" });
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    await userEvent.click(retry);
    expect(navigate).toHaveBeenCalledWith(page.action);
    const first = fetch.mock.calls[0][1].body as URLSearchParams;
    const second = fetch.mock.calls[1][1].body as URLSearchParams;
    expect(second.get("request_key")).toBe(first.get("request_key"));
    expect(fetch.mock.calls[1][0]).toBe(page.rows[0].removeHref);
    const gone = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(gone);
    expect(gone.defaultPrevented).toBe(false);
});

test("a restored editor reloads when a removal is still unconfirmed", () => {
    sessionStorage.setItem(
        `${page.recoveryKey}:remove`,
        JSON.stringify({
            href: page.rows[0].removeHref,
            requestKey: page.rows[0].requestKey,
            entry: page.rows[0].entry,
        }),
    );
    const reload = vi.fn();
    render(<CampaignTable {...page} onReload={reload} />);
    window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
    );
    expect(reload).toHaveBeenCalledOnce();
    expect(sessionStorage.getItem(`${page.recoveryKey}:remove`)).toBeTruthy();
});

test("a blocked browser store does not leave an unload warning", async () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new DOMException("denied", "SecurityError");
    });
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
        throw new DOMException("denied", "SecurityError");
    });
    render(<CampaignTable {...page} />);
    await userEvent.click(
        screen.getByRole("button", { name: "Remove Old Ruins" }),
    );
    expect(
        screen.getByText(/could not keep this save for recovery/),
    ).toBeTruthy();
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(false);
});

test("retries an unconfirmed add when nothing is left to choose", async () => {
    sessionStorage.setItem(
        page.recoveryKey,
        new URLSearchParams({
            request_key: page.values.request_key,
            asset: "chem",
            roll_low: "1",
            roll_high: "3",
        }).toString(),
    );
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    render(<CampaignTable {...page} assets={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("asset")).toBe("chem");
    expect(body.get("request_key")).toBe(page.values.request_key);
});
