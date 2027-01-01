import { act, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import type { ActionWorkflowProps } from "../../action-workflow/ActionWorkflow";
import { captureSuccessToasts } from "../../test/toasts";
import { mount } from "./entry";

const available = { available: true, additional: "", earned: false };
const props = {
    gang: "Ash Lanterns",
    gangHref: "/gang/",
    campaign: "Ashfall Dominion",
    campaignHref: "/campaign/",
    cycle: "Cycle 3",
    arbitrator: false,
    phase: "Takeover",
    history: [],
    fighters: [
        {
            id: "mara",
            name: "Mara",
            profile: "Spyrer Hunter",
            outOfAction: "",
            actions: [
                {
                    ...available,
                    id: "evolve",
                    name: "Suit evolution",
                    key: "suit-key",
                },
                {
                    ...available,
                    id: "train",
                    name: "Train",
                    key: "mara-train-key",
                },
            ],
        },
        {
            id: "flint",
            name: "Flint",
            profile: "Gang fighter",
            outOfAction: "",
            actions: [
                {
                    ...available,
                    id: "train",
                    name: "Train",
                    key: "flint-train-key",
                },
            ],
        },
    ],
    records: [],
    otherDrafts: [],
    paid: false,
    collector: "",
    unlimited: false,
    quote: "reviewed-quote",
    csrf: "token",
    decisionRecoveryKey: "post-cycle:player:gang:cycle",
    income: { amount: 0, sources: [] },
};

test("selecting an action waits for Start and submits that fighter's choice", async () => {
    const user = userEvent.setup();
    const post = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValue(
            Response.json(
                { error: "This action is no longer available." },
                { status: 409 },
            ),
        );
    const host = document.createElement("div");
    document.body.append(host);
    let unmount: (() => void) | undefined;
    act(() => {
        unmount = mount(host, props);
    });

    try {
        const choice = screen.getByRole<HTMLSelectElement>("combobox", {
            name: "Action for Mara",
        });
        expect(
            screen.getByRole("rowheader", { name: "Mara Spyrer Hunter" }),
        ).toBeTruthy();
        expect(choice.value).toBe("");
        expect(
            screen.getByRole<HTMLButtonElement>("button", {
                name: "Start action for Mara",
            }).disabled,
        ).toBe(true);
        expect(
            screen.getByRole<HTMLButtonElement>("button", {
                name: "Start Train for Flint",
            }).disabled,
        ).toBe(false);

        await user.selectOptions(choice, "train");
        expect(post).not.toHaveBeenCalled();
        const start = screen.getByRole<HTMLButtonElement>("button", {
            name: "Start Train for Mara",
        });
        await user.click(start);

        expect(post).toHaveBeenCalledOnce();
        expect(post.mock.calls[0][1]?.body?.toString()).toBe(
            "command=start&fighter=mara&action=train&key=mara-train-key",
        );
        expect(
            await screen.findByText("This action is no longer available."),
        ).toBeTruthy();
        expect(document.activeElement).toBe(screen.getByRole("alert"));
        expect(choice.value).toBe("train");
        expect(start.disabled).toBe(false);
    } finally {
        act(() => unmount?.());
        host.remove();
        post.mockRestore();
    }
});

const drill = {
    id: "drill",
    fighterId: "flint",
    name: "Flint",
    profile: "Gang fighter",
    action: "Crew drill",
    state: "Completed",
    selectedName: "Mara",
    usesActionOf: "mara",
    participation: ["Uses Mara’s action"],
    outcome: "+2 XP",
    actor: "Arbitrator",
    href: "/result/",
    status: "completed",
};

const spent = props.fighters.map((fighter) => ({
    ...fighter,
    actions: fighter.actions.map((action) => ({ ...action, available: false })),
}));

function draw(changes: Partial<Parameters<typeof mount>[1]> = {}) {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
    const host = document.createElement("div");
    document.body.append(host);
    let unmount: (() => void) | undefined;
    act(() => {
        unmount = mount(host, { ...props, ...changes });
    });
    dispose = () => {
        act(() => unmount?.());
        host.remove();
    };
    return userEvent.setup();
}

let dispose: (() => void) | undefined;
afterEach(() => {
    dispose?.();
    dispose = undefined;
    window.history.replaceState({}, "", "/");
    sessionStorage.clear();
    vi.restoreAllMocks();
});

test("a spent action links both fighters to the same result and leaves an exception", async () => {
    const user = draw({ fighters: spent, records: [drill] });
    expect(screen.getAllByRole("rowheader")[0].textContent).toContain("Mara");
    expect(screen.getByText("Action used for Crew drill")).toBeTruthy();
    expect(screen.getByText("Crew drill for Mara")).toBeTruthy();
    expect(
        screen
            .getByText("View Flint’s result")
            .closest("a")
            ?.getAttribute("href"),
    ).toBe("/result/");
    expect(screen.getByText("+2 XP").closest("a")?.getAttribute("href")).toBe(
        "/result/",
    );
    expect(screen.getByText("Recorded by Arbitrator")).toBeTruthy();
    expect(
        screen.getByText("No available actions left for Cycle 3."),
    ).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    await user.click(
        screen.getByRole("button", { name: "More actions for Mara" }),
    );
    await user.click(
        screen.getByRole("menuitem", { name: "Take another action" }),
    );
    const picker = screen.getByLabelText("Action for Mara");
    await user.selectOptions(picker, "train");
    expect(
        screen.getByRole<HTMLButtonElement>("button", {
            name: "Start Train for Mara",
        }).disabled,
    ).toBe(false);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.getByText("View Flint’s result")).toBeTruthy();
});

