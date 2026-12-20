import { captureSuccessToasts } from "../../test/toasts";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi, afterEach } from "vitest";
import { CounterAdjustment } from "../../ui/CounterAdjustment";

const props = { value: 5, recorded: 2, change: "", errors: [], maximum: 1000 };

describe("counter adjustment", () => {
    it("previews additions and removals without changing the input contract", async () => {
        const user = userEvent.setup();
        const view = render(
            <form>
                <CounterAdjustment {...props} />
            </form>,
        );
        const input = screen.getByRole("spinbutton", { name: "Change *" });
        await user.type(input, "4");
        expect(
            view.container.querySelector("[data-counter-preview]")?.textContent,
        ).toBe("9");
        expect(
            view.container.querySelector("[data-counter-delta]")?.textContent,
        ).toBe("+4");
        expect(
            new FormData(view.container.querySelector("form")!).get("change"),
        ).toBe("4");
        await user.clear(input);
        await user.type(input, "-1");
        expect(
            view.container.querySelector("[data-counter-preview]")?.textContent,
        ).toBe("4");
        expect(
            view.container.querySelector("[data-counter-delta]")?.textContent,
        ).toBe("-1");
    });
    it("keeps contributions when removal reaches the recorded floor", () => {
        const view = render(<CounterAdjustment {...props} change="-10" />);
        expect(
            view.container.querySelector("[data-counter-preview]")?.textContent,
        ).toBe("3");
        expect(
            view.container.querySelector("[data-counter-delta]")?.textContent,
        ).toBe("-2");
    });
    it("retains server errors and avoids previewing invalid amounts", () => {
        const view = render(
            <CounterAdjustment
                {...props}
                change="1001"
                errors={["Too much."]}
            />,
        );
        expect(screen.getByText("Too much.")).toBeTruthy();
        expect(
            view.container.querySelector("[data-counter-preview]")?.textContent,
        ).toBe("5");
        expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe(
            "1001",
        );
    });
});

it("shows the persistent income adjustment and submits a reset separately", () => {
    render(
        <form>
            <CounterAdjustment
                {...props}
                isIncome
                recorded={2005}
                value={2025}
            />
        </form>,
    );
    expect(
        screen.getByText("Contributions 20¢ · manual adjustment 2005¢"),
    ).toBeTruthy();
    const reset = screen.getByRole("button", {
        name: "Reset adjustment",
    }) as HTMLButtonElement;
    expect(reset.name).toBe("reset");
    expect(reset.type).toBe("submit");
    expect(reset.formNoValidate).toBe(true);
});

it("edits the income total and updates its adjustment underneath", async () => {
    const user = userEvent.setup();
    const view = render(
        <form>
            <CounterAdjustment {...props} isIncome value={25} recorded={5} />
        </form>,
    );
    const input = screen.getByRole("spinbutton", { name: "Income *" });
    expect((input as HTMLInputElement).value).toBe("25");
    expect(screen.queryByRole("spinbutton", { name: "Change *" })).toBeNull();
    await user.clear(input);
    expect(
        screen.getByText("Contributions 20¢ · manual adjustment —"),
    ).toBeTruthy();
    await user.type(input, "30");
    expect(
        screen.getByText("Contributions 20¢ · manual adjustment 10¢"),
    ).toBeTruthy();
    expect(
        new FormData(view.container.querySelector("form")!).get("value"),
    ).toBe("30");
    expect(
        new FormData(view.container.querySelector("form")!).has("change"),
    ).toBe(false);
    await user.clear(input);
    await user.type(input, "19");
    expect((input as HTMLInputElement).validity.rangeUnderflow).toBe(true);
    expect(
        screen.getByText("Contributions 20¢ · manual adjustment —"),
    ).toBeTruthy();
});

it.each([
    ["32", "—"],
    ["33", "3¢"],
    ["35.0", "5¢"],
    ["35.5", "—"],
    ["4e1", "—"],
    ["2147483677", "2147483647¢"],
    ["2147483678", "—"],
])(
    "previews only a valid manual adjustment for income %s",
    (value, preview) => {
        render(
            <CounterAdjustment
                {...props}
                isIncome
                value={33}
                recorded={1}
                minimum={3}
            />,
        );
        const input = screen.getByRole<HTMLInputElement>("spinbutton");
        fireEvent.change(input, { target: { value } });
        expect(input.value).toBe(value);
        expect(input.min).toBe("33");
        expect(input.max).toBe("2147483677");
        expect(
            screen.getByText(
                `Contributions 30¢ · manual adjustment ${preview}`,
            ),
        ).toBeTruthy();
    },
);

