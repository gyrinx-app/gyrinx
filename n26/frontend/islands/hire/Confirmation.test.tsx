import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { Confirmation } from "./Confirmation";
import type { HireProps } from "./types";

const props: HireProps = {
    scope: "gang",
    scopeLabel: "Gang list",
    scopeTabs: [],
    section: "Fighters",
    listingHref: "/hire/",
    priceFloor: 60,
    priceCeiling: 60,
    categories: [],
    categoryOptions: [],
    sections: [],
    gangName: "Ashen Choir",
    gangHref: "/gang/",
    owner: { name: "Keeper" },
    figures: {
        items: [],
        roster: { count: 0, rating: 0, groups: [], models: [] },
    },
    values: {
        list: "gang",
        section: "Fighters",
        profile: "ganger-offer",
        selection: '["sword"]',
        name: "",
        paid: "",
        rate: "paid",
        request_key: "original-key",
        profile_name: "Ganger",
        choice_names: '["Sword"]',
        quoted: "85",
        review: "current-offer",
    },
    errors: {},
    confirmation: true,
    notice: "",
    messages: [],
    csrfToken: "fresh-csrf",
    action: "/hire/",
    commandHref: "/hire/command/",
    recoveryKey: "hire:owner:gang",
    back: "/hire/",
    signInHref: "/sign-in/?next=/hire/",
};
beforeEach(() => {
    sessionStorage.clear();
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
        this.querySelector<HTMLInputElement>(
            'input:not([type="hidden"])',
        )?.focus();
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});
afterEach(() => vi.unstubAllGlobals());
function response(data: unknown, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

test("posts stable options, explicit zero and an unchecked rating choice", async () => {
    const fetcher = vi
        .fn()
        .mockResolvedValue(
            response({ nextUrl: "/arrivals/", requestKey: "original-key" }),
        );
    vi.stubGlobal("fetch", fetcher);
    const navigate = vi.fn();
    render(
        <Confirmation {...props} onFigures={vi.fn()} onNavigate={navigate} />,
    );
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Vex");
    await userEvent.type(screen.getByRole("textbox", { name: "Price" }), "0");
    await userEvent.click(
        screen.getByRole("checkbox", {
            name: "Use price paid for rating",
        }),
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    const body = fetcher.mock.calls[0][1].body as URLSearchParams;
    expect(Object.fromEntries(body)).toMatchObject({
        profile: "ganger-offer",
        selection: '["sword"]',
        paid: "0",
        rate: "",
        name: "Vex",
        request_key: "original-key",
        csrfmiddlewaretoken: "fresh-csrf",
    });
    expect(navigate).toHaveBeenCalledWith("/arrivals/");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("shows authoritative figures and focuses errors without clearing the draft", async () => {
    const figures = {
        ...props.figures,
        items: [
            {
                short: "Cr",
                label: "Credits",
                value: "40¢",
                absent: "",
                href: "",
            },
        ],
    };
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                response(
                    { errors: { name: ["Choose a shorter name."] }, figures },
                    422,
                ),
            ),
    );
    const onFigures = vi.fn();
    render(<Confirmation {...props} onFigures={onFigures} />);
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Vex");
    await userEvent.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    await screen.findByText("Choose a shorter name.");
    expect(onFigures).toHaveBeenCalledWith(figures);
    expect(screen.getByRole("alert", { name: "Form issues" })).toBe(
        document.activeElement,
    );
    expect(
        (screen.getByRole("textbox", { name: "Name" }) as HTMLInputElement)
            .value,
    ).toBe("Vex");
});

test("a lost response freezes input, blocks dismissal and retries the exact command", async () => {
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(
            response({ nextUrl: "/hire/", requestKey: "original-key" }),
        );
    vi.stubGlobal("fetch", fetcher);
    const navigate = vi.fn();
    render(
        <Confirmation {...props} onFigures={vi.fn()} onNavigate={navigate} />,
    );
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Vex");
    await userEvent.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    const warning = await screen.findByText(/The save may have completed/);
    const summary = screen.getByRole("alert", { name: "Hire errors" });
    expect(summary.contains(warning)).toBe(true);
    expect(summary.textContent).not.toContain("Check the highlighted fields.");
    expect(
        (
            screen
                .getByRole("textbox", { name: "Name" })
                .closest("fieldset") as HTMLFieldSetElement
        ).disabled,
    ).toBe(true);
    fireEvent.keyDown(document, { key: "Escape" });
    expect(navigate).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Retry hire" }));
    expect(fetcher.mock.calls[1][1].body.toString()).toBe(
        fetcher.mock.calls[0][1].body.toString(),
    );
    expect(navigate).toHaveBeenCalledWith("/hire/");
});

test("a rejected draft after sign-in can only replace its own selection", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(response({ error: "Sign in again." }, 401)),
    );
    const navigate = vi.fn();
    const user = userEvent.setup();
    const draft = render(
        <Confirmation {...props} onFigures={vi.fn()} onNavigate={navigate} />,
    );
    await user.type(screen.getByRole("textbox", { name: "Name" }), "Vex");
    await user.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    await user.click(
        await screen.findByRole("button", { name: "Sign in again" }),
    );
    expect(navigate).toHaveBeenCalledWith(props.signInHref);
    draft.unmount();
    const alternative = render(
        <Confirmation
            {...props}
            values={{
                ...props.values,
                selection: '["knife"]',
                choice_names: '["Knife"]',
            }}
            onFigures={vi.fn()}
        />,
    );
    expect(
        (screen.getByRole("textbox", { name: "Name" }) as HTMLInputElement)
            .value,
    ).toBe("");
    alternative.unmount();
    render(<Confirmation {...props} onFigures={vi.fn()} />);
    expect(
        (screen.getByRole("textbox", { name: "Name" }) as HTMLInputElement)
            .value,
    ).toBe("Vex");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("reload recovers an unknown hire even when the current catalogue has no dialog", async () => {
    sessionStorage.setItem(
        props.recoveryKey,
        new URLSearchParams(props.values).toString(),
    );
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(response({ nextUrl: "/hire/" })),
    );
    render(
        <Confirmation
            {...props}
            confirmation={false}
            values={{ ...props.values, profile: "", profile_name: "" }}
            onFigures={vi.fn()}
            onNavigate={vi.fn()}
        />,
    );
    expect(
        screen.getByRole("dialog", { name: "Confirm earlier hire: Ganger" }),
    ).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Retry hire" }));
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey)).toBeNull(),
    );
});

