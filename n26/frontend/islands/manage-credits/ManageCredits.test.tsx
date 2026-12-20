import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { ManageCredits, type ManageCreditsProps } from "./ManageCredits";

const props: ManageCreditsProps = {
    gangName: "Ashen Choir",
    balance: 100,
    gangHref: "/gang/",
    owner: { name: "player", href: "/player/" },
    historyHref: "/history/",
    directions: [
        {
            value: "add",
            label: "Add credits",
            description: "Scenario rewards.",
        },
        {
            value: "remove",
            label: "Remove credits",
            description: "Spending outside the app.",
        },
    ],
    values: {
        direction: "add",
        amount: "",
        note: "",
        request_key: "46ebdbaa-4618-45b6-8d27-e25ca7c2b200",
    },
    errors: {},
    noteHelp: "Optional. Shown in the gang's history.",
    back: "/gang/?sort=-wealth&group=#gangs",
    action: "/credits/",
    commandHref: "/credits/change/",
    csrfToken: "csrf",
    recoveryKey: "credits:player:gang",
};
const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});
afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
});

test("Tab from Note reaches Cancel and then Save, and Enter still saves", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: props.back }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    const user = userEvent.setup();
    render(<ManageCredits {...props} onNavigate={navigate} />);

    const amount = screen.getByRole("spinbutton", { name: "Credits *" });
    const cancel = screen.getByRole("link", { name: "Cancel" });
    await user.type(amount, "25");
    await user.click(screen.getByRole("textbox", { name: "Note" }));
    await user.tab();
    expect(document.activeElement).toBe(cancel);
    expect(cancel.getAttribute("href")).toBe(props.back);
    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Save" }),
    );

    await user.click(amount);
    await user.keyboard("{Enter}");
    await waitFor(() => expect(navigate).toHaveBeenCalledWith(props.back));
    expect(fetch).toHaveBeenCalledOnce();
    expect(fetch.mock.calls[0][1].body.get("amount")).toBe("25");
});

test("previews the balance for a valid amount and either direction", async () => {
    const user = userEvent.setup();
    render(<ManageCredits {...props} />);
    const amount = screen.getByRole("spinbutton", { name: "Credits *" });
    expect(screen.queryByText(/after saving/)).toBeNull();
    await user.type(amount, "25");
    expect(screen.getByText("125¢ after saving")).toBeTruthy();
    await user.click(screen.getByRole("radio", { name: /Remove credits/ }));
    expect(screen.getByText("75¢ after saving")).toBeTruthy();
    await user.clear(amount);
    await user.type(amount, "100");
    expect(screen.getByText("0¢ after saving")).toBeTruthy();
    await user.type(amount, "1");
    expect(screen.queryByText(/after saving/)).toBeNull();
    expect(screen.getByText("Only 100¢ available")).toBeTruthy();
    await user.clear(amount);
    expect(screen.queryByText(/available/)).toBeNull();
    for (const value of ["0", "1.5", "1000001"]) {
        await user.type(amount, value);
        expect(screen.queryByText(/after saving|available/)).toBeNull();
        await user.clear(amount);
    }
});

test("changing direction clears an overdraft warning but keeps other field errors", async () => {
    const user = userEvent.setup();
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, direction: "remove", amount: "101" }}
            errors={{
                amount: ["Not enough credits."],
                note: ["Check this note."],
            }}
        />,
    );
    const issues = screen.getByRole("alert", { name: "Form issues" });
    expect(issues.textContent).toContain("2 issues");
    await user.click(screen.getByRole("radio", { name: /Add credits/ }));
    expect(screen.queryByText("Not enough credits.")).toBeNull();
    expect(screen.getByText("201¢ after saving")).toBeTruthy();
    expect(issues.textContent).toContain("1 issue");
    expect(screen.getByText("Check this note.")).toBeTruthy();
    await user.type(screen.getByRole("textbox", { name: "Note" }), "Supplies");
    expect(screen.queryByRole("alert")).toBeNull();
});

test("a conflict shows the saved balance without predicting a second change", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            json(
                {
                    balance: 130,
                    errors: {
                        __all__: [
                            "A different change was already saved from this form. Reload the page.",
                        ],
                    },
                },
                409,
            ),
        ),
    );
    render(
        <ManageCredits {...props} values={{ ...props.values, amount: "20" }} />,
    );
    expect(screen.getByText("120¢ after saving")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(/Reload the page/);
    expect(screen.getByText("Ashen Choir has 130¢.")).toBeTruthy();
    expect(screen.queryByText(/after saving/)).toBeNull();
});

