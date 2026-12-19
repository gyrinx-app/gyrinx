import { act, render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, afterEach } from "vitest";
import type { CampaignAssetProps } from "./CampaignAsset";
import { mount as mountPage } from "./entry";
import {
    TerritoryBoonChoices,
    type TerritoryBoonChoicesProps,
} from "./TerritoryBoonChoices";

function mount(host: HTMLElement, editor: TerritoryBoonChoicesProps) {
    const page: CampaignAssetProps = {
        title: editor.details.catalogue || editor.details.kind,
        breadcrumbs: [{ label: "Campaigns", href: "/campaigns/" }],
        actions: [],
        details: editor.details,
        editor,
        boons: [],
        battles: [],
        history: [],
        pages: null,
        csrfToken: editor.csrfToken,
    };
    return mountPage(host, page);
}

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
    recoveryKey: "territory-boons:player:holding",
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
afterEach(() => {
    sessionStorage.clear();
    vi.unstubAllGlobals();
});

describe("Territory boon choices", () => {
    it("keeps Save in place and enables it only while choices differ", async () => {
        const user = userEvent.setup();
        render(<TerritoryBoonChoices {...props} onRefresh={vi.fn()} />);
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
            />,
        );
        expect(screen.getByText("Production").className).not.toContain(
            "sr-only",
        );
    });
    it("saves changed groups together and disables controls while saving", async () => {
        const user = userEvent.setup();
        const save = vi.fn().mockReturnValue(new Promise<never>(() => {}));
        vi.stubGlobal("fetch", save);
        render(<TerritoryBoonChoices {...props} onRefresh={vi.fn()} />);
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("radio", { name: "Medic" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        const request = save.mock.calls[0][1];
        expect(Object.fromEntries(request.body)).toEqual({
            choice_production: "supplies",
            choice_support: "medic",
            snapshot: "snapshot",
            csrfmiddlewaretoken: "csrf",
        });
        expect(request.headers["X-CSRFToken"]).toBe("csrf");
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
            .mockResolvedValue(
                Response.json(
                    { error: "Review the chosen boon." },
                    { status: 400 },
                ),
            );
        vi.stubGlobal("fetch", save);
        render(<TerritoryBoonChoices {...props} onRefresh={vi.fn()} />);
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        expect((await screen.findByRole("alert")).textContent).toContain(
            "Review the chosen boon.",
        );
        expect(
            (
                screen.getByRole("radio", {
                    name: "Supplies",
                }) as HTMLInputElement
            ).checked,
        ).toBe(true);
        expect(save.mock.calls[0][1].body.has("choice_support")).toBe(false);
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
        render(<TerritoryBoonChoices {...props} onRefresh={vi.fn()} />);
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
        await waitFor(() =>
            expect(
                screen.getByRole<HTMLInputElement>("radio", {
                    name: "Supplies",
                }).checked,
            ).toBe(false),
        );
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

it("recovers a pending submission after reload using fresh credentials", async () => {
    const user = userEvent.setup();
    let finish!: (response: Response) => void;
    const fetch = vi
        .fn()
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(
            Response.json({ editor: props, message: "Boons saved." }),
        );
    vi.stubGlobal("fetch", fetch);
    const open = (editor: TerritoryBoonChoicesProps) =>
        render(<TerritoryBoonChoices {...editor} onRefresh={vi.fn()} />);
    const first = open({
        ...props,
        otherChoices: [
            {
                label: "Additional boons",
                choices: [
                    {
                        key: "extra",
                        label: "Extra",
                        href: "/extra/",
                        dismissHref: "",
                        restoreHref: "",
                        back: "",
                        resolved: false,
                        full: false,
                        several: true,
                        followsStatus: false,
                        chosen: "",
                        dismissed: false,
                    },
                ],
            },
        ],
    });
    await user.click(screen.getByRole("radio", { name: "Supplies" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(false);
    const link = screen.getByRole("link", { name: "Choose" });
    expect(link.closest('[data-busy="off"]')).toBeTruthy();
    expect(link.getAttribute("href")).toBe("/extra/");
    const retained = sessionStorage.getItem(props.recoveryKey);
    expect(Object.fromEntries(new URLSearchParams(retained!))).toMatchObject({
        snapshot: "snapshot",
        choice_production: "supplies",
    });
    first.unmount();
    for (const recoveryKey of [
        "territory-boons:other:holding",
        "territory-boons:player:other",
    ]) {
        const unrelated = open({ ...props, recoveryKey });
        expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
        expect(
            screen.getByRole("radio", { name: "Income" }).matches(":checked"),
        ).toBe(true);
        unrelated.unmount();
    }
    const archived = open({
        ...props,
        groups: props.groups.map((group) => ({
            ...group,
            options: group.options.filter(
                (option) => option.label !== "Supplies",
            ),
        })),
    });
    expect(
        screen.getByText(/Production — Supplies .*no longer available/),
    ).toBeTruthy();
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Retry save" })
            .disabled,
    ).toBe(false);
    archived.unmount();
    open({ ...props, snapshot: "fresh-snapshot", csrfToken: "fresh-token" });
    expect(
        screen
            .getByRole("radio", { name: "Supplies" })
            .matches(":checked:disabled"),
    ).toBe(true);
    await act(async () => {
        finish(Response.json({ editor: props, message: "Boons saved." }));
    });
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(retained);
    await user.click(screen.getByRole("button", { name: "Retry save" }));
    const request = fetch.mock.calls[1][1];
    expect(request.headers["X-CSRFToken"]).toBe("fresh-token");
    expect(Object.fromEntries(request.body)).toEqual({
        snapshot: "snapshot",
        choice_production: "supplies",
        csrfmiddlewaretoken: "fresh-token",
    });
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey)).toBeNull(),
    );
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);
});

it("refreshes the holding income without replacing a pending boon choice", async () => {
    const user = userEvent.setup();
    const form = render(
        <TerritoryBoonChoices {...props} onRefresh={vi.fn()} />,
    );
    await user.click(screen.getByRole("radio", { name: "Supplies" }));
    const details = {
        ...props.details,
        income: { ...props.details.income, value: 70, contributed: 70 },
    };
    form.rerender(
        <TerritoryBoonChoices
            {...props}
            snapshot="newer"
            details={details}
            onRefresh={vi.fn()}
        />,
    );
    expect(
        screen.getByRole("button", { name: "Income breakdown: 70¢" }),
    ).toBeTruthy();
    expect(screen.getByRole("radio", { name: "Supplies" })).toHaveProperty(
        "checked",
        true,
    );
    const fetcher = vi
        .fn()
        .mockResolvedValue(
            Response.json(
                { error: "Review changed choices." },
                { status: 409 },
            ),
        );
    vi.stubGlobal("fetch", fetcher);
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(fetcher.mock.calls[0][1].body.get("snapshot")).toBe("snapshot");
    expect(await screen.findByText("Review changed choices.")).toBeTruthy();
});
