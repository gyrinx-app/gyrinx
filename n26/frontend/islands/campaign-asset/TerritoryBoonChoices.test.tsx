import {
    act,
    render,
    screen,
    within,
    waitFor,
    fireEvent,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, afterEach } from "vitest";
import {
    CampaignAsset,
    type CampaignAssetProps,
    type BoonChoice,
} from "./CampaignAsset";
import { mount as mountPage } from "./entry";
import {
    arrivalFixture,
    props as pickerProps,
} from "../../test/choiceWorkflow";
import type { TerritoryBoonChoicesProps } from "./TerritoryBoonChoices";

const context = {
    key: "territory:player:gang:holding@1",
    scope: "player:gang",
    detailUrl: "/territory/",
    saveUrl: "/territory/boons/",
    recoveryKey: "territory-boons:player:holding",
    gangHref: "/gang/",
    signInHref: "/login/",
    csrfToken: "csrf",
    dismissals: {},
};

function page(editor: TerritoryBoonChoicesProps): CampaignAssetProps {
    return {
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
        choiceContext: {
            ...context,
            csrfToken: editor.csrfToken,
            recoveryKey: editor.recoveryKey,
            saveUrl: editor.saveUrl,
        },
    };
}
function mount(host: HTMLElement, editor: TerritoryBoonChoicesProps) {
    return mountPage(host, page(editor));
}
function open(editor: TerritoryBoonChoicesProps) {
    return render(<CampaignAsset {...page(editor)} />);
}

function result(
    editor: TerritoryBoonChoicesProps,
    requestKey = "first",
    replayed = false,
) {
    return Response.json({
        ...page(editor),
        requestKey,
        recoveryKey: editor.recoveryKey,
        message: "Boons saved.",
        replayed,
    });
}

function conflict(error: string) {
    return Response.json(
        {
            error,
            code: "revision_conflict",
            requestKey: "first",
            recoveryKey: props.recoveryKey,
        },
        { status: 409 },
    );
}

const props: TerritoryBoonChoicesProps = {
    detailUrl: "/territory/",
    revision: "revision",
    requestKey: "first",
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
    history.replaceState(null, "", "/");
});

describe("Territory boon choices", () => {
    it("keeps Save in place and enables it only while choices differ", async () => {
        const user = userEvent.setup();
        open(props);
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
        open({ ...props, groups: [props.groups[0]], showLabels: true });
        expect(screen.getByText("Production").className).not.toContain(
            "sr-only",
        );
    });
    it("saves changed groups together and disables controls while saving", async () => {
        const user = userEvent.setup();
        const save = vi.fn().mockReturnValue(new Promise<never>(() => {}));
        vi.stubGlobal("fetch", save);
        open(props);
        await user.click(screen.getByRole("radio", { name: "Supplies" }));
        await user.click(screen.getByRole("radio", { name: "Medic" }));
        await user.click(screen.getByRole("button", { name: "Save" }));
        const request = save.mock.calls[0][1];
        expect(Object.fromEntries(request.body)).toEqual({
            choice_production: "supplies",
            choice_support: "medic",
            snapshot: "snapshot",
            request_key: props.requestKey,
            recovery_key: props.recoveryKey,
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
        const save = vi.fn().mockResolvedValue(
            Response.json(
                {
                    error: "Review the chosen boon.",
                    requestKey: props.requestKey,
                    recoveryKey: props.recoveryKey,
                },
                { status: 400 },
            ),
        );
        vi.stubGlobal("fetch", save);
        open(props);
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
        open(props);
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
        requestKey: "second",
        revision: "new",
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
        .mockResolvedValueOnce(result(editor))
        .mockResolvedValueOnce(
            result({ ...props, requestKey: "third" }, "second"),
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
        .mockResolvedValueOnce(conflict("The boon choices changed."))
        .mockResolvedValueOnce(Response.json(page(props)));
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
        .mockResolvedValueOnce(conflict("The boon choices changed."));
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
            result({ ...props, requestKey: "new" }, "first", true),
        );
    vi.stubGlobal("fetch", fetch);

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
    open({
        ...props,
        requestKey: "fresh",
        snapshot: "fresh-snapshot",
        csrfToken: "fresh-token",
    });
    expect(
        screen
            .getByRole("radio", { name: "Supplies" })
            .matches(":checked:disabled"),
    ).toBe(true);
    await act(async () => {
        finish(result({ ...props, requestKey: "new" }, "first", true));
    });
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(retained);
    await user.click(screen.getByRole("button", { name: "Retry save" }));
    const request = fetch.mock.calls[1][1];
    expect(request.headers["X-CSRFToken"]).toBe("fresh-token");
    expect(Object.fromEntries(request.body)).toEqual({
        snapshot: "snapshot",
        choice_production: "supplies",
        csrfmiddlewaretoken: "fresh-token",
        request_key: props.requestKey,
        recovery_key: props.recoveryKey,
    });
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey)).toBeNull(),
    );
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);
});