it("retains the entered income total and server errors", () => {
    render(
        <CounterAdjustment
            {...props}
            isIncome
            inputValue="19"
            errors={["Income must be at least 20¢ from held assets."]}
        />,
    );
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe(
        "19",
    );
    expect(
        screen.getByText("Income must be at least 20¢ from held assets."),
    ).toBeTruthy();
    expect(
        screen.getByText("Contributions 3¢ · manual adjustment —"),
    ).toBeTruthy();
    const input = screen.getByRole("spinbutton");
    fireEvent.change(input, { target: { value: "22" } });
    expect(input.hasAttribute("aria-invalid")).toBe(false);
    expect(
        screen.getByText("Contributions 3¢ · manual adjustment 19¢"),
    ).toBeTruthy();
});

it("previews the authored minimum and preserves standing contributions", () => {
    const view = render(
        <CounterAdjustment
            {...props}
            value={4}
            recorded={1}
            minimum={1}
            change="-1"
        />,
    );
    expect(
        view.container.querySelector("[data-counter-preview]")?.textContent,
    ).toBe("4");
    expect(
        view.container.querySelector("[data-counter-delta]")?.textContent,
    ).toBe("+0");
});

it("keeps a legacy below-minimum balance preview consistent with its displayed floor", () => {
    const view = render(
        <CounterAdjustment
            {...props}
            value={4}
            recorded={0}
            minimum={1}
            change="-1"
        />,
    );
    expect(
        view.container.querySelector("[data-counter-preview]")?.textContent,
    ).toBe("4");
    expect(
        view.container.querySelector("[data-counter-delta]")?.textContent,
    ).toBe("+0");
});

const page = {
    requestKey: "key",
    recoveryKey: "tally",
    title: "Edit Meat",
    action: "/n26/counters/meat/tally/",
    csrfToken: "csrf",
    submitLabel: "Save",
    cancelUrl: "/n26/gangs/rust/",
    back: "/n26/gangs/rust/",
    breadcrumbs: [
        { label: "Rust Kings", href: "/n26/gangs/rust/" },
        { label: "Edit Meat" },
    ],
};

it("uses the native minimum in the standalone dialog only when nothing can be removed", () => {
    const view = render(
        <CounterAdjustment {...props} recorded={0} change="-1" />,
    );
    const field = screen.getByRole<HTMLInputElement>("spinbutton");
    expect(field.validity.rangeUnderflow).toBe(true);
    expect(field.min).toBe("1");
    view.rerender(
        <CounterAdjustment {...props} recorded={0} minimum={1} change="-1" />,
    );
    expect(field.validity.rangeUnderflow).toBe(false);
    expect(field.min).toBe("-1000");
});

it.each(["", "0", "1.5", "1001", "1e2"])(
    "does not claim a new value for %j",
    (change) => {
        render(<CounterAdjustment {...props} change={change} />);
        expect(screen.getByText("5")).toBeTruthy();
        expect(screen.getByText("Current total")).toBeTruthy();
        expect(screen.getByText("2 recorded")).toBeTruthy();
        expect(screen.getByText("3 from contributions")).toBeTruthy();
    },
);

it("leaves a refused change out of the total until the player edits it", async () => {
    const user = userEvent.setup();
    render(
        <CounterAdjustment
            {...props}
            change="-2"
            errors={["No points can be removed."]}
        />,
    );
    const field = screen.getByRole("spinbutton");
    expect(screen.getByText("No points can be removed.")).toBeTruthy();
    expect(screen.getByText("Current total")).toBeTruthy();
    expect(screen.getByText("5")).toBeTruthy();
    expect(field).toHaveProperty("value", "-2");
    await user.clear(field);
    await user.type(field, "1");
    expect(screen.queryByText("No points can be removed.")).toBeNull();
    expect(screen.getByText("New total")).toBeTruthy();
    expect(screen.getByText("6")).toBeTruthy();
});