test("skips the preview for exponent notation rejected by the credits form", () => {
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "1e2" }}
        />,
    );
    expect(screen.queryByText(/after saving/)).toBeNull();
});

test("saves the selected direction, note, request key and exact return URL", async () => {
    const fetch = vi.fn().mockResolvedValue(json({ nextUrl: props.back }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<ManageCredits {...props} onNavigate={navigate} />);
    const user = userEvent.setup();
    await user.click(screen.getByRole("radio", { name: /Remove credits/ }));
    await user.type(
        screen.getByRole("spinbutton", { name: "Credits *" }),
        "30",
    );
    await user.type(screen.getByRole("textbox", { name: "Note" }), "Supplies");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(navigate).toHaveBeenCalledWith(props.back);
    const options = fetch.mock.calls[0][1];
    expect(options.body.get("direction")).toBe("remove");
    expect(options.body.get("note")).toBe("Supplies");
    expect(options.body.get("request_key")).toBe(props.values.request_key);
    expect(options.body.get("back")).toBe(props.back);
    expect(options.headers["X-CSRFToken"]).toBe("csrf");
    expect(options.credentials).toBe("same-origin");
});

test("shows fresh server balance and accessible field errors without losing the draft", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            json(
                {
                    balance: 70,
                    errors: {
                        amount: [
                            "You cannot remove more than Ashen Choir has (70¢).",
                        ],
                    },
                },
                422,
            ),
        ),
    );
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, direction: "remove", amount: "100" }}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByRole("alert")),
    );
    const amount = screen.getByRole("spinbutton", { name: "Credits *" });
    expect((amount as HTMLInputElement).value).toBe("100");
    expect(amount.getAttribute("aria-invalid")).toBe("true");
    expect(
        document.getElementById(amount.getAttribute("aria-describedby")!)
            ?.textContent,
    ).toBe("You cannot remove more than Ashen Choir has (70¢).");
    expect(amount.matches(":disabled")).toBe(false);
    expect(screen.getByText("Ashen Choir has 70¢.")).not.toBeNull();
    expect(screen.queryByText(/after saving/)).toBeNull();
    await userEvent.clear(amount);
    await userEvent.type(amount, "25");
    expect(amount.hasAttribute("aria-invalid")).toBe(false);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("45¢ after saving")).toBeTruthy();
});

test("freezes an uncertain save and retries the identical payload before allowing another change", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost response"))
        .mockResolvedValueOnce(json({ nextUrl: props.back }));
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "40" }}
            onNavigate={navigate}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Retry save" });
    expect(screen.queryByText(/after saving/)).toBeNull();
    expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
    expect(
        screen.getByRole("textbox", { name: "Note" }).matches(":disabled"),
    ).toBe(true);
    expect(
        screen.getByText(
            "Retry to confirm the save. This will not change the balance twice.",
        ),
    ).not.toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    expect(fetch.mock.calls[0][1].body.toString()).toBe(
        fetch.mock.calls[1][1].body.toString(),
    );
    expect(navigate).toHaveBeenCalledWith(props.back);
});

test("a rejected retry does not clear an earlier uncertain outcome", async () => {
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockRejectedValueOnce(new Error())
            .mockResolvedValueOnce(json({}, 403)),
    );
    render(
        <ManageCredits {...props} values={{ ...props.values, amount: "40" }} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await userEvent.click(
        await screen.findByRole("button", { name: "Retry save" }),
    );
    await screen.findByText(/Your session could not be verified/);
    expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
    expect(
        screen.getByRole("button", { name: "Retry save" }).matches(":disabled"),
    ).toBe(false);
});

test("disables duplicate submission while a request is pending", async () => {
    let finish!: (value: unknown) => void;
    const fetch = vi.fn().mockReturnValue(
        new Promise((resolve) => {
            finish = resolve;
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "40" }}
            onNavigate={() => {}}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(
        screen.getByRole("button", { name: "Save" }).matches(":disabled"),
    ).toBe(true);
    expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
    finish(json({ nextUrl: props.back }));
    await waitFor(() =>
        expect(
            screen.getByRole("button", { name: "Save" }).matches(":disabled"),
        ).toBe(false),
    );
    expect(fetch).toHaveBeenCalledTimes(1);
});

test("warns before leaving while a save is pending and clears the warning after success", async () => {
    let finish!: (value: unknown) => void;
    vi.stubGlobal(
        "fetch",
        vi.fn().mockReturnValue(
            new Promise((resolve) => {
                finish = resolve;
            }),
        ),
    );
    const navigate = vi.fn(() => {
        const event = new Event("beforeunload", { cancelable: true });
        window.dispatchEvent(event);
        expect(event.defaultPrevented).toBe(false);
    });
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "40" }}
            onNavigate={navigate}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    const leaving = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(leaving);
    expect(leaving.defaultPrevented).toBe(true);
    finish(json({ nextUrl: props.back }));
    await waitFor(() => expect(navigate).toHaveBeenCalled());
});

