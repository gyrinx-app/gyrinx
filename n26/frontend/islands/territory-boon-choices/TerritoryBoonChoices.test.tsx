import { act, render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, afterEach } from "vitest";
import {
    TerritoryBoonChoices,
    type TerritoryBoonChoicesProps,
} from "./TerritoryBoonChoices";
import { saveTerritoryBoons, mount } from "./entry";

const props: TerritoryBoonChoicesProps = {
    detailUrl: "/territory/",
    details: {
        kind: "Territory",
        catalogue: "Ruins",
        holder: "Rust Kings",
        holderHref: "/gang/",
        created: "today",
        income: { value: 35, contributed: 35, adjustment: 0, currency: true },
    },
    otherChoices: [],
    saveUrl: "/territory/boons/",
    csrfToken: "csrf",
    snapshot: "snapshot",
    effects: [],
    groups: [
        {
            key: "production",
            label: "Production",
            selected: "income",
            options: [
                {
                    value: "income",
                    label: "Income",
                    description: "Use the territory income.",
                    disabled: false,
                },
                {
                    value: "supplies",
                    label: "Supplies",
                    description: "Resolve the supplies manually.",
                    disabled: false,
                },
            ],
        },
        {
            key: "support",
            label: "Support",
            selected: "rep",
            options: [
                {
                    value: "rep",
                    label: "Reputation",
                    description: "",
                    disabled: false,
                },
                {
                    value: "medic",
                    label: "Medic",
                    description: "",
                    disabled: false,
                },
            ],
        },
    ],
};
afterEach(() => vi.unstubAllGlobals());