test("a fighter keeps all results beside a remaining additional use", async () => {
    const visit = {
        ...available,
        id: "visit",
        name: "Go to market",
        key: "extra",
        additional: "Local contacts",
    };
    const user = draw({
        fighters: [{ ...spent[1], actions: [...spent[1].actions, visit] }],
        records: [
            drill,
            { ...drill, id: "another", outcome: "+3 XP", href: "/other/" },
        ],
    });
    const roster = within(
        screen.getByRole("table", { name: "Fighter actions" }),
    );
    expect(roster.getAllByRole("rowheader")).toHaveLength(1);
    expect(roster.getByRole("rowheader").getAttribute("rowspan")).toBe("3");
    expect(screen.getByText("+3 XP").closest("a")?.getAttribute("href")).toBe(
        "/other/",
    );
    expect(screen.getByText("Extra action (Local contacts)")).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Start Go to market for Flint" }),
    ).toBeTruthy();
    expect(screen.queryByText(/No available actions/)).toBeNull();
    await user.click(
        screen.getByRole("button", { name: "More actions for Flint" }),
    );
    await user.click(
        screen.getByRole("menuitem", { name: "Take another action" }),
    );
    expect(screen.getByRole("option", { name: "Train" })).toBeTruthy();
});

test("drafts in this and earlier cycles stay with their fighter", async () => {
    const user = draw({
        fighters: [props.fighters[1]],
        records: [
            {
                ...drill,
                state: "Started",
                status: "started",
                usesActionOf: "",
                href: "/resume/",
            },
        ],
        otherDrafts: [
            {
                ...drill,
                id: "older",
                action: "Explore",
                state: "Started outside this cycle",
                href: "/older/",
            },
        ],
    });
    expect(screen.getByText("In progress")).toBeTruthy();
    expect(screen.getByText("Started outside this cycle")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Resume Crew drill for Flint" })
            .getAttribute("href"),
    ).toBe("/resume/");
    expect(
        screen
            .getByRole("link", { name: "Resume Explore for Flint" })
            .getAttribute("href"),
    ).toBe("/older/");
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(screen.queryByRole("columnheader", { name: "Result" })).toBeNull();
    await user.click(
        screen.getByRole("button", { name: "More actions for Flint" }),
    );
    await user.click(screen.getByRole("menuitem", { name: "Take an action" }));
    expect(
        screen.getByRole("combobox", { name: "Action for Flint" }),
    ).toBeTruthy();
});

