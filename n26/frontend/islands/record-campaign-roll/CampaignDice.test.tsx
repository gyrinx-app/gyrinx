import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { captureSuccessToasts } from "../../test/toasts";
import { CampaignDice } from "./CampaignDice";
import { formPage, resultPage } from "./diceFixtures";

beforeEach(() => {
    history.replaceState(null, "", formPage.href);
    vi.stubGlobal("scrollTo", vi.fn());
});
afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

it("keeps the roll and its related gang, model and battle in one form", () => {
    const { container } = render(<CampaignDice {...formPage} />);
    const form = container.querySelector("form");
    expect(form?.getAttribute("action")).toBe(formPage.action);
    expect(container.querySelectorAll("form")).toHaveLength(1);
    expect((screen.getByLabelText("Reason *") as HTMLInputElement).value).toBe(
        "Rare trade",
    );
    expect(
        (screen.getByRole("radio", { name: "D6" }) as HTMLInputElement).checked,
    ).toBe(true);
    const related = screen
        .getByRole("heading", { name: "Related to" })
        .closest("section");
    expect(related).toBeTruthy();
    expect(within(related as HTMLElement).getByLabelText("Gang")).toBeTruthy();
    expect(within(related as HTMLElement).getByLabelText("Model")).toBeTruthy();
    expect(
        within(related as HTMLElement).getByLabelText("Battle"),
    ).toBeTruthy();
    expect(
        screen.getByRole("button", { name: "Record roll" }).className,
    ).toContain("bg-green-700");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe(formPage.cancelUrl);
});