describe("Territory boon choices", () => {
    it("keeps Save in place and enables it only while choices differ", async () => {
        const user = userEvent.setup();
        render(
            <TerritoryBoonChoices
                {...props}
                onRefresh={vi.fn()}
                onSave={vi.fn()}
            />,
        );
        expect(
            (screen.getByRole("button", { name: "Save" }) as HTMLButtonElement)
                .disabled,
        ).toBe(true);
        expect(
            (screen.getByRole("radio", { name: "Income" }) as HTMLInputElement)
                .checked,
        ).toBe(true);
        expect(
            screen
                .getByRole("radio", { name: "Income" })
                .getAttribute("aria-describedby"),
        ).toBeTruthy();
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        expect(screen.getAllByRole("button", { name: "Save" })).toHaveLength(1);
        expect(
            (screen.getByRole("button", { name: "Save" }) as HTMLButtonElement)
                .disabled,
        ).toBe(false);
        await user.click(screen.getByRole("radio", { name: "Income" }));
        expect(
            (screen.getByRole("button", { name: "Save" }) as HTMLButtonElement)
                .disabled,
        ).toBe(true);
    });
    it("keeps a sole inline group label visible alongside other choice controls", () => {
        render(
            <TerritoryBoonChoices
                {...props}
                onRefresh={vi.fn()}
                groups={[props.groups[0]]}
                showLabels
                onSave={vi.fn()}
            />,
        );
        expect(screen.getByText("Production").className).not.toContain(
            "sr-only",
        );
    });
    it("saves changed groups together and disables controls while saving", async () => {
        const user = userEvent.setup();
        const save = vi.fn(() => new Promise<never>(() => {}));
        render(
            <TerritoryBoonChoices
                {...props}
                onRefresh={vi.fn()}
                onSave={save}
            />,
        );
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("radio", { name: "Medic" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(save).toHaveBeenCalledWith(
            {
                production: "supplies",
                support: "medic",
            },
            expect.objectContaining({ snapshot: "snapshot" }),
        );
        expect(
            (
                screen.getByRole("button", {
                    name: "Saving…",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        expect(
            (
                screen.getByRole("group", {
                    name: "Production",
                }) as HTMLFieldSetElement
            ).disabled,
        ).toBe(true);
    });
    it("keeps a failed draft for retry and submits only the changed choice", async () => {
        const user = userEvent.setup();
        const save = vi
            .fn()
            .mockRejectedValue(
                new Error(
                    "The boon choices changed. Reload this page before saving.",
                ),
            );
        render(
            <TerritoryBoonChoices
                {...props}
                onRefresh={vi.fn()}
                onSave={save}
            />,
        );
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect((await screen.findByRole("alert")).textContent).toContain(
            "Reload this page",
        );
        expect(
            (
                screen.getByRole("radio", {
                    name: "Supplies",
                }) as HTMLInputElement
            ).checked,
        ).toBe(true);
        expect(save).toHaveBeenCalledWith(
            { production: "supplies" },
            expect.objectContaining({ snapshot: "snapshot" }),
        );
        await waitFor(() =>
            expect(
                (
                    screen.getByRole("button", {
                        name: "Save",
                    }) as HTMLButtonElement
                ).disabled,
            ).toBe(false),
        );
    });
    it("keeps groups independent and supports native keyboard selection", async () => {
        const user = userEvent.setup();
        render(
            <TerritoryBoonChoices
                {...props}
                onRefresh={vi.fn()}
                onSave={vi.fn()}
            />,
        );
        const production = within(
            screen.getByRole("group", { name: "Production" }),
        );
        production.getByRole("radio", { name: "Income" }).focus();
        await user.keyboard("{ArrowDown}");
        expect(
            (
                production.getByRole("radio", {
                    name: "Supplies",
                }) as HTMLInputElement
            ).checked,
        ).toBe(true);
        expect(
            (
                screen.getByRole("radio", {
                    name: "Reputation",
                }) as HTMLInputElement
            ).checked,
        ).toBe(true);
    });
    it("preserves the server's error and sends the snapshot and CSRF token", async () => {
        const fetch = vi.fn().mockResolvedValue({
            ok: false,
            headers: new Headers({ "Content-Type": "application/json" }),
            json: async () => ({ error: "The boon choices changed." }),
        });
        vi.stubGlobal("fetch", fetch);
        await expect(
            saveTerritoryBoons(props, { production: "supplies" }),
        ).rejects.toThrow("The boon choices changed.");
        const [, request] = fetch.mock.calls[0];
        expect(request.headers["X-CSRFToken"]).toBe("csrf");
        expect(request.body.get("snapshot")).toBe("snapshot");
        expect(request.body.get("choice_production")).toBe("supplies");
    });
    it("asks for a reload after an authentication or CSRF redirect", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue({
                ok: true,
                redirected: true,
                headers: new Headers({ "Content-Type": "application/json" }),
            }),
        );
        await expect(
            saveTerritoryBoons(props, { production: "supplies" }),
        ).rejects.toThrow("Reload the page");
    });
    it("rejects an unexpected HTML response without losing the draft", async () => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue({
                ok: true,
                headers: new Headers({ "Content-Type": "text/html" }),
            }),
        );
        await expect(
            saveTerritoryBoons(props, { production: "supplies" }),
        ).rejects.toThrow("Reload the page");
    });
});

it("saves twice in place using the returned snapshot and income", async () => {
    const user = userEvent.setup();
    const editor = {
        ...props,
        snapshot: "second",
        groups: props.groups.map((g) => ({
            ...g,
            selected: g.key === "production" ? "supplies" : g.selected,
        })),
        details: {
            ...props.details,
            income: { ...props.details.income, value: 40 },
        },
    };
    const post = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({ editor, message: "Boons saved." }),
        )
        .mockResolvedValueOnce(
            Response.json({ editor: props, message: "Boons saved." }),
        );
    vi.stubGlobal("fetch", post);
    const host = document.createElement("div");
    document.body.append(host);
    let dispose: () => void = () => {};
    act(() => {
        dispose = mount(host, props);
    });
    try {
        const neighbour = screen.getByRole("radio", { name: "Medic" });
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(
            await screen.findByLabelText("Income breakdown: 40¢"),
        ).toBeTruthy();
        await user.click(screen.getByRole("radio", { name: "Income" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(
            await screen.findByLabelText("Income breakdown: 35¢"),
        ).toBeTruthy();
        expect(post.mock.calls[1][1].body.get("snapshot")).toBe("second");
        expect(screen.getByRole("radio", { name: "Medic" })).toBe(neighbour);
    } finally {
        act(dispose);
        host.remove();
    }
});

it("keeps a stale draft visible until the player loads current choices", async () => {
    const user = userEvent.setup();
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { error: "The boon choices changed." },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(Response.json({ editor: props }));
    vi.stubGlobal("fetch", fetch);
    const host = document.createElement("div");
    document.body.append(host);
    let dispose: () => void = () => {};
    act(() => {
        dispose = mount(host, props);
    });
    try {
        const draft = screen.getByRole<HTMLInputElement>("radio", {
            name: "Supplies",
        });
        await user.click(draft);
        const save = screen.getByRole<HTMLButtonElement>("button", {
            name: "Save",
        });
        await user.click(save);
        expect(await screen.findByRole("alert")).toBeTruthy();
        expect(draft.checked).toBe(true);
        expect(draft.matches(":disabled")).toBe(true);
        expect(save.disabled).toBe(true);
        await user.click(
            screen.getByRole("button", { name: "Load latest choices" }),
        );
        await waitFor(() => expect(draft.checked).toBe(false));
        expect(screen.queryByRole("alert")).toBeNull();
        expect(fetch.mock.calls[1][0]).toBe(props.detailUrl);
    } finally {
        act(dispose);
        host.remove();
    }
});

it("retries an uncertain write with the same draft before allowing a refresh", async () => {
    const user = userEvent.setup();
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("Connection lost"))
        .mockResolvedValueOnce(
            Response.json(
                { error: "The boon choices changed." },
                { status: 409 },
            ),
        );
    vi.stubGlobal("fetch", fetch);
    const host = document.createElement("div");
    document.body.append(host);
    let dispose = () => {};
    act(() => {
        dispose = mount(host, props);
    });
    try {
        const draft = screen.getByRole<HTMLInputElement>("radio", {
            name: "Supplies",
        });
        await user.click(draft);
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect(draft.checked).toBe(true);
        expect(draft.matches(":disabled")).toBe(true);
        expect(
            screen.queryByRole("button", { name: "Load latest choices" }),
        ).toBeNull();
        await user.click(screen.getByRole("button", { name: "Retry save" }));
        expect(fetch.mock.calls.map(([url]) => url)).toEqual([
            props.saveUrl,
            props.saveUrl,
        ]);
        expect(fetch.mock.calls[1][1].body.toString()).toBe(
            fetch.mock.calls[0][1].body.toString(),
        );
        expect(
            await screen.findByRole("button", { name: "Load latest choices" }),
        ).toBeTruthy();
    } finally {
        act(dispose);
        host.remove();
    }
});
