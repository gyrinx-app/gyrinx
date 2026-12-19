import {
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { captureSuccessToasts } from "../../test/toasts";
import { mountHoldingDialogs } from "../../test/holdings";
import cotton from "../../generated/cotton.json";
import { TradePoints } from "./TradePoints";
import { GangEdit, type GangEditProps } from "./GangEdit";
import type { Offer, TradeSettings } from "./trade";

const props: Offer = {
    amountLabel: "Custom TP amount",
    amountDescription: "Replaces the total.",
    emptyMessage: "No model in The Ashen Choir adds Trade Points.",
    groups: [
        {
            name: "2 Trade Points each",
            options: [{ key: "vex", name: "Vex · 2 TP", points: 2 }],
        },
        {
            name: "1 Trade Point each",
            options: [{ key: "sura", name: "Sura · 1 TP", points: 1 }],
        },
    ],
};

function formText() {
    return document.body.textContent ?? "";
}

const page: TradeSettings = {
    tab: "trade-points",
    action: "/n26/gangs/dust/edit/",
    csrfToken: "csrf",
    excludedType: "",
    viewer: "player",
    manual: false,
    visit: {
        href: "/n26/gangs/dust/trade-points/",
        requestKey: "opening",
        revision: "last",
        activity: "",
        receipt: null,
        offer: props,
    },
    founding: {
        href: "/n26/gangs/dust/founding/",
        requestKey: "founding",
        revision: "last-grants",
        activity: "",
        act: "start",
        allowances: [],
    },
};

const visiting: TradeSettings = {
    ...page,
    visit: {
        ...page.visit,
        activity: "visit",
        requestKey: "closing",
        revision: "open",
        offer: null,
        receipt: {
            available: 3,
            spent: 1,
            remaining: 2,
            visitors: ["Vex", "Sura"],
            sources: "Leader, Champion",
            roster: [
                {
                    id: "model",
                    name: "Nix",
                    equipHref: "/equip/nix/?list=post",
                },
            ],
        },
    },
    founding: { ...page.founding, act: "", requestKey: "no-grants" },
};

function mount(initial: TradeSettings = page, pending = vi.fn()) {
    mountHoldingDialogs();
    return render(<TradePoints initial={initial} onPending={pending} />);
}

function renderForm(initial?: Partial<Offer>) {
    return mount({
        ...page,
        visit: {
            ...page.visit,
            receipt: null,
            offer: { ...props, ...initial },
        },
    }).container.querySelector("form")!;
}

function button(name: string) {
    return screen.getByRole<HTMLButtonElement>("button", { name });
}
const tick = () =>
    screen.getByRole<HTMLInputElement>("checkbox", { name: "Vex · 2 TP" });
const amount = () =>
    screen.getByLabelText<HTMLInputElement>("Custom TP amount");
const change = (value: string) =>
    fireEvent.change(amount(), { target: { value } });
function updated(requestKey: string, panel: TradeSettings, replay = false) {
    return Response.json({ requestKey, panel, message: "Saved.", replay });
}
function refused(requestKey: string, errors: Record<string, string[]>) {
    return Response.json(
        { requestKey, errors, terminal: true },
        { status: 422 },
    );
}

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

describe("TradePoints", () => {
    it("starts unticked and shows a zero total", () => {
        const form = renderForm();
        expect(
            (
                screen.getByRole("checkbox", {
                    name: "Vex · 2 TP",
                }) as HTMLInputElement
            ).checked,
        ).toBe(false);
        expect(screen.getByText("2 Trade Points each")).toBeTruthy();
        expect(screen.getByText("0").textContent).toBe("0");
        expect(new FormData(form).getAll("visiting")).toEqual([]);
        expect(
            screen
                .getByRole("button", { name: "Start visit" })
                .getAttribute("type"),
        ).toBe("submit");
    });

    it("adds the ticked models", () => {
        const form = renderForm();
        fireEvent.click(screen.getByRole("checkbox", { name: "Vex · 2 TP" }));
        fireEvent.click(screen.getByRole("checkbox", { name: "Sura · 1 TP" }));
        expect(screen.getByText("3").textContent).toBe("3");
        expect(new FormData(form).getAll("visiting")).toEqual(["vex", "sura"]);
    });

    it("shuts the ticks and drops the total when a figure is typed", () => {
        const form = renderForm();
        fireEvent.click(screen.getByRole("checkbox", { name: "Vex · 2 TP" }));
        fireEvent.change(screen.getByLabelText("Custom TP amount"), {
            target: { value: "9" },
        });
        expect(formText()).not.toContain("Selected models add");
        const box = screen.getByRole("checkbox", { name: "Vex · 2 TP" });
        expect((box as HTMLInputElement).checked).toBe(true);
        expect((box as HTMLInputElement).disabled).toBe(true);
        // The disabled style applies to the entire row.
        expect(box.closest("label")!.className).toBe(
            cotton.tickList.labelDisabled,
        );
        expect(new FormData(form).getAll("visiting")).toEqual([]);
        expect(new FormData(form).get("brought")).toBe("9");
    });

    it("treats a blank figure as no override", () => {
        renderForm();
        fireEvent.change(screen.getByLabelText("Custom TP amount"), {
            target: { value: "   " },
        });
        expect(formText()).toContain("Selected models add");
        expect(
            (
                screen.getByRole("checkbox", {
                    name: "Vex · 2 TP",
                }) as HTMLInputElement
            ).disabled,
        ).toBe(false);
    });

    it("offers only the amount when nobody adds Trade Points", () => {
        renderForm({ groups: [] });
        expect(
            screen.getByText("No model in The Ashen Choir adds Trade Points."),
        ).toBeTruthy();
        expect(screen.queryByRole("checkbox")).toBeNull();
        expect(formText()).not.toContain("Selected models add");
        expect(screen.getByLabelText("Custom TP amount")).toBeTruthy();
    });
});

it("keeps each error at its control and lets the player fix the amount without losing selections", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            refused("opening", { brought: ["Enter a whole number."] }),
        )
        .mockResolvedValueOnce(updated("opening", visiting));
    vi.stubGlobal("fetch", fetcher);
    const toasts = captureSuccessToasts();
    mount();
    fireEvent.click(tick());
    change("1.2");
    fireEvent.click(button("Start visit"));
    const error = await screen.findByText("Enter a whole number.");
    expect(amount().getAttribute("aria-invalid")).toBe("true");
    expect(amount().getAttribute("aria-describedby")).toContain(
        error.closest("[id]")!.id,
    );
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(tick().checked).toBe(true);
    change("");
    expect(screen.queryByText("Enter a whole number.")).toBeNull();
    fireEvent.click(screen.getByRole("checkbox", { name: "Sura · 1 TP" }));
    fireEvent.click(button("Start visit"));
    const link = await screen.findByRole("link", { name: "Equip Nix" });
    expect(link.getAttribute("href")).toBe("/equip/nix/?list=post");
    expect(screen.getByText("2 TP")).toBeTruthy();
    expect(fetcher.mock.calls[0][1].body.getAll("visiting")).toEqual([]);
    expect(fetcher.mock.calls[1][1].body.getAll("visiting")).toEqual([
        "vex",
        "sura",
    ]);
    expect(toasts).toEqual(["Saved."]);
    expect(document.activeElement).toBe(
        screen.getByRole("region", { name: "Trading Post" }),
    );
});