it("explains when a raised minimum absorbs an addition", () => {
    render(
        <CounterAdjustment
            {...props}
            value={4}
            recorded={0}
            minimum={1}
            change="1"
        />,
    );
    expect(screen.getByText("4")).toBeTruthy();
    expect(screen.getByText("+0")).toBeTruthy();
    expect(screen.getByText("The minimum total is 4.")).toBeTruthy();
});

it("shows only the points that can be removed from the value", () => {
    render(<CounterAdjustment {...props} page={page} change="-10" />);
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByRole("status").contains(screen.getByText("-2"))).toBe(
        true,
    );
    expect(screen.getByText("The minimum total is 3.")).toBeTruthy();
    expect(screen.getByText("3 from contributions")).toBeTruthy();
    expect(screen.getByText("0 recorded")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Save" })).toHaveProperty(
        "disabled",
        false,
    );
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "-10");
});

it("explains a zero recorded balance before submitting a reduction", async () => {
    const send = vi.fn().mockReturnValue(new Promise(() => {}));
    vi.stubGlobal("fetch", send);
    const user = userEvent.setup();
    render(<CounterAdjustment {...props} value={3} recorded={0} page={page} />);
    const field = screen.getByRole("spinbutton");
    const save = screen.getByRole("button", { name: "Save" });
    expect(
        screen.getByText("Enter a positive amount to increase the total."),
    ).toBeTruthy();
    await user.type(field, "-1{Enter}");
    expect(send).not.toHaveBeenCalled();
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByText("0 recorded")).toBeTruthy();
    expect(
        screen.getByText("The recorded value is 0. Enter a positive amount."),
    ).toBeTruthy();
    expect(save).toHaveProperty("disabled", true);
    await user.clear(field);
    await user.type(field, "2{Enter}");
    expect(screen.getByText("5")).toBeTruthy();
    expect(send).toHaveBeenCalledTimes(1);
    expect(send.mock.calls[0][1].body.get("change")).toBe("2");
});

it.each([
    ["-2", 3, 0, "-2"],
    ["2", 7, 4, "+2"],
])(
    "retries %s from its submitted reading after a lost reply and reload",
    async (change, value, recorded, delta) => {
        const user = userEvent.setup();
        const send = vi
            .fn()
            .mockRejectedValueOnce(new Error("Lost response"))
            .mockImplementationOnce(async (_, options) =>
                Response.json({
                    requestKey: options.body.get("request_key"),
                    value,
                    recorded,
                    notice: "Meat updated.",
                }),
            );
        vi.stubGlobal("fetch", send);
        const first = render(<CounterAdjustment {...props} page={page} />);
        await user.type(screen.getByRole("spinbutton"), change + "{Enter}");
        await screen.findByRole("button", { name: "Retry save" });
        first.unmount();

        render(
            <CounterAdjustment
                {...props}
                page={{ ...page, requestKey: "fresh" }}
                value={value}
                recorded={recorded}
            />,
        );
        expect(screen.getByRole("spinbutton")).toHaveProperty("value", change);
        expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
        expect(screen.getByText(String(value))).toBeTruthy();
        expect(screen.getByText(delta)).toBeTruthy();
        await user.click(screen.getByRole("button", { name: "Retry save" }));
        await screen.findByRole("link", { name: "Done" });
        expect(send).toHaveBeenCalledTimes(2);
        expect(send.mock.calls[1][1].body.toString()).toBe(
            send.mock.calls[0][1].body.toString(),
        );
        expect(screen.getByRole("spinbutton")).toHaveProperty("value", "");
        expect(screen.getByText(String(value))).toBeTruthy();
    },
);

it("posts an amount from the counter page with the same fields as the dialog", async () => {
    const user = userEvent.setup();
    const view = render(<CounterAdjustment {...props} page={page} />);
    const input = screen.getByRole("spinbutton", { name: "Change *" });
    await user.type(input, "4");
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(page.action);
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(data.get("adjust")).toBe("1");
    expect(data.get("back")).toBe(page.back);
    expect(data.get("change")).toBe("4");
    expect(
        view.container.querySelector("[data-counter-preview]")?.textContent,
    ).toBe("9");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(page.cancelUrl);
    expect(
        screen.getByRole("link", { name: "Rust Kings" }).getAttribute("href"),
    ).toBe("/n26/gangs/rust/");
    expect(screen.getByRole("heading", { name: "Edit Meat" })).toBeTruthy();
});