test("out-of-action fighters stay selectable after the active roster", async () => {
    const user = draw({
        fighters: [
            { ...props.fighters[0], outOfAction: "Critically Damaged" },
            props.fighters[1],
        ],
    });
    expect(screen.getAllByRole("rowheader")[0].textContent).toContain("Flint");
    expect(screen.getByText("Out of action")).toBeTruthy();
    expect(screen.getByText("Critically Damaged")).toBeTruthy();
    expect(screen.queryByLabelText("Action for Mara")).toBeNull();
    await user.click(
        screen.getByRole("button", { name: "More actions for Mara" }),
    );
    await user.click(screen.getByRole("menuitem", { name: "Take an action" }));
    expect(
        screen.getByLabelText<HTMLSelectElement>("Action for Mara").disabled,
    ).toBe(false);
});

test("recorded actions links open history including undone actions and former fighters", async () => {
    window.history.replaceState({}, "", "/?actions=recorded&action=train");
    const user = draw({
        records: [
            {
                ...drill,
                usesActionOf: "",
                state: "Undone",
                status: "undone",
                href: "",
                participation: ["Selected Mara"],
            },
            {
                ...drill,
                id: "past",
                fighterId: "former",
                name: "Old Jack",
                href: "",
                usesActionOf: "",
            },
        ],
    });
    const history = within(
        screen.getByRole("dialog", { name: "Action history" }),
    );
    expect(history.getByText("Undone")).toBeTruthy();
    expect(history.getByText("Old Jack")).toBeTruthy();
    expect(history.queryByRole("link")).toBeNull();
    await user.click(history.getByRole("button", { name: "Close history" }));
    expect(location.search).toBe("?action=train");
    expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "History" }),
    );
    expect(screen.queryByText("Old Jack")).toBeNull();
    expect(screen.queryByText("Undone")).toBeNull();
    expect(
        screen.getByLabelText<HTMLSelectElement>("Action for Mara").value,
    ).toBe("train");
    await user.click(screen.getByRole("button", { name: "History" }));
    expect(location.search).toContain("actions=recorded");
    expect(screen.getByRole("dialog")).toBeTruthy();
});

test("collecting income shows the saved receipt and preserves the fighter selection", async () => {
    const user = userEvent.setup();
    const toast = vi.fn();
    window.addEventListener("toast", toast);
    const post = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(
            Response.json({ receipt: { income: { amount: 5 } } }),
        )
        .mockResolvedValueOnce(
            Response.json({
                message: "Collected 12¢ in cycle income.",
                receipt: {
                    collector: "Arbitrator",
                    income: {
                        amount: 12,
                        sources: [{ name: "Mine", value: 12 }],
                    },
                },
            }),
        );
    const host = document.createElement("div");
    document.body.append(host);
    let unmount: (() => void) | undefined;
    act(() => {
        unmount = mount(host, props);
    });
    try {
        const choice = screen.getByRole<HTMLSelectElement>("combobox", {
            name: "Action for Mara",
        });
        await user.selectOptions(choice, "train");
        const collect = screen.getByRole("button", { name: "Collect income" });
        await user.click(collect);
        expect(await screen.findByRole("alert")).toBeTruthy();
        expect(toast).not.toHaveBeenCalled();
        await user.click(collect);
        await user.click(
            await screen.findByRole("button", { name: "12¢ received" }),
        );
        expect(
            await screen.findByText("Collected by Arbitrator."),
        ).toBeTruthy();
        expect(
            screen.queryByRole("button", { name: "Collect income" }),
        ).toBeNull();
        expect(screen.getByText("Mine")).toBeTruthy();
        expect(toast).toHaveBeenCalledTimes(1);
        expect(toast.mock.calls[0][0].detail).toMatchObject({
            message: "Collected 12¢ in cycle income.",
            variant: "success",
        });
        expect(screen.getAllByText("12¢")).toHaveLength(2);
        expect(screen.getByRole("combobox", { name: "Action for Mara" })).toBe(
            choice,
        );
        expect(choice.value).toBe("train");
        expect(choice.disabled).toBe(false);
        expect(
            post.mock.calls.map(([, options]) => options?.body?.toString()),
        ).toEqual([
            "command=income&quote=reviewed-quote",
            "command=income&quote=reviewed-quote",
        ]);
    } finally {
        window.removeEventListener("toast", toast);
        act(() => unmount?.());
        host.remove();
        post.mockRestore();
    }
});

