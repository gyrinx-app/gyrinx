import {
    act,
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ReportScreens } from "./ReportScreens";
import { PostBattle } from "./PostBattle";
import type { PostBattleReceiptProps } from "./PostBattleReceipt";
import { page, response } from "./fixtures";

const editor = {
    ...page,
    participationConfirmed: true,
    receiptHref: page.action + "receipt/",
};
const { receiptHref } = editor;
const change = {
    ...editor,
    generation: "correction",
    revision: 0,
    correcting: true,
    submissionKey: "next",
};
const receipt: PostBattleReceiptProps = {
    reportId: editor.reportId,
    pageTitle: "Recorded results · Ashen Choir",
    receiptHref,
    recoveryKey: editor.recoveryKey,
    editorHref: editor.action,
    csrfToken: "receipt-token",
    sequence: 1,
    latestSequence: 1,
    title: "Recorded results",
    lead: "First battle",
    gangHref: "/gang/",
    recorded: "Recorded by the owner.",
    breadcrumbs: [],
    mission: {
        totalText: "+25¢",
        balanceText: "125¢",
        changeText: "",
        creditLines: [],
        reason: "",
        gangCounters: [],
    },
    models: [],
    stake: null,
    revisions: [{ sequence: 1, current: true, href: "" }],
    correction: {
        kind: "correct",
        href: editor.action + "correct/",
        generation: editor.generation,
    },
};
const current = {
    ...receipt,
    sequence: 2,
    latestSequence: 2,
    revisions: [
        { sequence: 2, href: "", current: true },
        { sequence: 1, href: receiptHref + "1/", current: false },
    ],
    mission: {
        ...receipt.mission,
        totalText: "+40¢",
        balanceText: "140¢",
        changeText: "+15¢",
    },
};
const previous = {
    ...receipt,
    latestSequence: 2,
    correction: null,
    revisions: [
        { sequence: 2, href: receiptHref + "2/", current: false },
        { sequence: 1, href: "", current: true },
    ],
};
const opened = {
    nextUrl: editor.action,
    sequence: 1,
    generation: change.generation,
    recoveryKey: receipt.recoveryKey,
};
const request = vi.fn();
const json = (data: unknown, status = 200) => Response.json(data, { status });
const saved = (_: string, { body }: { body: URLSearchParams }) =>
    Promise.resolve(
        json({
            acknowledged: {
                generation: editor.generation,
                revision: editor.revision + 1,
                sequence: 1,
            },
            commandKey: body.get("command_key"),
            recoveryKey: editor.recoveryKey,
            nextUrl: receiptHref + "1/",
        }),
    );
function button(name: string) {
    return screen.getByRole("button", { name });
}
function link(name: string) {
    return screen.getByRole("link", { name });
}
function pop(path: string) {
    act(() => {
        history.replaceState({ htmx: false }, "", path);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}
function focus(title: string) {
    return waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("heading", { name: title, level: 1 }),
        ),
    );
}
beforeEach(() => {
    history.replaceState(null, "", editor.action);
    vi.stubGlobal("fetch", request);
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
});
afterEach(() => {
    cleanup();
    vi.useRealTimers();
    request.mockReset();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
    history.replaceState(null, "", "/");
});

test("Apply opens the exact receipt and replaces the editor in history", async () => {
    request.mockImplementationOnce(saved).mockResolvedValueOnce(json(previous));
    const push = vi.spyOn(history, "pushState");
    render(<ReportScreens {...editor} />);
    fireEvent.click(button("Apply results"));
    fireEvent.click(button("Apply results"));
    await focus("Recorded results");
    expect(screen.getByText("+25¢")).toBeTruthy();
    expect(screen.getByText(/Viewing revision 1 of 2/)).toBeTruthy();
    expect(location.pathname).toBe(receiptHref + "1/");
    expect(document.title).toBe(receipt.pageTitle + " | Gyrinx");
    expect(push).not.toHaveBeenCalled();
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        editor.commandHref,
        receiptHref + "1/",
    ]);
    expect(request.mock.calls[0][1].body.get("intent")).toBe("apply");
    expect(request.mock.calls[0][1].body.get("recovery_key")).toBe(
        editor.recoveryKey,
    );
    expect(request.mock.calls[1][1]).toMatchObject({
        cache: "no-store",
        headers: { Accept: "application/json" },
    });
    expect(sessionStorage.getItem(editor.recoveryKey)).toBeNull();
});