it("guards both commands while a visit starts and retains an explicit zero", async () => {
    let resolve!: (reply: Response) => void;
    const fetcher = vi.fn(
        () =>
            new Promise<Response>((done) => {
                resolve = done;
            }),
    );
    vi.stubGlobal("fetch", fetcher);
    const pending = vi.fn();
    mount(page, pending);
    change("0");
    const target = button("Start visit").form!;
    fireEvent.submit(target);
    fireEvent.submit(target);
    fireEvent.submit(button("Start founding").form!);
    expect(button("Start founding").disabled).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenCalledWith(
        page.visit.href,
        expect.objectContaining({
            body: expect.any(URLSearchParams),
            method: "POST",
        }),
    );
    const request = vi.mocked(fetch).mock.calls[0][1]!.body as URLSearchParams;
    expect(request.get("brought")).toBe("0");
    resolve(updated("opening", visiting));
    await screen.findByRole("button", { name: "Complete visit" });
    expect(pending.mock.calls).toEqual([[true], [false]]);
});

it("preserves the founding and visit panels together without losing a visitor draft", async () => {
    const active: TradeSettings = {
        ...page,
        visit: { ...page.visit, requestKey: "unused" },
        founding: {
            ...page.founding,
            act: "finish",
            activity: "active",
            revision: "opened",
            requestKey: "finishing",
            allowances: [
                {
                    id: "1",
                    name: "Vex",
                    available: 4,
                    spent: 1,
                    remaining: 3,
                    equipHref: "/equip/vex/",
                },
            ],
        },
    };
    const closed: TradeSettings = {
        ...active,
        founding: {
            ...active.founding,
            act: "reopen",
            requestKey: "reopening",
            revision: "done",
        },
    };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(updated("founding", active))
        .mockResolvedValueOnce(updated("finishing", closed))
        .mockResolvedValueOnce(updated("reopening", active));
    vi.stubGlobal("fetch", fetcher);
    mount();
    fireEvent.click(tick());
    change("11");
    fireEvent.click(button("Start founding"));
    expect(await screen.findByText("3 TP left · 1 of 4 spent")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Equip Vex" })).toBeTruthy();
    fireEvent.click(button("Complete founding"));
    fireEvent.click(
        await screen.findByRole("button", { name: "Reopen founding" }),
    );
    await screen.findByRole("button", { name: "Complete founding" });
    expect(tick().checked).toBe(true);
    expect(amount().value).toBe("11");
    expect(
        fetcher.mock.calls.map(([at, options]) => [
            at,
            options.body.get("act"),
            options.body.get("activity"),
        ]),
    ).toEqual([
        [page.founding.href, "start", ""],
        [page.founding.href, "finish", "active"],
        [page.founding.href, "reopen", "active"],
    ]);
});

it("reviews a changed balance before a second confirmation and cancels without finishing", async () => {
    const latest: TradeSettings = {
        ...visiting,
        visit: {
            ...visiting.visit,
            requestKey: "reviewed",
            revision: "spent",
            offer: null,
            receipt: { ...visiting.visit.receipt!, spent: 2, remaining: 1 },
        },
    };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                {
                    requestKey: "closing",
                    code: "activity_conflict",
                    errors: { __all__: ["Another model spent a point."] },
                    panel: latest,
                },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(updated("reviewed", page));
    vi.stubGlobal("fetch", fetcher);
    mount(visiting);
    const confirm = () =>
        within(screen.getByRole("dialog")).getByRole("button", {
            name: "Complete visit",
        });
    fireEvent.click(button("Complete visit"));
    expect(
        screen.getByText("The gang will lose 2 unspent Trade Points."),
    ).toBeTruthy();
    fireEvent.click(button("Cancel"));
    expect(fetcher).not.toHaveBeenCalled();
    fireEvent.click(button("Complete visit"));
    fireEvent.click(confirm());
    await screen.findByText("Another model spent a point.");
    expect(
        screen.getByText("The balance changed from 2 TP to 1 TP."),
    ).toBeTruthy();
    expect(
        screen.queryByText("The gang will lose 2 unspent Trade Points."),
    ).toBeNull();
    fireEvent.click(button("Review current visit"));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(fetcher).toHaveBeenCalledTimes(1);
    fireEvent.click(button("Complete visit"));
    expect(
        screen.getByText("The gang will lose 1 unspent Trade Point."),
    ).toBeTruthy();
    fireEvent.click(confirm());
    await screen.findByRole("button", { name: "Start visit" });
    expect(fetcher.mock.calls[1][1].body.get("revision")).toBe("spent");
    expect(fetcher.mock.calls[1][1].body.get("request_key")).toBe("reviewed");
});

it("recovers a lost finish after reload even when the visit has closed", async () => {
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(updated("closing", page, true));
    vi.stubGlobal("fetch", fetcher);
    const first = mount(visiting);
    fireEvent.click(button("Complete visit"));
    fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", {
            name: "Complete visit",
        }),
    );
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    mount({
        ...page,
        csrfToken: "fresh",
        visit: { ...page.visit, requestKey: "fresh-key" },
    });
    expect(tick().disabled).toBe(true);
    fireEvent.click(button("Retry save"));
    await screen.findByRole("button", { name: "Start visit" });
    const second = fetcher.mock.calls[1][1].body;
    expect(Object.fromEntries(second)).toEqual({
        ...Object.fromEntries(fetcher.mock.calls[0][1].body),
        csrfmiddlewaretoken: "fresh",
    });
    expect(second.get("act")).toBe("finish");
    expect(sessionStorage.length).toBe(0);
});