const flowPath = "/fighters/flint/action-uses/walk/";
const reviewPath = flowPath + "review/";
const donePath = flowPath + "done/";

function step(done = false): ActionWorkflowProps {
    const stage = done ? "done" : "review";
    return {
        title: "Train",
        modelName: "Flint",
        gangName: props.gang,
        gangHref: props.gangHref,
        modelHref: "/fighters/flint/",
        postCycleHref: "/",
        postCycleName: "Cycle 3",
        facts: {
            stage,
            submit_label: done ? "" : "Confirm",
            cancel_href: done ? "" : flowPath + "cancel/",
            done_href: done ? "/" : "",
            outcome: "Gain two marks",
            steps: [{ label: done ? "Completed" : "Review", current: true }],
            prices: [],
            payments: [],
            receipt: [],
            outcomes: [],
            items: [],
            advancements: [],
            skillGroups: [],
            attempts: [],
            reviewChoice: null,
            changes: [
                {
                    kind: "counter",
                    name: "Marks",
                    before: 3,
                    after: 5,
                    removed_count: 0,
                    slot_type: "",
                },
            ],
            skillRoll: null,
            roll: null,
        },
        values: {
            draft_key: "draft:walk:" + stage,
            gang_id: "gang",
            command_key: "command-key",
            revision: "2",
            target_kind: "flow",
            target_id: "walk",
            target_step: stage,
            target_allowance: "",
            target_pick: "",
            target_allowance_present: "0",
            target_pick_present: "0",
            submitted_summary: "",
        },
        errors: {},
        initialConflict: false,
        fields: [],
        hiddenFields: [],
        action: done ? donePath : reviewPath,
        commandHref: "/command/?presentation=dialog",
        displayHref: "/display/",
        csrfToken: "fresh",
        recoveryKey: "actor:gang:flint",
        draftKey: "draft:walk:" + stage,
        draftScope: "draft:",
        recoveryHref: reviewPath + "?recover=1&gang_id=gang",
        signInHref: "/login/",
    };
}
const confirmed = {
    saved: true,
    nextUrl: donePath,
    facts: {
        action: "Train",
        record: "walk",
        revision: 3,
        state: "completed",
        outcome: "Gain two marks",
        selection: "",
        rolls: [],
        counterAward: { name: "Marks", amount: 2 },
    },
};
const result = {
    ...drill,
    id: "walk",
    action: "Train",
    outcome: "+2 Marks",
    actor: "",
    usesActionOf: "",
    selectedName: "",
    participation: [],
    href: donePath,
};
const refreshed = {
    ...props,
    fighters: [props.fighters[0], spent[1]],
    records: [result],
};

function begin() {
    return vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(Response.json({ href: reviewPath }))
        .mockResolvedValueOnce(Response.json({ props: step() }));
}

async function forward() {
    await act(async () => {
        const popped = new Promise((resolve) =>
            window.addEventListener("popstate", resolve, { once: true }),
        );
        window.history.forward();
        await popped;
    });
}

