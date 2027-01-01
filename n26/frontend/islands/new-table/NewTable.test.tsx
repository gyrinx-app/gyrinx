import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { NewTable, type NewTableProps } from "./NewTable";

const page: NewTableProps = {
    title: "Create a table",
    lead: "Give it a name and choose its die. You add what it contains next.",
    action: "/n26/campaigns/dust/tables/new/",
    csrfToken: "csrf",
    submitLabel: "Create table",
    submitVariant: "success",
    cancelUrl: "/n26/campaigns/dust/tables/",
    cancelLabel: "Cancel",
    recoveryKey: "n26-new-table:dust:1",
    breadcrumbs: [{ label: "Create a table" }],
    errors: {},
    values: {
        request_key: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200",
        asset_type: "",
        name: "",
        dice: "",
    },
    assetLegend: "Asset type",
    assetDescription: "What the table contains.",
    assetTypes: [
        {
            value: "territory",
            label: "Territory",
            description: "A table of territories.",
        },
    ],
    nameLabel: "Name",
    nameMaxLength: 200,
    diceLegend: "Dice",
    diceDescription: "Choose Not rolled for a plain list.",
    dice: [
        { value: "", label: "Not rolled" },
        { value: "d3", label: "D3" },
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

test("keeps Cancel beside Create table and submits with Enter", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ nextUrl: "/n26/campaigns/dust/tables/turf/" }),
        );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<NewTable {...page} onNavigate={navigate} />);
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
    expect(
        screen.getByRole("link", { name: "Cancel" }).nextElementSibling,
    ).toBe(screen.getByRole("button", { name: "Create table" }));
    await userEvent.click(screen.getByRole("radio", { name: /Territory/ }));
    await userEvent.type(
        screen.getByRole("textbox", { name: "Name *" }),
        "Dust Falls Turf{Enter}",
    );
    expect(navigate).toHaveBeenCalledWith("/n26/campaigns/dust/tables/turf/");
});

test("creates a table from the chosen type, name, die and request key", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ nextUrl: "/n26/campaigns/dust/tables/turf/" }),
        );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<NewTable {...page} onNavigate={navigate} />);
    await userEvent.click(screen.getByRole("radio", { name: /Territory/ }));
    await userEvent.type(
        screen.getByRole("textbox", { name: "Name *" }),
        "Dust Falls Turf",
    );
    await userEvent.click(screen.getByRole("radio", { name: "D3" }));
    await userEvent.click(screen.getByRole("button", { name: "Create table" }));
    expect(navigate).toHaveBeenCalledWith("/n26/campaigns/dust/tables/turf/");
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("asset_type")).toBe("territory");
    expect(body.get("name")).toBe("Dust Falls Turf");
    expect(body.get("dice")).toBe("d3");
    expect(body.get("request_key")).toBe(page.values.request_key);
});

test("shows a name error and keeps the typed name", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            json(
                {
                    errors: {
                        __all__: [
                            "Dust Falls already has a table called Dust Falls Turf.",
                        ],
                    },
                },
                422,
            ),
        ),
    );
    render(<NewTable {...page} />);
    await userEvent.click(screen.getByRole("radio", { name: /Territory/ }));
    const name = screen.getByRole("textbox", { name: "Name *" });
    await userEvent.type(name, "Dust Falls Turf");
    await userEvent.click(screen.getByRole("button", { name: "Create table" }));
    expect((await screen.findByRole("alert")).textContent).toContain(
        "Dust Falls already has a table called Dust Falls Turf.",
    );
    expect((name as HTMLInputElement).value).toBe("Dust Falls Turf");
});
