import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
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
    await user.click(screen.getByRole("button", { name: "Never mind" }));
    expect(screen.queryByRole("combobox")).toBeNull();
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