test("confirms a fighter action in place and preserves another fighter’s selection", async () => {
    const request = begin()
        .mockResolvedValueOnce(Response.json(confirmed))
        .mockResolvedValueOnce(Response.json({ props: refreshed }));
    const messages = captureSuccessToasts();
    const user = draw();
    const choice = screen.getByLabelText<HTMLSelectElement>("Action for Mara");
    await user.selectOptions(choice, "train");
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    await user.click(await screen.findByRole("button", { name: "Confirm" }));
    expect(await screen.findByText("+2 Marks")).toBeTruthy();
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        "/",
        reviewPath,
        step().commandHref,
        "/",
    ]);
    const body = request.mock.calls[2][1]?.body as URLSearchParams;
    expect(body.get("command_key")).toBe("command-key");
    expect(body.get("csrfmiddlewaretoken")).toBe("fresh");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(location.pathname).toBe("/");
    expect(messages).toEqual(["Flint gained 2 Marks."]);
    expect(screen.getByLabelText("Action for Mara")).toBe(choice);
    expect(choice.value).toBe("train");
    request.mockResolvedValueOnce(Response.json({ props: step(true) }));
    await forward();
    expect(await screen.findByRole("link", { name: "Done" })).toBeTruthy();
    expect(location.pathname).toBe(donePath);
    expect(location.search).toBe("");
    expect(screen.queryByRole("button", { name: "Confirm" })).toBeNull();
});

test("close keeps a resumable draft and Cancel action cancels only that draft", async () => {
    const draft = {
        ...result,
        state: "Started",
        status: "started",
        href: flowPath + "resume/",
    };
    const request = begin()
        .mockResolvedValueOnce(
            Response.json({ props: { ...props, records: [draft] } }),
        )
        .mockResolvedValueOnce(Response.json({ nextUrl: reviewPath }))
        .mockResolvedValueOnce(Response.json({ props: step() }))
        .mockResolvedValueOnce(
            Response.json({
                ...confirmed,
                facts: {
                    ...confirmed.facts,
                    state: "cancelled",
                    counterAward: null,
                },
            }),
        )
        .mockResolvedValueOnce(Response.json({ props }));
    const user = draw();
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    await screen.findByRole("button", { name: "Confirm" });
    expect(location.pathname).toBe(reviewPath);
    await user.click(screen.getByRole("button", { name: "Close" }));
    await user.click(
        await screen.findByRole("link", { name: "Resume Train for Flint" }),
    );
    await user.click(
        await screen.findByRole("button", { name: "Cancel action" }),
    );
    expect(
        await screen.findByRole("button", { name: "Start Train for Flint" }),
    ).toBeTruthy();
    expect(request).toHaveBeenCalledTimes(7);
    expect(
        (request.mock.calls[5][1]?.body as URLSearchParams).get("target_step"),
    ).toBe("cancel");
    await forward();
    expect(location.pathname).toBe("/");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(request).toHaveBeenCalledTimes(7);
});

test("a draft completed in another tab refreshes the row when the result closes", async () => {
    const draft = {
        ...result,
        state: "Started",
        status: "started",
        href: flowPath + "resume/",
    };
    const user = draw({ records: [draft] });
    vi.spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(Response.json({ nextUrl: donePath }))
        .mockResolvedValueOnce(Response.json({ props: step(true) }))
        .mockResolvedValueOnce(Response.json({ props: refreshed }));
    await user.click(
        screen.getByRole("link", { name: "Resume Train for Flint" }),
    );
    await user.click(await screen.findByRole("link", { name: "Done" }));
    expect(await screen.findByText("+2 Marks")).toBeTruthy();
    expect(screen.queryByText("In progress")).toBeNull();
});