it("releases a rejected override after a lost reply and restores the previous selection", async () => {
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(
            refused("opening", { brought: ["Enter less than 1,000."] }),
        );
    vi.stubGlobal("fetch", fetcher);
    const first = mount();
    fireEvent.click(tick());
    change("1001");
    fireEvent.click(button("Start visit"));
    await screen.findByRole("button", { name: "Retry save" });
    first.unmount();
    mount({ ...page, visit: { ...page.visit, requestKey: "fresh-key" } });
    fireEvent.click(button("Retry save"));
    await screen.findByText("Enter less than 1,000.");
    expect(amount().disabled).toBe(false);
    expect(amount().value).toBe("1001");
    change("");
    expect(tick().checked).toBe(true);
    expect(tick().disabled).toBe(false);
    expect(button("Start visit").disabled).toBe(false);
});

it("keeps an uncertain command when the receipt belongs to another viewer", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            updated("opening", { ...visiting, viewer: "someone else" }),
        );
    vi.stubGlobal("fetch", fetcher);
    mount();
    fireEvent.click(tick());
    fireEvent.click(button("Start visit"));
    await screen.findByRole("button", { name: "Retry save" });
    expect(tick().disabled).toBe(true);
    expect(screen.queryByText("Nix")).toBeNull();
});