test("a delayed or malformed receipt never submits a completed Apply again", async () => {
    request
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(json(current))
        .mockResolvedValueOnce(json({ ...receipt, models: [null] }))
        .mockResolvedValueOnce(json(receipt));
    render(<ReportScreens {...editor} />);
    fireEvent.click(button("Apply results"));
    await focus("Results applied");
    expect(screen.queryByText("Apply results")).toBeNull();
    fireEvent.click(button("Try again"));
    expect(button("Try again").matches(":disabled")).toBe(true);
    await waitFor(() =>
        expect(button("Try again").matches(":disabled")).toBe(false),
    );
    fireEvent.click(button("Try again"));
    await focus("Recorded results");
    expect(
        request.mock.calls.filter(([, init]) => init.method === "POST"),
    ).toHaveLength(1);
});

test("Reload form keeps an unconfirmed Apply with its command key", async () => {
    const reload = vi.fn();
    request
        .mockResolvedValueOnce(
            json({
                acknowledged: {
                    generation: editor.generation,
                    revision: 2,
                    sequence: 1,
                },
                commandKey: "other",
                recoveryKey: editor.recoveryKey,
                nextUrl: receiptHref + "1/",
            }),
        )
        .mockImplementationOnce(saved)
        .mockResolvedValueOnce(json(receipt));
    const first = render(<PostBattle {...editor} onReload={reload} />);
    fireEvent.click(button("Apply results"));
    await screen.findByText("Retry save");
    const body = request.mock.calls[0][1].body;
    fireEvent.click(button("Reload to sign in or recover"));
    expect(reload).toHaveBeenCalledTimes(1);
    const draft = JSON.parse(sessionStorage.getItem(editor.recoveryKey)!);
    expect(new URLSearchParams(draft.command).get("command_key")).toBe(
        body.get("command_key"),
    );
    first.unmount();
    render(<ReportScreens {...editor} csrfToken="new-session" />);
    fireEvent.click(button("Retry save"));
    await focus("Recorded results");
    expect(request.mock.calls[1][1].body.toString()).toBe(body.toString());
    expect(request.mock.calls[1][1].headers["X-CSRFToken"]).toBe("new-session");
});

test("Correct results opens a fresh draft and retry only reads the confirmed correction", async () => {
    history.replaceState(null, "", receiptHref);
    request
        .mockResolvedValueOnce(json(opened))
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(json(change));
    render(<ReportScreens {...receipt} />);
    fireEvent.click(button("Correct results"));
    fireEvent.click(button("Correct results"));
    await screen.findByText(/report could not be loaded/);
    fireEvent.click(button("Try again"));
    await focus(change.title);
    expect(screen.getByText("Correcting recorded results")).toBeTruthy();
    expect(location.pathname).toBe(editor.action);
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        editor.action + "correct/",
        editor.action,
        editor.action,
    ]);
    expect(Object.fromEntries(request.mock.calls[0][1].body)).toEqual({
        sequence: "1",
        generation: editor.generation,
        recovery_key: editor.recoveryKey,
    });
    expect(request.mock.calls[0][1].headers["X-CSRFToken"]).toBe(
        receipt.csrfToken,
    );
});

test("a lost correction reuses its version and a newer application requires review", async () => {
    history.replaceState(null, "", receiptHref);
    request
        .mockRejectedValueOnce(new Error())
        .mockResolvedValueOnce(
            json({ error: "Review the latest revision." }, 409),
        )
        .mockResolvedValueOnce(json(current));
    render(<ReportScreens {...receipt} />);
    fireEvent.click(button("Correct results"));
    fireEvent.click(await screen.findByText("Retry correction"));
    await screen.findByText("Review the latest revision.");
    expect(screen.queryByText("Correct results")).toBeNull();
    expect(request.mock.calls[1][1].body.toString()).toBe(
        request.mock.calls[0][1].body.toString(),
    );
    fireEvent.click(link("View latest results"));
    await focus(current.title);
    expect(screen.getByText("+40¢")).toBeTruthy();
    expect(location.pathname).toBe(receiptHref + "2/");
});