it("posts an income total and a reset from the counter page", () => {
    const view = render(
        <CounterAdjustment
            {...props}
            page={{ ...page, title: "Edit Income" }}
            isIncome
            value={25}
            recorded={5}
        />,
    );
    const form = view.container.querySelector("form")!;
    const data = new FormData(form);
    expect(data.get("value")).toBe("25");
    expect(data.has("change")).toBe(false);
    expect(data.get("adjust")).toBe("1");
    const reset = screen.getByRole("button", {
        name: "Reset adjustment",
    }) as HTMLButtonElement;
    expect(reset.form).toBe(form);
    expect(reset.name).toBe("reset");
    expect(screen.queryByRole("spinbutton", { name: "Change *" })).toBeNull();
});

it("Enter saves income in the gang sheet form without requesting a reset", async () => {
    const user = userEvent.setup();
    const submit = vi.fn();
    render(
        <form
            onSubmit={(event) => {
                event.preventDefault();
                const { submitter } = event.nativeEvent as SubmitEvent;
                submit(
                    submitter,
                    Object.fromEntries(new FormData(event.currentTarget)),
                );
            }}
        >
            <CounterAdjustment {...props} isIncome value={25} recorded={5} />
            <button type="submit">Save</button>
        </form>,
    );
    const input = screen.getByRole("spinbutton");
    const save = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    });
    const clicked = vi.fn();
    save.addEventListener("click", clicked);
    save.disabled = true;
    await user.clear(input);
    await user.type(input, "30{Enter}");
    expect(submit).not.toHaveBeenCalled();
    save.disabled = false;
    const other = document.createElement("button");
    other.type = "submit";
    save.after(other);
    await user.keyboard("{Enter}");
    expect(submit).not.toHaveBeenCalled();
    other.remove();

    await user.keyboard("{Enter}");
    expect(clicked).toHaveBeenCalledOnce();
    expect(submit).toHaveBeenCalledExactlyOnceWith(save, { value: "30" });

    save.remove();
    await user.keyboard("{Enter}");
    expect(submit).toHaveBeenCalledTimes(1);
    await user.tab();
    const reset = screen.getByRole("button", { name: "Reset adjustment" });
    expect(document.activeElement).toBe(reset);
    expect(reset.getAttribute("name")).toBe("reset");
    expect(reset.getAttribute("value")).toBe("1");
    await user.keyboard("{Enter}");
    expect(submit).toHaveBeenLastCalledWith(reset, { value: "30" });
});

it.each([0, 5])(
    "Enter saves the income total when the adjustment is %i",
    async (recorded) => {
        const user = userEvent.setup();
        const send = vi.fn().mockReturnValue(new Promise(() => {}));
        vi.stubGlobal("fetch", send);
        render(
            <CounterAdjustment
                {...props}
                page={{ ...page, title: "Edit Income" }}
                isIncome
                value={20 + recorded}
                recorded={recorded}
            />,
        );
        const input = screen.getByRole("spinbutton");
        const save = screen.getByRole("button", { name: "Save" });
        const clicked = vi.fn();
        save.addEventListener("click", clicked);
        await user.clear(input);
        await user.type(input, "30{Enter}");
        expect(clicked).toHaveBeenCalledOnce();
        expect(send).toHaveBeenCalledTimes(1);
        const body = send.mock.calls[0][1].body;
        expect(body.get("value")).toBe("30");
        expect(body.has("reset")).toBe(false);
        expect(save.getAttribute("aria-busy")).toBe("true");
    },
);

it("shows the pending state on Reset adjustment and still posts reset", async () => {
    const user = userEvent.setup();
    const send = vi.fn().mockReturnValue(new Promise(() => {}));
    vi.stubGlobal("fetch", send);
    render(
        <CounterAdjustment
            {...props}
            page={{ ...page, title: "Edit Income" }}
            isIncome
            value={25}
            recorded={5}
        />,
    );
    const reset = screen.getByRole<HTMLButtonElement>("button", {
        name: "Reset adjustment",
    });
    const save = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    });
    await user.click(reset);
    expect(send.mock.calls[0][1].body.get("reset")).toBe("1");
    expect(reset.name).toBe("reset");
    expect(reset.value).toBe("1");
    expect(reset.getAttribute("aria-busy")).toBe("true");
    expect(reset.disabled).toBe(true);
    expect(save.disabled).toBe(true);
    expect(save.getAttribute("aria-busy")).toBeNull();
});