test("restores an uncertain save after reauthentication with its original key and a fresh CSRF token", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost response"))
        .mockResolvedValueOnce(json({ nextUrl: props.back }));
    vi.stubGlobal("fetch", fetch);
    const first = render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "40", note: "Scenario reward" }}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByRole("button", { name: "Retry save" });
    expect(sessionStorage.getItem(props.recoveryKey)).not.toContain(
        "csrfmiddlewaretoken",
    );
    first.unmount();
    const navigate = vi.fn();
    render(
        <ManageCredits
            {...props}
            csrfToken="rotated-csrf"
            values={{ ...props.values, request_key: "another-key" }}
            onNavigate={navigate}
        />,
    );
    expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe(
        "40",
    );
    expect(
        screen.getByText(
            "Retry to confirm the save. This will not change the balance twice.",
        ),
    ).not.toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const options = fetch.mock.calls[1][1];
    expect(options.body.get("request_key")).toBe(props.values.request_key);
    expect(options.body.get("note")).toBe("Scenario reward");
    expect(options.body.get("csrfmiddlewaretoken")).toBe("rotated-csrf");
    expect(options.headers["X-CSRFToken"]).toBe("rotated-csrf");
    expect(navigate).toHaveBeenCalledWith(props.back);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("does not send a save when its recovery payload cannot be retained", async () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
        throw new Error("storage blocked");
    });
    render(
        <ManageCredits {...props} values={{ ...props.values, amount: "40" }} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText(
        /Your browser could not keep this save for recovery/,
    );
    expect(fetch).not.toHaveBeenCalled();
    const amount = screen.getByRole("spinbutton");
    expect(amount.matches(":disabled")).toBe(false);
    await userEvent.clear(amount);
    await userEvent.type(amount, "25");
    expect(screen.getByText("125¢ after saving")).toBeTruthy();
    expect(
        screen.getByText(/Your browser could not keep this save/),
    ).toBeTruthy();
});

test.each([422, 409])(
    "a structured %s refusal cannot resolve an earlier uncertain save",
    async (status) => {
        vi.stubGlobal(
            "fetch",
            vi
                .fn()
                .mockRejectedValueOnce(new Error())
                .mockResolvedValueOnce(
                    json(
                        {
                            balance: 110,
                            errors: {
                                __all__: [
                                    "You can no longer change this gang's credits.",
                                ],
                            },
                        },
                        status,
                    ),
                ),
        );
        render(
            <ManageCredits
                {...props}
                values={{ ...props.values, amount: "10" }}
            />,
        );
        await userEvent.click(screen.getByRole("button", { name: "Save" }));
        await userEvent.click(
            await screen.findByRole("button", { name: "Retry save" }),
        );
        await screen.findByText(/The earlier save is still unconfirmed/);
        expect(screen.getByRole("spinbutton").matches(":disabled")).toBe(true);
        expect(sessionStorage.getItem(props.recoveryKey)).toContain(
            props.values.request_key,
        );
        expect(
            screen
                .getByRole("button", { name: "Retry save" })
                .matches(":disabled"),
        ).toBe(false);
    },
);

test("refreshes a completed form restored by Back without discarding an unsaved draft", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(json({ nextUrl: props.back })),
    );
    const reload = vi.fn();
    render(
        <ManageCredits
            {...props}
            values={{ ...props.values, amount: "10" }}
            onNavigate={() => {}}
            onReload={reload}
        />,
    );
    window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
    );
    expect(reload).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey)).toBeNull(),
    );
    window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
    );
    expect(reload).toHaveBeenCalledTimes(1);
});

test("refreshes an older cached draft when a later form has an unresolved save", () => {
    const reload = vi.fn();
    render(<ManageCredits {...props} onReload={reload} />);
    const retained = new URLSearchParams({
        direction: "add",
        amount: "40",
        note: "Later form",
        request_key: "later-command",
        back: props.back,
    }).toString();
    sessionStorage.setItem(props.recoveryKey, retained);
    window.dispatchEvent(
        new PageTransitionEvent("pageshow", { persisted: true }),
    );
    expect(reload).toHaveBeenCalledTimes(1);
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(retained);
});
