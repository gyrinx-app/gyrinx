import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { FormEvent } from "react";
import { beforeEach, expect, it, vi } from "vitest";
import { CounterEditor, EquipmentEditor, RatingEditor } from "./CardDialogs";

beforeEach(() => {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});

function submission() {
    const posted = vi.fn();
    return {
        posted,
        state: {
            pending: "",
            blocked: false,
            errors: {},
            onDismiss: vi.fn(),
            onSave(event: FormEvent<HTMLFormElement>) {
                event.preventDefault();
                const submitter = (event.nativeEvent as SubmitEvent).submitter;
                posted(
                    Object.fromEntries(
                        new FormData(event.currentTarget, submitter),
                    ),
                );
            },
        },
    };
}

it.each([false, true])(
    "Enter saves the entered rating when hasOverride is %s",
    async (hasOverride) => {
        const { posted, state } = submission();
        const user = userEvent.setup();
        render(
            <RatingEditor
                {...state}
                data={{
                    actionUrl: "/rating/",
                    value: "100",
                    defaultRating: 100,
                    description: "",
                    errors: [],
                    formErrors: [],
                    hasOverride,
                }}
            />,
        );
        const input = screen.getByRole("spinbutton", {
            name: "Base rating (¢)",
        });
        await user.clear(input);
        await user.type(input, "150{Enter}");
        expect(posted).toHaveBeenCalledExactlyOnceWith({ rating: "150" });

        if (hasOverride) {
            await user.click(
                screen.getByRole("button", { name: "Remove override" }),
            );
            expect(posted).toHaveBeenLastCalledWith({
                act: "remove-override",
                rating: "150",
            });
        }
    },
);

it("uses the selected model as the default equipment destination", async () => {
    const { posted, state } = submission();
    const user = userEvent.setup();
    render(
        <EquipmentEditor
            {...state}
            data={{
                kind: "reassign",
                assignment: "armor",
                name: "Armour",
                title: "Move armour",
                lead: "",
                submit_label: "Move",
                submit_variant: "success",
                choices: [],
                pricePreview: null,
                models: [
                    { key: "one", name: "Mara" },
                    { key: "two", name: "Ava" },
                ],
            }}
        />,
    );
    await user.selectOptions(
        screen.getByRole("combobox", { name: "To" }),
        "two",
    );
    const move = screen.getByRole<HTMLButtonElement>("button", {
        name: "Move",
    });
    // The first submit button is the browser’s default for implicit submission.
    expect(move.form!.querySelector('button[type="submit"]')).toBe(move);
    move.focus();
    await user.keyboard("{Enter}");
    expect(posted).toHaveBeenCalledExactlyOnceWith({
        to: "model",
        miniature: "two",
    });

    await user.click(screen.getByRole("button", { name: "To the stash" }));
    expect(posted).toHaveBeenLastCalledWith({ to: "stash", miniature: "two" });
});

it("explains why a counter with contributions cannot be reduced below its zero recorded value", async () => {
    const { posted, state } = submission();
    const user = userEvent.setup();
    render(
        <CounterEditor
            {...state}
            data={{
                assignment: "kills",
                name: "Kills",
                value: 4,
                recorded: 0,
                minimum: 0,
                maximum: 1000,
            }}
        />,
    );
    const input = screen.getByRole("spinbutton", { name: "Change *" });
    const save = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    });
    await user.type(input, "-1{Enter}");
    expect(
        screen.getByText(
            "This counter is already 0. Enter a positive amount to increase it.",
        ),
    ).toBeDefined();
    expect(screen.getByRole("status").textContent).toBe("4");
    expect(screen.getByText("—")).toBeDefined();
    expect(save.disabled).toBe(true);
    expect(posted).not.toHaveBeenCalled();

    await user.clear(input);
    await user.type(input, "2{Enter}");
    expect(posted).toHaveBeenCalledExactlyOnceWith({ change: "2" });
});

it("still submits a reduction from a positive recorded value when the minimum clamps it", async () => {
    const { posted, state } = submission();
    const user = userEvent.setup();
    render(
        <CounterEditor
            {...state}
            data={{
                assignment: "kills",
                name: "Kills",
                value: 7,
                recorded: 3,
                minimum: 0,
                maximum: 1000,
            }}
        />,
    );
    const input = screen.getByRole("spinbutton", { name: "Change *" });
    await user.type(input, "-5");
    expect(screen.getByRole("status").textContent).toBe("4");
    expect(screen.getByText("-3")).toBeDefined();
    await user.keyboard("{Enter}");
    expect(posted).toHaveBeenCalledExactlyOnceWith({ change: "-5" });
});

it("keeps the preview at its minimum when the recorded balance was lower", async () => {
    const { posted, state } = submission();
    render(
        <CounterEditor
            {...state}
            data={{
                assignment: "kills",
                name: "Kills",
                value: 4,
                recorded: 0,
                minimum: 1,
                maximum: 1000,
            }}
        />,
    );
    const user = userEvent.setup();
    await user.type(screen.getByRole("spinbutton", { name: "Change *" }), "-1");
    expect(screen.getByText("4")).toBeTruthy();
    expect(screen.getByText("+0")).toBeTruthy();
    await user.keyboard("{Enter}");
    expect(posted).toHaveBeenCalledExactlyOnceWith({ change: "-1" });
});
