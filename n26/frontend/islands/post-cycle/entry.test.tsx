import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { mount } from "./entry";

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
            completedActions: [],
            selectedFor: [],
            hasAvailableAction: true,
            actions: [
                {
                    id: "evolve",
                    name: "Suit evolution",
                    key: "suit-key",
                },
                { id: "train", name: "Train", key: "mara-train-key" },
            ],
        },
        {
            id: "flint",
            name: "Flint",
            profile: "Gang fighter",
            completedActions: ["Crew drill"],
            selectedFor: [],
            hasAvailableAction: false,
            actions: [{ id: "train", name: "Train", key: "flint-train-key" }],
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

test("participation explains a spent action without blocking an exception", async () => {
    const user = userEvent.setup();
    const host = document.createElement("div");
    document.body.append(host);
    let unmount: (() => void) | undefined;
    act(() => {
        unmount = mount(host, {
            ...props,
            fighters: [
                {
                    ...props.fighters[0],
                    selectedFor: ["Crew drill"],
                    hasAvailableAction: false,
                },
                { ...props.fighters[1], hasAvailableAction: true },
            ],
            records: [
                {
                    id: "drill",
                    name: "Flint",
                    profile: "Gang fighter",
                    action: "Crew drill",
                    state: "Completed",
                    participation: ["Uses Mara’s action"],
                    outcome: "+2 XP",
                    actor: "Player",
                    href: "/result/",
                    inProgress: false,
                },
            ],
        });
    });
    try {
        expect(screen.getAllByRole("rowheader")[0].textContent).toContain(
            "Mara",
        );
        expect(screen.getByText("Action used for Crew drill")).toBeTruthy();
        expect(screen.getByText("Completed Crew drill")).toBeTruthy();
        await user.selectOptions(
            screen.getByLabelText("Action for Mara"),
            "train",
        );
        expect(
            screen.getByRole<HTMLButtonElement>("button", {
                name: "Start Train for Mara",
            }).disabled,
        ).toBe(false);
        await user.selectOptions(
            screen.getByLabelText("Fighter actions view"),
            "recorded",
        );
        expect(screen.getByText("Uses Mara’s action")).toBeTruthy();
        expect(screen.getByText("+2 XP")).toBeTruthy();
        expect(screen.getByText("Recorded by Player")).toBeTruthy();
        await user.selectOptions(
            screen.getByLabelText("Fighter actions view"),
            "todo",
        );
    } finally {
        act(() => unmount?.());
        host.remove();
    }
});

test("out-of-action fighters stay selectable after the active roster", () => {
    const host = document.createElement("div");
    document.body.append(host);
    let unmount: (() => void) | undefined;
    act(() => {
        unmount = mount(host, {
            ...props,
            fighters: [
                { ...props.fighters[0], outOfAction: "Critically Damaged" },
                props.fighters[1],
            ],
        });
    });
    try {
        expect(screen.getAllByRole("rowheader")[0].textContent).toContain(
            "Flint",
        );
        expect(screen.getByText("Out of action")).toBeTruthy();
        expect(screen.getByText("Critically Damaged")).toBeTruthy();
        expect(
            screen.getByLabelText<HTMLSelectElement>("Action for Mara")
                .disabled,
        ).toBe(false);
    } finally {
        act(() => unmount?.());
        host.remove();
    }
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