const slot = "holding:holding@1:contracts";
const route = "/gang/choose/" + slot + "/";
const href = route + "?return=%2Fterritory%2F";
const contract: BoonChoice = {
    key: slot,
    label: "Contracts",
    href,
    back: context.detailUrl,
    resolved: false,
    full: false,
    several: true,
    dismissed: false,
    chosen: "",
    followsStatus: false,
    dismissHref: "/dismiss/",
    restoreHref: "",
};

function mixed(overrides: Partial<BoonChoice> = {}) {
    return {
        ...props,
        otherChoices: [
            { label: contract.label, choices: [{ ...contract, ...overrides }] },
        ],
    };
}
function hidden() {
    return {
        ...page(
            mixed({
                dismissed: true,
                dismissHref: "",
                restoreHref: "/restore/",
            }),
        ),
        choiceContext: { ...context, dismissals: { [slot]: "dismissed-row" } },
    };
}
function receipt(notice: string) {
    return async (_url: string, { body }: { body: URLSearchParams }) =>
        Response.json({
            cardKey: context.key,
            requestKey: body.get("request_key"),
            notice,
        });
}
const button = (name: string) => screen.getByRole("button", { name });
const link = (name: string) => screen.getByRole("link", { name });
const radio = (name: string) =>
    screen.getByRole<HTMLInputElement>("radio", { name });

it("can confirm a lost save after the last radio group disappears", async () => {
    const user = userEvent.setup();
    const current = { ...page(props), editor: null };
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new TypeError("Connection lost"))
        .mockResolvedValueOnce(
            Response.json({
                ...current,
                requestKey: props.requestKey,
                recoveryKey: props.recoveryKey,
                replayed: true,
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    const original = open(props);
    await user.click(radio("Supplies"));
    await user.click(button("Save"));
    await screen.findByRole("button", { name: "Retry save" });
    original.unmount();
    render(<CampaignAsset {...current} />);
    expect(screen.queryByRole("radio")).toBeNull();
    expect(
        screen.getByText(/Production — Supplies .*no longer available/),
    ).toBeTruthy();
    await user.click(button("Retry save"));
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey)).toBeNull(),
    );
    expect(fetcher.mock.calls[1][0]).toBe(props.saveUrl);
    expect(fetcher.mock.calls[1][1].body.toString()).toBe(
        fetcher.mock.calls[0][1].body.toString(),
    );
    expect(screen.queryByText("Confirm previous save")).toBeNull();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
});

it("keeps a mismatched receipt frozen until a matching rejection allows corrections", async () => {
    const user = userEvent.setup();
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            result({ ...props, requestKey: "fresh" }, "different"),
        )
        .mockResolvedValueOnce(
            Response.json(
                {
                    requestKey: props.requestKey,
                    recoveryKey: props.recoveryKey,
                    errors: {
                        choice_production: [
                            "Choose another production option.",
                        ],
                    },
                },
                { status: 422 },
            ),
        );
    vi.stubGlobal("fetch", fetcher);
    open(props);
    await user.click(radio("Supplies"));
    await user.click(button("Save"));
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(radio("Supplies").matches(":disabled:checked")).toBe(true);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeTruthy();
    await user.click(retry);
    expect(
        await screen.findByText("Choose another production option."),
    ).toBeTruthy();
    expect(radio("Supplies").disabled).toBe(false);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

it("dismisses and restores a choice without losing the original draft or quote", async () => {
    const user = userEvent.setup();
    const refreshed = {
        ...mixed(),
        requestKey: "fresh",
        snapshot: "later-snapshot",
        details: {
            ...props.details,
            income: { ...props.details.income, value: 70, contributed: 70 },
        },
    };
    const fetcher = vi
        .fn()
        .mockImplementationOnce(receipt("Dismissed."))
        .mockResolvedValueOnce(Response.json(hidden()))
        .mockImplementationOnce(receipt("Restored."))
        .mockResolvedValueOnce(Response.json(page(refreshed)))
        .mockResolvedValueOnce(conflict("Review changed choices."));
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    const original = radio("Supplies");
    await user.click(button("Dismiss Contracts"));
    const restore = await screen.findByRole("button", {
        name: "Restore Contracts",
    });
    expect(document.activeElement).toBe(restore);
    expect(original.checked).toBe(true);
    expect(fetcher.mock.calls[0][0]).toBe(contract.dismissHref);
    expect(Object.fromEntries(fetcher.mock.calls[0][1].body)).toMatchObject({
        source: "territory",
        back: context.detailUrl,
        card_key: context.key,
    });
    await user.click(restore);
    expect(await screen.findByLabelText("Income breakdown: 70¢")).toBeTruthy();
    expect(document.activeElement).toBe(link("Choose"));
    expect(fetcher.mock.calls[2][0]).toBe("/restore/");
    expect(fetcher.mock.calls[2][1].body.get("dismissal")).toBe(
        "dismissed-row",
    );
    expect(radio("Supplies")).toBe(original);
    expect(original.checked).toBe(true);
    await user.click(button("Save"));
    expect(fetcher.mock.calls[4][1].body.get("snapshot")).toBe("snapshot");
    expect(fetcher.mock.calls[4][1].body.get("request_key")).toBe("first");
    expect(await screen.findByText("Review changed choices.")).toBeTruthy();
});

it("retries just the read when a confirmed dismissal could not refresh the territory", async () => {
    const user = userEvent.setup();
    const fetcher = vi
        .fn()
        .mockImplementationOnce(receipt("Dismissed."))
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(Response.json(hidden()));
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    await user.click(button("Dismiss Contracts"));
    expect((await screen.findByRole("alert")).textContent).toContain("Saved.");
    expect(button("Save").matches(":disabled")).toBe(true);
    await user.click(button("Try again"));
    expect(
        await screen.findByRole("button", { name: "Restore Contracts" }),
    ).toBeTruthy();
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
        "/dismiss/",
        "/territory/",
        "/territory/",
    ]);
    expect(radio("Supplies").checked).toBe(true);
});

