import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { mount } from "./entry";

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
        unmount = mount(host, {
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
                    completedCount: 0,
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
                    completedCount: 1,
                    actions: [
                        { id: "train", name: "Train", key: "flint-train-key" },
                    ],
                },
            ],
            records: [],
            otherDrafts: [],
            paid: true,
            collector: "",
            unlimited: false,
            quote: "",
            csrf: "token",
            income: { amount: 0, sources: [] },
        });
    });

    try {
        const choice = screen.getByRole<HTMLSelectElement>("combobox", {
            name: "Action for Mara",
        });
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
