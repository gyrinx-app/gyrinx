import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { CampaignTables, type CampaignTablesProps } from "./CampaignTables";

const page: CampaignTablesProps = {
    title: "Available territory tables",
    lead: "These are roll options. Generate the unclaimed pool separately with Roll territories.",
    action: "/n26/campaigns/dust/tables/",
    csrfToken: "csrf",
    submitLabel: "Save",
    submitVariant: "primary",
    cancelUrl: "/n26/campaigns/dust/#assets",
    cancelLabel: "Cancel",
    recoveryKey: "n26-campaign-tables:dust:1",
    breadcrumbs: [
        {
            label: "",
            person: { name: "arbitrator", href: "/n26/users/@arbitrator/" },
        },
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        { label: "Tables" },
    ],
    errors: {},
    values: { request_key: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200" },
    manageHref: "/n26/campaigns/dust/tables/manage/",
    createHref: "/n26/campaigns/dust/tables/new/",
    createLabel: "Create table",
    emptyState: null,
    sections: [
        {
            id: "territory",
            title: "Territories",
            intro: "Use these tables for starting rolls or to generate unclaimed territories.",
            legend: "Optional territory tables",
            manageLabel: "Manage territory tables",
            ticksHelp:
                "Tick a table to make it available to every gang. Untick to withdraw it. Territories already rolled stay in the campaign.",
            empty: "No tables of territories yet. Create one and add territories to it.",
            included:
                "Included with Territory campaign. Available to every gang.",
            given: [
                {
                    id: "selection",
                    name: "Territory Selection Table",
                    detail: "D66 · 18 territories",
                },
            ],
            offered: [
                {
                    value: "goliath",
                    name: "Goliath Territories",
                    detail: "D6 · 6 territories",
                    checked: false,
                },
            ],
        },
    ],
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

test("links to table management separately from availability", () => {
    render(<CampaignTables {...page} />);
    expect(
        screen
            .getByRole("link", { name: "Manage tables" })
            .getAttribute("href"),
    ).toBe(page.manageHref);
    expect(
        screen
            .getByRole("link", { name: "Manage territory tables" })
            .getAttribute("href"),
    ).toBe(page.manageHref);
    expect(screen.getAllByRole("separator")).toHaveLength(1);
    expect(screen.queryByRole("link", { name: /^Edit/ })).toBeNull();
});

test("saves the ticked tables and request key, then opens the returned page", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<CampaignTables {...page} onNavigate={navigate} />);
    await userEvent.click(
        screen.getByRole("checkbox", { name: /Goliath Territories/ }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(navigate).toHaveBeenCalledWith(page.action);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.getAll("open")).toEqual(["goliath"]);
    expect(body.get("request_key")).toBe(page.values.request_key);
    expect(fetch.mock.calls[0][1].headers["X-CSRFToken"]).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Create table" }).getAttribute("href"),
    ).toBe(page.createHref);
});

test("shows a refusal and keeps the ticked table", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            json(
                {
                    errors: {
                        __all__: ["You cannot make that table available here."],
                        request_key: ["Reload the page."],
                        open: ["Choose an available table."],
                    },
                },
                422,
            ),
        ),
    );
    render(<CampaignTables {...page} />);
    const box = screen.getByRole("checkbox", { name: /Goliath Territories/ });
    await userEvent.click(box);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const summary = await screen.findByRole("alert");
    expect(summary.textContent).toContain(
        "You cannot make that table available here.",
    );
    expect(summary.textContent).toContain("Reload the page.");
    expect(summary.textContent).toContain("Choose an available table.");
    expect((box as HTMLInputElement).checked).toBe(true);
});

test("retries the same table selection after a lost response", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("network"))
        .mockResolvedValueOnce(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<CampaignTables {...page} onNavigate={navigate} />);
    await userEvent.click(
        screen.getByRole("checkbox", { name: /Goliath Territories/ }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const retry = await screen.findByRole("button", { name: "Retry save" });
    await userEvent.click(retry);
    expect(navigate).toHaveBeenCalledWith(page.action);
    const first = fetch.mock.calls[0][1].body as URLSearchParams;
    const second = fetch.mock.calls[1][1].body as URLSearchParams;
    expect(second.get("request_key")).toBe(first.get("request_key"));
    expect(second.getAll("open")).toEqual(first.getAll("open"));
});