it("retains the exact request until the whole receipt can be displayed", async () => {
    const incomplete = structuredClone(visiting);
    Object.assign(incomplete.visit.receipt!, { spent: null });
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(updated("opening", incomplete))
        .mockResolvedValueOnce(updated("opening", visiting, true));
    vi.stubGlobal("fetch", fetcher);
    mount();
    fireEvent.click(tick());
    fireEvent.click(button("Start visit"));
    fireEvent.click(await screen.findByRole("button", { name: "Retry save" }));
    await screen.findByText("Nix");
    const [first, retry] = fetcher.mock.calls;
    expect(retry[1].body.toString()).toEqual(first[1].body.toString());
});

it("only offers the reviewed return address after the action’s visit ends", async () => {
    const target = "/n26/actions/one/resume/?stage=resolve";
    const href =
        visiting.visit.href +
        "?" +
        new URLSearchParams({ visit: "visit", return_url: target });
    const ended = (nextUrl: string) =>
        Response.json(
            {
                requestKey: "closing",
                code: "visit_ended",
                errors: { __all__: ["This Trading Post visit has ended."] },
                nextUrl,
            },
            { status: 409 },
        );
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(ended("//outside.invalid/"))
        .mockResolvedValueOnce(ended("/n26/another-action/"))
        .mockResolvedValueOnce(ended(target));
    vi.stubGlobal("fetch", fetcher);
    mount({ ...visiting, visit: { ...visiting.visit, href } });
    fireEvent.click(button("Complete visit"));
    fireEvent.click(
        within(screen.getByRole("dialog")).getByRole("button", {
            name: "Complete visit",
        }),
    );
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(
        screen.queryByRole("button", { name: "Return to action" }),
    ).toBeNull();
    fireEvent.click(retry);
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(button("Retry save").disabled).toBe(false));
    expect(
        screen.queryByRole("button", { name: "Return to action" }),
    ).toBeNull();
    fireEvent.click(button("Retry save"));
    await screen.findByText("This Trading Post visit has ended.");
    expect(screen.queryByText(/The gang will lose/)).toBeNull();
    expect(button("Return to action").type).toBe("button");
    expect(fetcher.mock.calls.every(([to]) => to === href)).toBe(true);
});

it("retries a lost start using the original models and never starts a second visit", async () => {
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(updated("opening", visiting, true));
    vi.stubGlobal("fetch", fetcher);
    const view = mount();
    fireEvent.click(tick());
    fireEvent.click(button("Start visit"));
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    mount({ ...visiting, csrfToken: "fresh" });
    fireEvent.click(button("Retry save"));
    await waitFor(() =>
        expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull(),
    );
    const retry = fetcher.mock.calls[1][1].body;
    expect(retry.getAll("visiting")).toEqual(["vex"]);
    expect(retry.get("act")).toBe("start");
    expect(retry.get("request_key")).toBe("opening");
    expect(retry.get("csrfmiddlewaretoken")).toBe("fresh");
    expect(button("Complete visit")).toBeTruthy();
    expect(sessionStorage.length).toBe(0);
});