test("a pending save survives Back and a failed refresh has a read-only retry", async () => {
    let complete!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        complete = resolve;
    });
    const request = begin()
        .mockReturnValueOnce(pending)
        .mockResolvedValueOnce(Response.json({ props: {} }))
        .mockResolvedValueOnce(Response.json({ props: refreshed }));
    const user = draw();
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    await user.click(await screen.findByRole("button", { name: "Confirm" }));
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Close" })
            .disabled,
    ).toBe(true);
    await act(async () => {
        const popped = new Promise((resolve) =>
            window.addEventListener("popstate", resolve, { once: true }),
        );
        window.history.back();
        await popped;
    });
    expect(location.search).toContain("recover=1");
    expect(screen.getByRole("dialog", { name: "Train" })).toBeTruthy();
    await act(async () => complete(Response.json(confirmed)));
    const retry = await screen.findByRole("button", { name: "Retry refresh" });
    expect(document.activeElement).toBe(screen.getByRole("alert"));
    expect(
        screen.getByRole<HTMLButtonElement>("button", {
            name: "Start Train for Flint",
        }).disabled,
    ).toBe(true);
    await user.click(retry);
    expect(await screen.findByText("+2 Marks")).toBeTruthy();
    expect(
        request.mock.calls.filter(([, options]) => options?.method === "POST"),
    ).toHaveLength(2);
});

test("opening a result from history returns to the same history list", async () => {
    const user = draw(refreshed);
    const request = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(Response.json({ props: step(true) }));
    await user.click(screen.getByRole("button", { name: "History" }));
    const history = screen.getByRole("dialog", { name: "Action history" });
    const trigger = within(history).getByText("+2 Marks");
    await user.click(trigger);
    await user.click(
        await screen.findByRole("link", { name: "Back to history" }),
    );
    await waitFor(() =>
        expect(screen.queryByRole("dialog", { name: "Train" })).toBeNull(),
    );
    expect(location.search).toBe("?actions=recorded");
    expect(screen.getByRole("dialog", { name: "Action history" })).toBe(
        history,
    );
    expect(document.activeElement).toBe(trigger.closest("a"));
    expect(request).toHaveBeenCalledOnce();
});

test("an unavailable step keeps a direct link and Back refreshes the new draft", async () => {
    vi.spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(Response.json({ href: reviewPath }))
        .mockResolvedValueOnce(Response.json({ props: {} }, { status: 404 }))
        .mockResolvedValueOnce(Response.json({ props }));
    const user = draw();
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    const fallback = await screen.findByRole("link", {
        name: "Open full page",
    });
    expect(fallback.getAttribute("href")).toBe(reviewPath);
    act(() => window.history.back());
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() =>
        expect(
            screen.getByRole<HTMLButtonElement>("button", {
                name: "Start Train for Flint",
            }).disabled,
        ).toBe(false),
    );
});

test("a roll keeps the outcome open even if it awards a counter", async () => {
    const messages = captureSuccessToasts();
    const request = begin()
        .mockResolvedValueOnce(
            Response.json({
                ...confirmed,
                facts: { ...confirmed.facts, rolls: [{ dice: "D6", roll: 3 }] },
            }),
        )
        .mockResolvedValueOnce(Response.json({ props: step(true) }))
        .mockResolvedValueOnce(Response.json({ props: refreshed }));
    const user = draw();
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    await user.click(await screen.findByRole("button", { name: "Confirm" }));
    const done = await screen.findByRole("link", { name: "Done" });
    expect(location.pathname).toBe(donePath);
    expect(request).toHaveBeenCalledTimes(4);
    expect(messages).toEqual([]);
    await user.click(done);
    expect(await screen.findByText("+2 Marks")).toBeTruthy();
});