it("keeps a rejected field beside its group and counts the remaining issues by Save", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            Response.json(
                {
                    requestKey: props.requestKey,
                    recoveryKey: props.recoveryKey,
                    errors: {
                        choice_production: [
                            "Choose another production option.",
                        ],
                        choice_support: ["Choose a support option."],
                    },
                },
                { status: 422 },
            ),
        ),
    );
    open(mixed());
    await user.click(radio("Supplies"));
    await user.click(radio("Medic"));
    await user.click(button("Save"));
    const alert = await screen.findByRole("alert", { name: "Form issues" });
    expect(alert.textContent).toContain("Please fix 2 issues in the form.");
    expect(document.activeElement).toBe(alert);
    const group = screen.getByRole("group", { name: "Production" });
    expect(group.getAttribute("aria-invalid")).toBe("true");
    expect(
        within(group).getByText("Choose another production option.")
            .parentElement?.id,
    ).toBe(group.getAttribute("aria-describedby"));
    await user.click(radio("Income"));
    expect(screen.queryByText("Choose another production option.")).toBeNull();
    expect(alert.textContent).toContain("Please fix 1 issue in the form.");
    await user.click(radio("Reputation"));
    expect(screen.queryByRole("alert")).toBeNull();
});

it("requires review if a refreshed territory no longer matches the draft", async () => {
    const user = userEvent.setup();
    const latest = {
        ...hidden(),
        editor: {
            ...hidden().editor!,
            revision: "changed",
            snapshot: "changed",
        },
    };
    const fetcher = vi
        .fn()
        .mockImplementationOnce(receipt("Dismissed."))
        .mockResolvedValueOnce(Response.json(latest))
        .mockResolvedValueOnce(Response.json(latest));
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    await user.click(button("Dismiss Contracts"));
    const review = await screen.findByRole("button", {
        name: "Load latest choices",
    });
    expect(radio("Supplies").matches(":checked:disabled")).toBe(true);
    expect(button("Save").matches(":disabled")).toBe(true);
    expect(button("Restore Contracts").matches(":disabled")).toBe(true);
    await user.click(review);
    expect(
        await screen.findByRole("button", { name: "Restore Contracts" }),
    ).toBeTruthy();
    expect(radio("Income").checked).toBe(true);
    expect(
        fetcher.mock.calls.filter(([, options]) => options.method === "POST"),
    ).toHaveLength(1);
});

function pick(key: string, current = false) {
    const commandHref = route + "command/";
    const offer = pickerProps.offer!;
    const group = offer.groups[0];
    return Response.json({
        page: {
            ...pickerProps,
            action: href,
            commandHref,
            back: context.detailUrl,
            title: "Contracts",
            rollTable: null,
            offer: {
                ...offer,
                groups: [
                    {
                        ...group,
                        options: [
                            {
                                ...group.options[0],
                                current,
                                control: current ? "remove" : "choose",
                            },
                        ],
                    },
                ],
            },
            recoveryKey: "n26-choice:" + context.scope + ":" + slot,
            recoveryHref: href + "&recover=1",
            arrivalRecoveryKey: "n26-arrivals:" + context.scope,
            values: {
                ...pickerProps.values,
                request_key: key,
                returning: context.detailUrl,
                __choice_scope: context.scope,
                __choice_command: commandHref,
                __choice_revision: key,
            },
        },
    });
}