it("keeps both drafts through tab history and refreshes the receipt after a cached return", async () => {
    const { action, viewer } = page;
    const editor: GangEditProps = {
        tab: "general",
        action,
        viewer,
        csrfToken: "token",
        name: "River Watch",
        budget: "1000",
        wealth: 1000,
        credits: 600,
        colour: "",
        gangType: "Escher",
        nameMaxLength: 100,
        cancelUrl: "/n26/gangs/dust/",
        revision: "draft",
        errors: {},
        page: {
            name: "River Watch",
            owner: { name: "owner" },
            gangHref: "/n26/gangs/dust/",
            tabs: [
                {
                    id: "general",
                    href: action,
                    label: "General",
                    current: true,
                },
                {
                    id: "trade-points",
                    href: page.visit.href,
                    label: "Trade Points",
                    current: false,
                },
            ],
            switcher: {
                heading: "Your gangs",
                menuLabel: "Switch to another gang",
                placeholder: "Search gangs",
                items: [],
            },
            editorScripts: [],
        },
    };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(Response.json(page))
        .mockResolvedValueOnce(updated("opening", visiting))
        .mockResolvedValueOnce(
            Response.json({
                ...visiting,
                visit: {
                    ...visiting.visit,
                    revision: "new-spend",
                    receipt: {
                        ...visiting.visit.receipt,
                        spent: 3,
                        remaining: 0,
                    },
                },
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    history.replaceState(null, "", action);
    render(<GangEdit {...editor} />);
    const name = () =>
        screen.getByRole<HTMLInputElement>("textbox", { name: "Gang name *" });
    fireEvent.change(name(), { target: { value: "Unsaved name" } });
    fireEvent.click(screen.getAllByRole("link", { name: "Trade Points" })[0]);
    await screen.findByRole("button", { name: "Start visit" });
    expect(location.pathname).toBe(page.visit.href);
    fireEvent.click(tick());
    change("3");
    history.replaceState(null, "", action);
    fireEvent.popState(window);
    expect(name().value).toBe("Unsaved name");
    history.replaceState(null, "", page.visit.href);
    fireEvent.popState(window);
    expect(amount().value).toBe("3");
    expect(tick().checked).toBe(true);
    expect(fetcher).toHaveBeenCalledTimes(1);
    fireEvent.click(button("Start visit"));
    await screen.findByText("2 TP");
    fireEvent(window, new PageTransitionEvent("pageshow", { persisted: true }));
    await screen.findByText("0 TP");
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual(
        Array(3).fill(page.visit.href),
    );
    fireEvent.click(screen.getAllByRole("link", { name: "General" })[0]);
    expect(name().value).toBe("Unsaved name");
});

it("shows the latest founding balance before allowing a fresh completion", async () => {
    const initial: TradeSettings = {
        ...page,
        founding: {
            ...page.founding,
            act: "finish",
            activity: "active",
            allowances: [
                {
                    id: "vex",
                    name: "Vex",
                    available: 4,
                    spent: 0,
                    remaining: 4,
                    equipHref: "/equip/vex/",
                },
            ],
        },
    };
    const changed = {
        ...initial,
        founding: {
            ...initial.founding,
            requestKey: "fresh",
            revision: "spent",
            allowances: [
                { ...initial.founding.allowances[0], spent: 3, remaining: 1 },
            ],
        },
    };
    const fetcher = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                {
                    requestKey: "founding",
                    code: "activity_conflict",
                    errors: { __all__: ["Review the current allowance."] },
                    panel: changed,
                },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(
            updated("fresh", {
                ...page,
                founding: {
                    ...page.founding,
                    requestKey: "finished",
                    act: "reopen",
                },
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    mount(initial);
    fireEvent.click(button("Complete founding"));
    await screen.findByText("Review the current allowance.");
    fireEvent.click(button("Review founding"));
    expect(screen.getByText("1 TP left · 3 of 4 spent")).toBeTruthy();
    expect(fetcher).toHaveBeenCalledOnce();
    fireEvent.click(button("Complete founding"));
    await screen.findByRole("button", { name: "Reopen founding" });
    expect(fetcher.mock.calls[1][1].body.get("revision")).toBe("spent");
});
