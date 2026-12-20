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
    submitVariant: "success",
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

test("offers one pair of neutral shortcuts for the whole form", () => {
    const sections = [
        {
            ...page.sections[0],
            id: "contracts",
            title: "Contracts",
            given: [],
            offered: [],
        },
        ...page.sections,
    ];
    render(<CampaignTables {...page} sections={sections} />);
    const manage = screen.getByRole("link", { name: "Manage tables" });
    const create = screen.getByRole("link", { name: "Create table" });
    expect(
        screen
            .getAllByRole("link")
            .filter((link) => link.getAttribute("href") === page.manageHref),
    ).toEqual([manage]);
    expect(create.getAttribute("href")).toBe(page.createHref);
    expect(create.className).toBe(manage.className);
    expect(
        screen
            .getByRole("button", { name: "Save" })
            .classList.contains("n26-button-success"),
    ).toBe(true);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
});

test.each([
    { state: "empty", given: [] },
    { state: "included only", given: page.sections[0].given },
])("makes Create the main action for $state tables", ({ given }) => {
    render(
        <CampaignTables
            {...page}
            sections={[{ ...page.sections[0], given, offered: [] }]}
        />,
    );
    const create = screen.getByRole("link", { name: "Create table" });
    expect(create.className).not.toBe(
        screen.getByRole("link", { name: "Manage tables" }).className,
    );
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Back to campaign" })
            .getAttribute("href"),
    ).toBe(page.cancelUrl);
});

test("offers setup and a way back when tables need a transferable asset type", () => {
    render(
        <CampaignTables
            {...page}
            sections={[]}
            emptyState={{
                title: "No transferable asset types",
                body: "Each gang has its own inherent assets.",
                addHref: "/n26/campaigns/dust/assets/types/add/",
            }}
        />,
    );
    expect(screen.getByText("No transferable asset types")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Add asset type" })
            .getAttribute("href"),
    ).toBe("/n26/campaigns/dust/assets/types/add/");
    expect(screen.queryByRole("link", { name: /^(Manage|Create)/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Back to campaign" })
            .getAttribute("href"),
    ).toBe(page.cancelUrl);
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
    expect(document.activeElement).toBe(summary);
    expect(summary.textContent).toContain(
        "You cannot make that table available here.",
    );
    expect(summary.textContent).toContain("Reload the page.");
    expect(summary.textContent).toContain("Choose an available table.");
    expect((box as HTMLInputElement).checked).toBe(true);
    await userEvent.click(box);
    expect(summary.textContent).not.toContain("Choose an available table.");
    expect(summary.textContent).toContain("Reload the page.");
});

test("can retry the exact selection after a reload even when no options remain", async () => {
    sessionStorage.setItem(
        page.recoveryKey,
        "request_key=original&open=turf&open=contracts",
    );
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: page.action }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(
        <CampaignTables
            {...page}
            sections={[{ ...page.sections[0], offered: [] }]}
            onNavigate={navigate}
        />,
    );
    const retry = screen.getByRole("button", { name: "Retry save" });
    expect(screen.getByRole("link", { name: "Create table" }).className).toBe(
        screen.getByRole("link", { name: "Manage tables" }).className,
    );
    await userEvent.click(retry);
    expect(navigate).toHaveBeenCalledWith(page.action);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("request_key")).toBe("original");
    expect(body.getAll("open")).toEqual(["turf", "contracts"]);
    expect(sessionStorage.getItem(page.recoveryKey)).toBeNull();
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