test("retrying a lost reply confirms the original command and opens the current result", async () => {
    const request = begin()
        .mockRejectedValueOnce(new TypeError("disconnected"))
        .mockResolvedValueOnce(
            Response.json({
                ...confirmed,
                replayed: true,
                reviewUrl: donePath,
            }),
        )
        .mockResolvedValueOnce(Response.json({ props: step(true) }))
        .mockResolvedValueOnce(Response.json({ props: refreshed }));
    const user = draw();
    await user.click(
        screen.getByRole("button", { name: "Start Train for Flint" }),
    );
    await user.click(await screen.findByRole("button", { name: "Confirm" }));
    await user.click(await screen.findByRole("button", { name: "Retry save" }));
    expect(request.mock.calls[3][1]?.body?.toString()).toBe(
        request.mock.calls[2][1]?.body?.toString(),
    );
    expect(sessionStorage.getItem(step().recoveryKey)).toBeNull();
    await user.click(
        await screen.findByRole("link", { name: "Open current action" }),
    );
    await user.click(await screen.findByRole("link", { name: "Done" }));
    expect(await screen.findByText("+2 Marks")).toBeTruthy();
    expect(request).toHaveBeenCalledTimes(6);
});

test("a draft cancelled in another tab returns to the current roster without replaying it", async () => {
    const draft = {
        ...result,
        state: "Started",
        status: "started",
        href: flowPath + "resume/",
    };
    const user = draw({ records: [draft] });
    const request = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(
            Response.json({
                nextUrl: "/",
                notices: [{ tone: "info", text: "This flow was cancelled." }],
            }),
        )
        .mockResolvedValueOnce(Response.json({ props }));
    const info = vi.fn();
    window.addEventListener("toast", info, { once: true });
    await user.click(
        screen.getByRole("link", { name: "Resume Train for Flint" }),
    );
    expect(
        await screen.findByRole("button", { name: "Start Train for Flint" }),
    ).toBeTruthy();
    expect(info.mock.calls[0][0].detail).toMatchObject({
        variant: "info",
        message: "This flow was cancelled.",
    });
    expect(request.mock.calls.map(([href]) => href)).toEqual([
        new URL(draft.href, location.href).href,
        "/",
    ]);
});

test("an empty action roster does not mean the gang has no fighters", () => {
    draw({ fighters: [] });
    expect(
        screen.getByText("No fighter actions are available to start."),
    ).toBeTruthy();
    expect(screen.queryByText("This gang has no fighters.")).toBeNull();
});

const waterCheck = {
    name: "Water supply",
    fighter: "Mara",
    dice: "d6",
    optional: true,
    key: "roll",
    revision: "checked",
};
const confirmedCheck = {
    resolved: true,
    key: waterCheck.key,
    message: "Water supply resolved.",
};