test("receipt links keep modified clicks and Back reads the latest permissions", async () => {
    history.replaceState(null, "", receiptHref);
    request.mockResolvedValueOnce(json(previous)).mockResolvedValueOnce(
        json({
            ...current,
            correction: null,
            editorHref: "",
            csrfToken: "",
        }),
    );
    render(<ReportScreens {...current} />);
    fireEvent.click(link("Revision 1"), { metaKey: true });
    expect(request).not.toHaveBeenCalled();
    fireEvent.click(link("Revision 1"));
    await screen.findByText("+25¢");
    expect(screen.queryByText("Correct results")).toBeNull();
    pop(receiptHref + "2/");
    await screen.findByText("+40¢");
    expect(screen.queryByText("Correct results")).toBeNull();
    expect(request.mock.calls.every(([, init]) => init.method !== "POST")).toBe(
        true,
    );
});

test("opening an old correction cannot silently edit a later generation", async () => {
    history.replaceState(null, "", receiptHref + "1/");
    request
        .mockResolvedValueOnce(json(opened))
        .mockResolvedValueOnce(json({ ...change, generation: "later" }))
        .mockResolvedValueOnce(json(current));
    render(<ReportScreens {...receipt} />);
    fireEvent.click(button("Correct results"));
    await screen.findByText("+40¢");
    expect(screen.queryByText("Apply results")).toBeNull();
    expect(location.pathname).toBe(receiptHref + "2/");
    expect(request.mock.calls.map(([url]) => url)).toEqual([
        editor.action + "correct/",
        editor.action,
        receiptHref,
    ]);
});

test("Back to an editor after losing access reads the receipt without retrying the write", async () => {
    const reader = {
        ...current,
        correction: null,
        editorHref: "",
        csrfToken: "",
    };
    history.replaceState(null, "", receiptHref + "2/");
    request.mockResolvedValueOnce(json(reader));
    render(<ReportScreens {...reader} />);
    pop(editor.action);
    await focus(current.title);
    expect(location.pathname).toBe(receiptHref + "2/");
    expect(request.mock.calls.map(([url]) => url)).toEqual([receiptHref]);
    expect(screen.queryByText("Apply results")).toBeNull();
});

test("an existing correction reopens without a write and an applied draft shows the receipt", async () => {
    const continuing = {
        ...receipt,
        correction: {
            kind: "continue" as const,
            href: editor.action,
            generation: change.generation,
        },
    };
    history.replaceState(null, "", receiptHref + "1/");
    request
        .mockResolvedValueOnce(json(change))
        .mockResolvedValueOnce(json(continuing))
        .mockResolvedValueOnce(json(current));
    render(<ReportScreens {...continuing} />);
    fireEvent.click(link("Continue correction"));
    await focus(change.title);
    fireEvent.click(link("View recorded results"));
    await focus(receipt.title);
    pop(editor.action);
    await screen.findByText("+40¢");
    expect(location.pathname).toBe(receiptHref + "2/");
    expect(request.mock.calls.every(([, init]) => init.method !== "POST")).toBe(
        true,
    );
});

test("Back during Apply cannot detach its exact retry", async () => {
    let fail!: (e: Error) => void;
    request.mockReturnValueOnce(
        new Promise((_, reject) => {
            fail = reject;
        }),
    );
    render(<ReportScreens {...change} />);
    fireEvent.click(button("Apply results"));
    pop(receiptHref + "1/");
    expect(location.pathname).toBe(change.action);
    await act(async () => fail(new Error()));
    pop(receiptHref + "1/");
    expect(location.pathname).toBe(change.action);
    expect(button("Retry save")).toBeTruthy();
    expect(request).toHaveBeenCalledTimes(1);
});

test("a late receipt cannot overwrite a newer read and an account switch is refused", async () => {
    history.replaceState(null, "", receiptHref + "2/");
    let finish!: (r: Response) => void;
    request
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(
            json({ ...current, recoveryKey: "another-user" }),
        );
    render(<ReportScreens {...current} />);
    fireEvent.click(link("Revision 1"));
    pop(receiptHref + "2/");
    await screen.findByText(/report could not be loaded/);
    await act(async () => finish(json(previous)));
    expect(screen.queryByText("+25¢")).toBeNull();
    expect(location.pathname).toBe(receiptHref + "2/");
});