it("names each die and keeps the outcome note in its own section", () => {
    render(
        <CampaignDice
            {...resultPage}
            savedOutcome="Rare item available."
            outcome={{ value: "Rare item available.", errors: [] }}
        />,
    );
    expect(screen.getByRole("img", { name: "A die showing 4" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "A die showing 2" })).toBeTruthy();
    expect(screen.getByText("Model: Skabb")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Stand-off" })).toBeTruthy();
    const note = screen
        .getByRole("heading", { name: "Outcome note" })
        .closest("section");
    expect(note?.className).toContain("n26-form-section-card");
    expect((screen.getByLabelText("Note") as HTMLTextAreaElement).value).toBe(
        "Rare item available.",
    );
    expect(screen.getByRole("button", { name: "Save note" })).toHaveProperty(
        "disabled",
        true,
    );
    expect(screen.getByRole("link", { name: "Done" })).toBeTruthy();
});

it("shows a saved note without a submit button when the player cannot edit it", () => {
    render(
        <CampaignDice
            {...resultPage}
            mayNote={false}
            savedOutcome="Rare item available."
            groups={[]}
            beforeModifier="Total before modifier: 4"
        />,
    );
    expect(screen.queryByRole("button", { name: "Save note" })).toBeNull();
    expect(screen.getByText("Rare item available.")).toBeTruthy();
    expect(screen.getByText("Total before modifier: 4")).toBeTruthy();
    expect(
        screen.getByRole("heading", { name: "Outcome note" }).closest("section")
            ?.className,
    ).not.toContain("n26-form-section-card");
});

const rolled = {
    requestKey: formPage.source.requestKey,
    page: resultPage,
    notice: "Dice roll recorded.",
};
const repeated = {
    ...formPage,
    href: resultPage.againUrl,
    source: { ...formPage.source, requestKey: "next" },
};
function change(name: string, value: string) {
    fireEvent.change(screen.getByLabelText(name), { target: { value } });
}
function button(name: string) {
    return screen.getByRole<HTMLButtonElement>("button", { name });
}
function saveNote(outcome: string) {
    change("Note", outcome);
    fireEvent.click(button("Save note"));
}
function saved(outcome: string, requestKey = "note1") {
    return {
        requestKey,
        notice: "Outcome note saved.",
        page: {
            ...resultPage,
            savedOutcome: outcome,
            outcome: { value: outcome, errors: [] },
            requestKey: requestKey + "-new",
            revision: "v2",
        },
    };
}

it("records a roll in place and rolls again with a fresh key", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json(rolled))
        .mockResolvedValueOnce(Response.json(repeated));
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignDice {...formPage} />);
    const form = button("Record roll").form!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(button("Record roll").disabled).toBe(true);
    const again = await screen.findByRole("link", { name: "Roll again" });
    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, request] = fetchMock.mock.calls[0];
    expect(url).toBe(formPage.action);
    expect(request.method).toBe("POST");
    expect(Object.fromEntries(request.body)).toMatchObject({
        request_key: formPage.source.requestKey,
        source: "generated",
        rolled: "",
        count: "1",
        dice: "d6",
        reason: "Rare trade",
    });
    expect(location.pathname).toBe(resultPage.href);
    await waitFor(() =>
        expect(document.activeElement).toBe(
            screen.getByRole("heading", { name: "Rare trade" }),
        ),
    );
    expect(sessionStorage.getItem(formPage.recoveryKey)).toBeNull();
    expect(toasts).toEqual(["Dice roll recorded."]);
    fireEvent.click(again);
    await screen.findByText("Record roll");
    expect(location.pathname + location.search).toBe(repeated.href);
    expect(fetchMock.mock.calls[1][0]).toBe(repeated.href);
    expect(new FormData(button("Record roll").form!).get("request_key")).toBe(
        "next",
    );
    fetchMock.mockResolvedValueOnce(Response.json(resultPage));
    act(() => {
        history.replaceState(null, "", resultPage.href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await screen.findByText("Save note");
    expect(fetchMock.mock.calls[2][0]).toBe(resultPage.href);
    expect(toasts).toHaveLength(1);
});

it("saves an outcome in place and preserves a conflicting draft", async () => {
    history.replaceState(null, "", resultPage.href);
    const toasts = captureSuccessToasts();
    const result = saved("Trading post");
    const newer = {
        ...saved("From another tab").page,
        requestKey: "third",
        revision: "v3",
    };
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json(result))
        .mockResolvedValueOnce(
            Response.json(
                {
                    page: newer,
                    requestKey: result.page.requestKey,
                    errors: { __all__: ["The note has changed."] },
                },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(Response.json(saved("My draft", "third")));
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignDice {...resultPage} />);
    saveNote("Trading post");
    await waitFor(() => expect(toasts).toEqual(["Outcome note saved."]));
    expect(fetchMock.mock.calls[0][0]).toBe(resultPage.action);
    expect(Object.fromEntries(fetchMock.mock.calls[0][1].body)).toMatchObject({
        request_key: "note1",
        revision: "v1",
        outcome: "Trading post",
    });
    // The toast arrives before the effect that focuses the unlocked note.
    await waitFor(() =>
        expect(document.activeElement).toBe(screen.getByLabelText("Note")),
    );
    saveNote("My draft");
    await screen.findByText("The note has changed.");
    expect(screen.getByText("From another tab")).toBeTruthy();
    expect(screen.getByLabelText("Your draft")).toHaveProperty(
        "value",
        "My draft",
    );
    expect(screen.getByLabelText("Your draft")).toHaveProperty(
        "disabled",
        true,
    );
    expect(toasts).toHaveLength(1);
    expect(button("Roll again").disabled).toBe(true);
    fireEvent.click(button("Review changes"));
    expect(screen.getByLabelText("Your draft")).toHaveProperty(
        "disabled",
        false,
    );
    expect(screen.getByLabelText("Your draft")).toHaveProperty(
        "value",
        "My draft",
    );
    expect(screen.getByText("From another tab")).toBeTruthy();
    fireEvent.click(button("Save note"));
    await waitFor(() => expect(toasts).toHaveLength(2));
    expect(Object.fromEntries(fetchMock.mock.calls[2][1].body)).toMatchObject({
        request_key: "third",
        revision: "v3",
        outcome: "My draft",
    });
    expect(screen.queryByText("From another tab")).toBeNull();
    expect(location.pathname).toBe(resultPage.href);
    expect(screen.getByRole("link", { name: "Roll again" })).toBeTruthy();
});

it("retries the exact physical roll after reload even if a gang has left", async () => {
    const fetchMock = vi
        .fn()
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(Response.json(rolled));
    vi.stubGlobal("fetch", fetchMock);
    const view = render(<CampaignDice {...formPage} />);
    fireEvent.click(screen.getByRole("radio", { name: "I already rolled" }));
    change("Gang", "gang");
    change("Result if already rolled", "4");
    fireEvent.click(button("Record roll"));
    await screen.findByText("Retry save");
    view.unmount();
    render(
        <CampaignDice
            {...repeated}
            attribution={{ ...formPage.attribution, gangs: [] }}
        />,
    );
    expect(
        screen.getByRole("option", { name: "Ashen Choir (unavailable)" }),
    ).toBeTruthy();
    expect(screen.getByLabelText("Result if already rolled")).toHaveProperty(
        "disabled",
        true,
    );
    expect(screen.getByLabelText("Result if already rolled")).toHaveProperty(
        "value",
        "4",
    );
    fireEvent.click(button("Retry save"));
    await screen.findByText("Save note");
    expect(fetchMock.mock.calls[1][1].body.toString()).toBe(
        fetchMock.mock.calls[0][1].body.toString(),
    );
    expect(sessionStorage.getItem(formPage.recoveryKey)).toBeNull();
});

it("shows server errors at the input and beside the submit button", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                {
                    requestKey: formPage.source.requestKey,
                    page: repeated,
                    errors: {
                        reason: ["Enter a reason."],
                        rolled: ["Enter a D6 result."],
                    },
                },
                { status: 422 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({ ...rolled, requestKey: "next" }),
        );
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignDice {...formPage} />);
    change("Reason *", "");
    fireEvent.click(screen.getByRole("radio", { name: "I already rolled" }));
    change("Result if already rolled", "9");
    fireEvent.click(button("Record roll"));
    await screen.findByText("Please fix 2 issues in the form.");
    expect(screen.getByText("Enter a reason.")).toBeTruthy();
    expect(
        screen
            .getByLabelText("Result if already rolled")
            .getAttribute("aria-invalid"),
    ).toBe("true");
    expect(screen.getByLabelText("Result if already rolled")).toHaveProperty(
        "value",
        "9",
    );
    change("Reason *", "New reason");
    fireEvent.click(screen.getByRole("radio", { name: "Generate a roll" }));
    expect(screen.queryByText("Enter a D6 result.")).toBeNull();
    fireEvent.click(button("Record roll"));
    await screen.findByText("Save note");
    expect(Object.fromEntries(fetchMock.mock.calls[1][1].body)).toMatchObject({
        reason: "New reason",
        request_key: "next",
        rolled: "",
    });
});