test("records a check before offering fighter actions", async () => {
    const messages = captureSuccessToasts();
    const post = vi
        .spyOn(globalThis, "fetch")
        .mockResolvedValueOnce(Response.json(confirmedCheck))
        .mockResolvedValueOnce(
            Response.json({
                props: {
                    ...props,
                    checks: {
                        pending: [],
                        resolved: [
                            {
                                name: "Water supply",
                                fighter: "Mara",
                                result: "Recovered",
                                faces: [6],
                                credits: 0,
                            },
                        ],
                    },
                },
            }),
        );
    const user = draw({
        fighters: [],
        checks: {
            pending: [waterCheck],
            resolved: [],
        },
    });
    expect(screen.queryByText("Flint")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Record my roll" }));
    await user.selectOptions(screen.getByLabelText("Mara die 1"), "6");
    await user.click(screen.getByRole("button", { name: "Confirm result" }));
    await screen.findByText(/Recovered/);
    expect(screen.getByText("Flint")).toBeTruthy();
    expect(String(post.mock.calls[0][1]?.body)).toContain("faces=%5B6%5D");
    expect(messages).toEqual([confirmedCheck.message]);
});

test("an interrupted check freezes the dice and retries the original decision after reload", async () => {
    const messages = captureSuccessToasts();
    const post = vi
        .spyOn(globalThis, "fetch")
        .mockRejectedValueOnce(new Error("Lost response"))
        .mockResolvedValueOnce(
            Response.json({ ...confirmedCheck, key: "other" }),
        )
        .mockResolvedValueOnce(Response.json(confirmedCheck))
        .mockRejectedValueOnce(new Error("Lost refresh"))
        .mockResolvedValueOnce(Response.json({ props }));
    const user = draw({
        checks: { pending: [waterCheck], resolved: [] },
        csrf: "old-token",
    });
    await user.click(screen.getByRole("button", { name: "Record my roll" }));
    await user.selectOptions(screen.getByLabelText("Mara die 1"), "6");
    await user.click(screen.getByRole("button", { name: "Confirm result" }));
    expect(
        screen.getByLabelText<HTMLSelectElement>("Mara die 1").disabled,
    ).toBe(true);
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Cancel" })
            .disabled,
    ).toBe(true);
    expect(sessionStorage.getItem(props.decisionRecoveryKey)).not.toContain(
        "old-token",
    );
    dispose?.();
    const next = draw({
        checks: { pending: [], resolved: [] },
        csrf: "new-token",
    });
    const retry = () =>
        next.click(screen.getByRole("button", { name: "Retry save" }));
    await retry();
    expect(messages).toEqual([]);
    await retry();
    const fields = (index: number) =>
        Object.fromEntries(
            new URLSearchParams(String(post.mock.calls[index][1]?.body)),
        );
    expect(fields(2)).toEqual({
        ...fields(0),
        csrfmiddlewaretoken: "new-token",
    });
    expect(fields(2)).toMatchObject({
        command: "decide",
        key: "roll",
        revision: "checked",
        mode: "record",
        faces: "[6]",
    });
    expect(sessionStorage.getItem(props.decisionRecoveryKey)).toBeNull();
    expect(messages).toEqual([confirmedCheck.message]);
    await next.click(
        await screen.findByRole("button", { name: "Retry refresh" }),
    );
    expect(messages).toEqual([confirmedCheck.message]);
    expect(post).toHaveBeenCalledTimes(5);
});

test("a refused retry reloads the available checks only after the original key is retired", async () => {
    const messages = captureSuccessToasts();
    const refusal = {
        error: "This check has changed.",
        terminal: true,
        key: waterCheck.key,
    };
    const post = vi
        .spyOn(globalThis, "fetch")
        .mockRejectedValueOnce(new Error("Lost response"))
        .mockResolvedValueOnce(
            Response.json({ ...refusal, key: "another" }, { status: 422 }),
        )
        .mockResolvedValueOnce(Response.json(refusal, { status: 422 }))
        .mockResolvedValueOnce(Response.json({ props }));
    const user = draw({ checks: { pending: [waterCheck], resolved: [] } });
    await user.click(screen.getByRole("button", { name: "Skip" }));
    const retry = () =>
        user.click(screen.getByRole("button", { name: "Retry save" }));
    await retry();
    expect(sessionStorage.getItem(props.decisionRecoveryKey)).toContain(
        "mode=skip",
    );
    await retry();
    expect(post.mock.calls[2][0]).toBe("/?recover=1");
    expect(sessionStorage.getItem(props.decisionRecoveryKey)).toBeNull();
    expect(screen.getByText(refusal.error)).toBeTruthy();
    expect(screen.getByText("Flint")).toBeTruthy();
    expect(messages).toEqual([]);
});

test("an expired session on retry keeps the original decision until sign-in", async () => {
    vi.spyOn(globalThis, "fetch")
        .mockRejectedValueOnce(new Error("Lost response"))
        .mockResolvedValueOnce(Response.json({}, { status: 401 }));
    const user = draw({ checks: { pending: [waterCheck], resolved: [] } });
    await user.click(screen.getByRole("button", { name: "Skip" }));
    await user.click(screen.getByRole("button", { name: "Retry save" }));
    expect(screen.getByRole("button", { name: "Reload form" })).toBeTruthy();
    expect(sessionStorage.getItem(props.decisionRecoveryKey)).toContain(
        "mode=skip",
    );
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Skip" })
            .disabled,
    ).toBe(true);
});