test("further edits cancel an Apply queued behind a draft save", async () => {
    vi.useFakeTimers();
    let finish!: (value: Response) => void;
    request
        .mockReturnValueOnce(
            new Promise<Response>((resolve) => {
                finish = resolve;
            }),
        )
        .mockResolvedValueOnce(
            response({
                ...editor,
                revision: 3,
                models: [
                    { ...editor.models[0], note: "Still writing" },
                    editor.models[1],
                ],
            }),
        );
    render(<ReportScreens {...editor} />);
    const note = screen.getByLabelText("Add to Cinder's notes (optional)");
    fireEvent.change(note, { target: { value: "My first note" } });
    fireEvent.click(button("Apply results"));
    fireEvent.change(note, { target: { value: "Still writing" } });
    await act(async () => finish(response({ ...editor, revision: 2 })));
    await act(async () => vi.advanceTimersByTimeAsync(1100));
    expect(
        request.mock.calls.map(([, init]) => init.body.get("intent")),
    ).toEqual(["autosave", "autosave"]);
    expect(request.mock.calls[1][1].body.get("model-cinder-note")).toBe(
        "Still writing",
    );
    expect(note).toHaveProperty("value", "Still writing");
});

test("an XP error describes the input and counts once alongside participation", async () => {
    const message = "Enter a whole number for Cinder's XP.";
    const summary = "Cinder: " + message;
    const confirmation = "Confirm which models took part.";
    const errors = [summary, confirmation];
    request.mockResolvedValueOnce(
        json(
            {
                errors: [errors.join(" ")],
                display: {
                    ...page,
                    showErrors: true,
                    errors,
                    participationError: confirmation,
                    models: [
                        {
                            ...page.models[0],
                            errors: [message],
                            fieldErrors: { xp: [message] },
                        },
                        page.models[1],
                    ],
                },
            },
            409,
        ),
    );
    render(<ReportScreens {...page} />);
    fireEvent.click(button("Apply results"));
    await screen.findByText("Please fix 2 issues in the form.");
    const xp = document.getElementById("model-cinder-xp")!;
    expect(xp.getAttribute("aria-invalid")).toBe("true");
    const id =
        screen.getByText(message).id ||
        screen.getByText(message).closest("[id]")?.id;
    expect(id).toBeTruthy();
    expect(xp.getAttribute("aria-describedby")?.split(" ")).toContain(id);
    expect(screen.getAllByText(summary)).toHaveLength(1);
    expect(screen.queryByText(errors.join(" "))).toBeNull();
    fireEvent.change(xp, { target: { value: "5" } });
    expect(xp.getAttribute("aria-invalid")).not.toBe("true");
    expect(screen.queryByText(summary)).toBeNull();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(
        screen
            .getByRole("checkbox", {
                name: "I have checked which models took part.",
            })
            .getAttribute("aria-invalid"),
    ).toBe("true");
});

test("two missing reasons count separately and editing one clears just that row", () => {
    const line = page.mission.creditLines[0];
    const reason = "Add a reason for each amount of credits.";
    const creditLines = ["first", "second"].map((id) => ({
        ...line,
        id,
        reason: "",
        reasonErrors: [reason],
    }));
    render(
        <ReportScreens
            {...editor}
            showErrors={true}
            errors={[reason]}
            mission={{ ...page.mission, creditLines }}
        />,
    );
    expect(screen.getByText("Please fix 2 issues in the form.")).toBeTruthy();
    const [first, second] = screen.getAllByLabelText("Reason");
    fireEvent.change(first, { target: { value: "Salvage" } });
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(first.getAttribute("aria-invalid")).not.toBe("true");
    expect(second.getAttribute("aria-invalid")).toBe("true");
    fireEvent.change(second, { target: { value: "Job" } });
    expect(screen.queryByText(reason)).toBeNull();
});

test("participation errors appear at the checkbox and beside Apply without a sign-in prompt", async () => {
    const message =
        "Confirm which models took part before applying these results.";
    request.mockResolvedValueOnce(
        json(
            {
                errors: [message],
                display: {
                    ...page,
                    showErrors: true,
                    errors: [message],
                    participationError: message,
                },
            },
            409,
        ),
    );
    render(<ReportScreens {...page} />);
    fireEvent.click(button("Apply results"));
    await screen.findByText("Please fix 1 issue in the form.");
    const checkbox = screen.getByRole("checkbox", {
        name: "I have checked which models took part.",
    });
    expect(checkbox.getAttribute("aria-invalid")).toBe("true");
    expect(checkbox.getAttribute("aria-describedby")).toContain(
        "participation-error",
    );
    expect(document.getElementById("participation-error")?.textContent).toBe(
        message,
    );
    expect(screen.queryByText("Reload to sign in or recover")).toBeNull();
    fireEvent.click(checkbox);
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
});