it("does not silently treat an incomplete modifier as zero", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignDice {...formPage} />);
    Object.defineProperty(screen.getByLabelText("Modifier"), "validity", {
        value: { badInput: true },
    });
    fireEvent.click(button("Record roll"));
    expect(await screen.findByText("Enter a whole number.")).toBeTruthy();
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    expect(fetchMock).not.toHaveBeenCalled();
});

it("keeps an unconfirmed note frozen when a response names a different roll", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({
                ...saved("Saved"),
                page: {
                    ...saved("Saved").page,
                    href: "/other/",
                    action: "/other/",
                },
            }),
        )
        .mockResolvedValueOnce(Response.json(saved("Saved")));
    vi.stubGlobal("fetch", fetchMock);
    const view = render(<CampaignDice {...resultPage} />);
    saveNote("Saved");
    await screen.findByText("Retry save");
    view.unmount();
    render(<CampaignDice {...resultPage} requestKey="another" revision="v3" />);
    expect(screen.getByLabelText("Note")).toHaveProperty("value", "Saved");
    expect(screen.getByLabelText("Note")).toHaveProperty("disabled", true);
    fireEvent.click(button("Retry save"));
    await screen.findByRole("link", { name: "Roll again" });
    expect(fetchMock.mock.calls[1][1].body.toString()).toBe(
        fetchMock.mock.calls[0][1].body.toString(),
    );
    expect(sessionStorage.getItem(resultPage.recoveryKey)).toBeNull();
});