test("malformed success data cannot release an unresolved command", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValue(
                response({ nextUrl: "https://elsewhere.example/" }),
            ),
    );
    const navigate = vi.fn();
    render(
        <Confirmation {...props} onFigures={vi.fn()} onNavigate={navigate} />,
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    await screen.findByRole("button", { name: "Retry hire" });
    expect(navigate).not.toHaveBeenCalled();
    expect(sessionStorage.getItem(props.recoveryKey)).not.toBeNull();
});

test("opens the confirmation with name focus, rating help and a working Escape destination", () => {
    const navigate = vi.fn();
    render(
        <Confirmation
            {...props}
            values={{ ...props.values, paid: "85" }}
            onFigures={vi.fn()}
            onNavigate={navigate}
        />,
    );
    expect(document.activeElement).toBe(
        screen.getByRole("textbox", { name: "Name" }),
    );
    expect(
        (screen.getByRole("textbox", { name: "Price" }) as HTMLInputElement)
            .placeholder,
    ).toBe("85");
    const rating = screen.getByRole("checkbox", {
        name: "Use price paid for rating",
    });
    expect(
        document.getElementById(rating.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toContain("Rating 85¢. It changes with the price.");
    fireEvent(
        screen.getByRole("dialog"),
        new Event("cancel", { cancelable: true }),
    );
    expect(navigate).toHaveBeenCalledWith(props.back);
});

test("keeps the equip destination on retry and follows the required choices", async () => {
    const fetcher = vi
        .fn()
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(
            response({
                requestKey: "original-key",
                nextUrl: "/next/?next=%2Fequip%2F",
            }),
        );
    vi.stubGlobal("fetch", fetcher);
    const navigate = vi.fn();
    const user = userEvent.setup();
    const { unmount } = render(
        <Confirmation {...props} onFigures={vi.fn()} onNavigate={navigate} />,
    );
    await user.click(screen.getByRole("button", { name: "Hire & equip" }));
    await screen.findByRole("button", { name: "Retry hire" });
    expect(navigate).not.toHaveBeenCalled();
    unmount();
    render(
        <Confirmation
            {...props}
            confirmation={false}
            onFigures={vi.fn()}
            onNavigate={navigate}
        />,
    );
    await user.click(screen.getByRole("button", { name: "Retry hire" }));
    const first = fetcher.mock.calls[0][1].body;
    expect(first.get("after")).toBe("equip");
    expect(fetcher.mock.calls[1][1].body.toString()).toBe(first.toString());
    expect(navigate).toHaveBeenCalledWith("/next/?next=%2Fequip%2F");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("explains the rating choice and reports payment errors at both controls", async () => {
    const fetcher = vi.fn().mockResolvedValue(
        response(
            {
                errors: { paid: ["The gang needs 5¢ more."] },
                figures: props.figures,
            },
            422,
        ),
    );
    vi.stubGlobal("fetch", fetcher);
    const user = userEvent.setup();
    render(<Confirmation {...props} onFigures={vi.fn()} />);
    const price = screen.getByRole("textbox", { name: "Price" });
    await user.type(price, "65");
    expect(screen.getByText(/Rating 65¢/)).toBeTruthy();
    await user.click(screen.getByRole("checkbox"));
    expect(screen.getByText(/Rating 85¢/)).toBeTruthy();
    await user.click(
        screen.getByRole("button", { name: "Hire & add another" }),
    );
    await screen.findByText("The gang needs 5¢ more.");
    expect(price.getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBe(
        document.activeElement,
    );
    await user.clear(price);
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
    expect(screen.queryByText("The gang needs 5¢ more.")).toBeNull();
});

test.each(["-1", "100001", "9999999999999", "1.5", "1e2"])(
    "keeps an invalid price of %s editable without quoting a rating or adjustment",
    (paid) => {
        render(<Confirmation {...props} onFigures={vi.fn()} />);
        const price = screen.getByRole("textbox", { name: "Price" });
        fireEvent.change(price, { target: { value: paid } });
        expect((price as HTMLInputElement).value).toBe(paid);
        expect(screen.queryByText(/^Rating /)).toBeNull();
        expect(screen.queryByText(/^\([+−]\d+¢\)$/)).toBeNull();
        expect(price.getAttribute("aria-invalid")).toBe("true");
        expect(
            screen.getByRole("textbox", {
                name: "Price",
                description: "Enter a whole number from 0 to 100,000.",
            }),
        ).toBe(price);
        fireEvent.click(screen.getByRole("checkbox"));
        expect(screen.getByText("Rating 85¢, whatever you pay.")).toBeTruthy();
        expect(price.getAttribute("aria-invalid")).toBe("true");
    },
);

test("previews corrections from a negative quote through the maximum payment", () => {
    render(
        <Confirmation
            {...props}
            values={{ ...props.values, quoted: "-10" }}
            onFigures={vi.fn()}
        />,
    );
    const price = screen.getByRole("textbox", { name: "Price" });
    const enter = (value: string) =>
        fireEvent.change(price, { target: { value } });
    const actions = ["Hire & add another", "Hire & equip"].map((name) =>
        screen.getByRole("button", { name }),
    );
    enter("-11");
    for (const button of actions)
        expect(button.hasAttribute("disabled")).toBe(true);
    expect(
        screen.getByText("Enter a whole number from -10 to 100,000."),
    ).toBeTruthy();
    enter(" -10 ");
    for (const button of actions)
        expect(button.hasAttribute("disabled")).toBe(false);
    expect(price.hasAttribute("aria-invalid")).toBe(false);
    expect(screen.getByText(/Rating -10¢/)).toBeTruthy();
    enter("0");
    expect(screen.getByText(/Rating 0¢/)).toBeTruthy();
    expect(screen.getByText("(+10¢)")).toBeTruthy();
    enter("000000100000");
    expect((price as HTMLInputElement).value).toBe("000000100000");
    expect(screen.getByText(/Rating 100000¢/)).toBeTruthy();
    expect(screen.getByText("(+100010¢)")).toBeTruthy();
    enter("");
    expect(screen.getByText(/Rating -10¢/)).toBeTruthy();
    expect(screen.queryByText("(+100010¢)")).toBeNull();
});