it("ignores a slow Forward read after a second Back to the same draft", async () => {
    history.replaceState(null, "", context.detailUrl);
    const user = userEvent.setup();
    let finish!: (value: Response) => void;
    const slow = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(pick("first"))
        .mockResolvedValueOnce(Response.json(page(mixed())))
        .mockReturnValueOnce(slow);
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    await user.click(link("Choose"));
    await screen.findByRole("button", { name: "Add Extra armour" });
    function visit(url: string) {
        history.replaceState(null, "", url);
        fireEvent(window, new PopStateEvent("popstate"));
    }
    visit(context.detailUrl);
    await waitFor(() => expect(document.activeElement).toBe(link("Choose")));
    visit(href);
    const signal = fetcher.mock.calls[2][1].signal;
    expect(signal.aborted).toBe(false);
    visit(context.detailUrl);
    expect(signal.aborted).toBe(true);
    await act(async () => finish(pick("late")));
    expect(radio("Supplies").checked).toBe(true);
    expect(document.activeElement).toBe(link("Choose"));
    expect(location.pathname).toBe(context.detailUrl);
});

it("answers a follow-up question and resumes the same territory draft", async () => {
    history.replaceState(null, "", context.detailUrl);
    const user = userEvent.setup();
    const question = arrivalFixture(["Transport"], context.detailUrl);
    question.action = question.action.replace("/arrivals/", "/gang/next/");
    question.commandHref = question.action.replace("next/", "next/command/");
    question.recoveryHref = question.action + "&recover=1";
    question.recoveryKey = "n26-arrivals:" + context.scope;
    question.back = context.detailUrl;
    Object.assign(question.values, {
        __choice_scope: context.scope,
        __choice_revision: JSON.stringify({ Transport: "first" }),
    });
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(pick("add"))
        .mockResolvedValueOnce(Response.json({ nextUrl: question.action }))
        .mockResolvedValueOnce(Response.json({ page: question }))
        .mockResolvedValueOnce(Response.json({ nextUrl: context.detailUrl }))
        .mockResolvedValueOnce(Response.json(page(mixed())));
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    await user.click(link("Choose"));
    await user.click(
        await screen.findByRole("button", { name: "Add Extra armour" }),
    );
    const group = await screen.findByRole("group", {
        name: "Transport for Vex",
    });
    await user.click(within(group).getByRole("radio"));
    await user.click(button("Continue"));
    await waitFor(() => expect(document.activeElement).toBe(link("Choose")));
    const submitted = fetcher.mock.calls[3][1].body;
    expect(submitted.get("__choice_inline_return")).toBe(context.detailUrl);
    expect(JSON.parse(submitted.get("selection"))).toEqual({
        Transport: "armour",
    });
    expect(location.pathname).toBe(context.detailUrl);
    expect(radio("Supplies").checked).toBe(true);
});

it("adds and removes picks and returns to the unsaved territory", async () => {
    history.replaceState(null, "", context.detailUrl);
    const user = userEvent.setup();
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(pick("add"))
        .mockResolvedValueOnce(Response.json({ nextUrl: href }))
        .mockResolvedValueOnce(pick("remove", true))
        .mockResolvedValueOnce(Response.json({ nextUrl: href }))
        .mockResolvedValueOnce(pick("repeat"))
        .mockResolvedValueOnce(Response.json(page(mixed())));
    vi.stubGlobal("fetch", fetcher);
    open(mixed());
    await user.click(radio("Supplies"));
    const draft = radio("Supplies");
    expect(fireEvent.click(link("Choose"), { ctrlKey: true })).toBe(true);
    expect(fetcher).not.toHaveBeenCalled();
    await user.click(link("Choose"));
    await user.click(
        await screen.findByRole("button", { name: "Add Extra armour" }),
    );
    await user.click(
        await screen.findByRole("button", { name: "Remove Extra armour" }),
    );
    await screen.findByRole("button", { name: "Add Extra armour" });
    expect(location.pathname).toBe(route);
    expect(link("Ruins").getAttribute("href")).toBe(context.detailUrl);
    await user.click(link("Done"));
    await waitFor(() => expect(document.activeElement).toBe(link("Choose")));
    expect(location.pathname).toBe(context.detailUrl);
    expect(radio("Supplies")).toBe(draft);
    expect(draft.checked).toBe(true);
    expect(fetcher.mock.calls[1][1].body.get("__choice_inline_return")).toBe(
        context.detailUrl,
    );
    expect(fetcher.mock.calls[1][1].body.get("request_key")).toBe("add");
    expect(fetcher.mock.calls[3][1].body.get("request_key")).toBe("remove");
    expect(fetcher.mock.calls[3][1].body.get("remove")).toBe("armour");
});