it("guards Back after a lost reply and waits for a recorded refusal before editing", async () => {
    const reply = (recorded: boolean) =>
        Response.json(
            {
                requestKey: formPage.source.requestKey,
                recorded,
                errors: { reason: ["Check the reason."] },
                page: repeated,
            },
            { status: 422 },
        );
    const fetchMock = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(reply(false))
        .mockResolvedValueOnce(reply(true))
        .mockResolvedValueOnce(
            Response.json({ ...rolled, requestKey: "next" }),
        );
    vi.stubGlobal("fetch", fetchMock);
    render(<CampaignDice {...formPage} />);
    change("Reason *", "Still editing");
    fireEvent.click(button("Record roll"));
    await screen.findByText("Retry save");
    act(() => {
        history.replaceState(null, "", resultPage.href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(location.pathname).toBe(formPage.href);
    expect(fetchMock).toHaveBeenCalledOnce();
    fireEvent.click(button("Retry save"));
    await screen.findByText(/The save could not be confirmed/);
    expect(screen.getByLabelText("Reason *")).toHaveProperty("disabled", true);
    fireEvent.click(button("Retry save"));
    await screen.findByText("Review changes");
    expect(screen.getByText("Check the reason.")).toBeTruthy();
    expect(sessionStorage.getItem(formPage.recoveryKey)).toBeTruthy();
    fireEvent.click(button("Review changes"));
    expect(sessionStorage.getItem(formPage.recoveryKey)).toBeNull();
    expect(screen.getByLabelText("Reason *")).toHaveProperty(
        "value",
        "Still editing",
    );
    change("Reason *", "Corrected");
    fireEvent.click(button("Record roll"));
    await screen.findByText("Save note");
    expect(Object.fromEntries(fetchMock.mock.calls[3][1].body)).toMatchObject({
        request_key: "next",
        reason: "Corrected",
    });
});

it("rejects a mismatched repeat page and leaves the saved note editable", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json({ ...repeated, viewer: "another" }),
        );
    vi.stubGlobal("fetch", fetchMock);
    history.replaceState(null, "", resultPage.href);
    render(<CampaignDice {...resultPage} />);
    fireEvent.click(screen.getByRole("link", { name: "Roll again" }));
    await screen.findByText("The roll could not be loaded. Try again.");
    expect(location.pathname).toBe(resultPage.href);
    expect(screen.getByLabelText("Note")).toHaveProperty("disabled", false);
    change("Note", "An unsaved draft");
    expect(button("Roll again").disabled).toBe(true);
    fireEvent.click(button("Discard changes"));
    expect(screen.getByLabelText("Note")).toHaveProperty("value", "");
    expect(screen.getByRole("link", { name: "Roll again" })).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledOnce();
});

it("ignores an earlier read if Back reaches a different saved roll", async () => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    const previous = {
        ...resultPage,
        href: "/n26/campaigns/dust/rolls/previous/",
        action: "/n26/campaigns/dust/rolls/previous/",
        againUrl: formPage.action + "?again=previous",
        title: "Previous roll",
        recoveryKey: "previous",
    };
    const fetchMock = vi
        .fn()
        .mockReturnValueOnce(pending)
        .mockResolvedValueOnce(Response.json(previous));
    vi.stubGlobal("fetch", fetchMock);
    history.replaceState(null, "", resultPage.href);
    render(<CampaignDice {...resultPage} />);
    fireEvent.click(screen.getByRole("link", { name: "Roll again" }));
    act(() => {
        history.replaceState(null, "", previous.href);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    await screen.findByRole("heading", { name: "Previous roll" });
    await act(async () => finish(Response.json(repeated)));
    expect(location.pathname).toBe(previous.href);
    expect(screen.getByRole("heading", { name: "Previous roll" })).toBeTruthy();
    expect(screen.queryByText("Record roll")).toBeNull();
});