it("a lost reset freezes the input and Retry save retains the reset intent", async () => {
    const user = userEvent.setup();
    const send = vi
        .fn()
        .mockRejectedValueOnce(new Error("Lost response"))
        .mockReturnValue(new Promise(() => {}));
    vi.stubGlobal("fetch", send);
    render(
        <CounterAdjustment
            {...props}
            page={page}
            isIncome
            value={25}
            recorded={5}
        />,
    );
    const reset = screen.getByRole("button", { name: "Reset adjustment" });
    await user.click(reset);
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
    await user.click(reset);
    expect(send).toHaveBeenCalledTimes(1);
    await user.click(retry);
    expect(send).toHaveBeenCalledTimes(2);
    expect(send.mock.calls[1][1].body.toString()).toBe(
        send.mock.calls[0][1].body.toString(),
    );
});

it("keeps the counter page submit control busy after the form is sent", () => {
    render(<CounterAdjustment {...props} page={page} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Save",
    }).form!;
    fireEvent.submit(form);
    expect(form.getAttribute("aria-busy")).toBe("true");
    expect(
        screen.getByRole<HTMLButtonElement>("button", { name: "Save" })
            .disabled,
    ).toBe(true);
});

it("includes the recorded minimum when editing an income total", () => {
    render(
        <CounterAdjustment
            {...props}
            isIncome
            value={33}
            recorded={3}
            minimum={3}
        />,
    );
    const input = screen.getByRole("spinbutton", {
        name: "Income *",
    }) as HTMLInputElement;
    expect(input.min).toBe("33");
    expect(
        (
            screen.getByRole("button", {
                name: "Reset adjustment",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(true);
});

afterEach(() => {
    sessionStorage.clear();
    vi.unstubAllGlobals();
});
it("saves twice with new keys and clears the confirmed change", async () => {
    const toasts = captureSuccessToasts();
    const send = vi.fn().mockImplementation(async (_, options) =>
        Response.json({
            requestKey: options.body.get("request_key"),
            value: 5 + send.mock.calls.length * 5,
            recorded: 2 + send.mock.calls.length * 5,
            notice: "Meat changed to " + (5 + send.mock.calls.length * 5) + ".",
        }),
    );
    vi.stubGlobal("fetch", send);
    render(<CounterAdjustment {...props} page={page} />);
    for (const total of [10, 15]) {
        fireEvent.change(screen.getByRole("spinbutton"), {
            target: { value: "5" },
        });
        fireEvent.click(screen.getByRole("button", { name: "Save" }));
        await waitFor(() =>
            expect(toasts.at(-1)).toBe("Meat changed to " + total + "."),
        );
        expect(screen.getByRole("link", { name: "Done" })).toBeTruthy();
        expect(screen.getByRole("spinbutton")).toHaveProperty("value", "");
    }
    expect(toasts).toEqual(["Meat changed to 10.", "Meat changed to 15."]);
    expect(send.mock.calls[0][1].body.get("request_key")).not.toBe(
        send.mock.calls[1][1].body.get("request_key"),
    );
});

it("includes the counter minimum when reviewing changed income", async () => {
    vi.stubGlobal("fetch", async () =>
        Response.json(
            {
                current: { value: 33, recorded: 1 },
                errors: { __all__: ["Income changed."] },
            },
            { status: 409 },
        ),
    );
    render(
        <CounterAdjustment
            {...props}
            page={{ ...page, title: "Edit Income" }}
            isIncome
            value={25}
            recorded={5}
            minimum={3}
        />,
    );
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(
        await screen.findByText(
            "Current income 33¢ · contributions 30¢ · manual adjustment 3¢",
        ),
    ).toBeTruthy();
    expect(
        screen.getByText("Contributions 20¢ · manual adjustment —"),
    ).toBeTruthy();
    expect(screen.getByRole("spinbutton")).toHaveProperty("value", "25");
});
