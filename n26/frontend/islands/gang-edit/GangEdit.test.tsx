import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { GangEdit, type GangEditProps } from "./GangEdit";

function response(data: Record<string, unknown>, status = 200) {
    return new Response(JSON.stringify(data), {
        status,
        headers: { "Content-Type": "application/json" },
    });
}

const action = "/n26/gangs/one/edit/";
const page = {
    gangHref: "/n26/gangs/one/",
    name: "The Choir",
    owner: { name: "owner" },
    tabs: [
        { id: "general", label: "General", href: action, current: false },
        {
            id: "notes",
            label: "Notes and Lore",
            href: action + "?tab=notes",
            current: true,
        },
        {
            id: "trade-points",
            label: "Trade Points",
            href: "/n26/gangs/one/trade-points/",
            current: false,
        },
        {
            id: "dismissed",
            label: "Dismissed choices",
            href: action + "?tab=dismissed",
            current: false,
        },
    ],
    switcher: {
        heading: "Your gangs",
        menuLabel: "Switch to another gang",
        placeholder: "Search gangs",
        items: [],
    },
    editorScripts: [],
} satisfies GangEditProps["page"];
const props: GangEditProps = {
    page,
    viewer: "7",
    tab: "notes",
    action,
    readUrl: action + "?tab=notes",
    recoveryKey: "gang-edit:7:one",
    csrfToken: "csrf",
    revisions: { notes: "1", lore: "2", picture: "3" },
    notes: {
        name: "notes",
        id: "id_notes",
        label: "Notes",
        initialValue: "Earlier notes",
        config: {},
    },
    lore: {
        name: "lore",
        id: "id_lore",
        label: "Lore",
        initialValue: "Earlier lore",
        config: {},
    },
    picture: {
        id: "gang-image",
        imageUrl: "",
        alt: "A picture of The Choir",
        ratio: "16:9",
        maxPx: 1600,
    },
};

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
});

it("retains the warning and both drafts until the uncertain Notes save is fenced", async () => {
    let loseReply: (reason: Error) => void;
    const fetch = vi
        .fn()
        .mockImplementationOnce(
            () =>
                new Promise((_resolve, reject) => {
                    loseReply = reject;
                }),
        )
        .mockResolvedValueOnce(response({}, 403))
        .mockResolvedValueOnce(
            response({
                unchanged: false,
                notes: "New notes",
                lore: "Earlier lore",
                imageUrl: "",
                revisions: { ...props.revisions, notes: "2" },
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...props} />);
    const notes = screen.getByRole("textbox", {
        name: "Notes",
    }) as HTMLTextAreaElement;
    const lore = screen.getByRole("textbox", {
        name: "Lore",
    }) as HTMLTextAreaElement;
    fireEvent.change(notes, { target: { value: "New notes" } });
    fireEvent.change(lore, { target: { value: "Unsaved lore" } });
    const save = screen.getByRole("button", {
        name: "Save notes",
    }) as HTMLButtonElement;
    fireEvent.click(save);

    expect(save.disabled).toBe(true);
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("notes")).toBe("New notes");
    expect(body.get("revision")).toBe("1");
    expect(body.has("lore")).toBe(false);
    fireEvent.change(notes, { target: { value: "Later notes draft" } });
    loseReply!(new Error("lost response"));
    const check = await screen.findByRole("button", {
        name: "Check saved notes",
    });
    const uncertain =
        "The save could not be confirmed. Check the saved notes before trying again.";
    expect(screen.getAllByText(uncertain)).toHaveLength(1);
    expect(screen.getAllByRole("alert")[0].textContent).toBe(uncertain);

    fireEvent.click(check);
    const stillUncertain =
        "The previous notes save still needs checking. Try again or reload the editor.";
    await screen.findByText(stillUncertain);
    expect(screen.getAllByText(stillUncertain)).toHaveLength(1);
    expect(screen.getAllByRole("alert")[0].textContent).toBe(stillUncertain);
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(false);
    expect(notes.value).toBe("Later notes draft");
    expect(lore.value).toBe("Unsaved lore");

    fireEvent.click(check);
    await screen.findByText("Notes saved.");

    for (const [address, init] of fetch.mock.calls.slice(1)) {
        expect(address).toBe(action);
        expect(init.method).toBe("POST");
        expect(init.headers["X-CSRFToken"]).toBe("csrf");
        expect(Array.from(init.body.entries())).toEqual([
            ["act", "check-edit"],
            ["field", "notes"],
            ["revision", "1"],
        ]);
    }
    expect(fetch).toHaveBeenCalledTimes(3);
    expect(notes.value).toBe("Later notes draft");
    expect(lore.value).toBe("Unsaved lore");
    await waitFor(() =>
        expect(screen.getByRole("button", { name: "Save notes" })).toBeTruthy(),
    );
});

it("keeps both drafts and uses the fresh Notes revision only on an explicit new save", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                {
                    errors: {
                        __all__: [
                            "Notes changed. Review your draft before saving again.",
                        ],
                    },
                    revision: "2",
                    notes: "Newer saved notes",
                },
                409,
            ),
        )
        .mockResolvedValueOnce(
            response({ message: "Notes saved.", revision: "3" }),
        )
        .mockResolvedValueOnce(
            response({ message: "Lore saved.", revision: "3" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...props} />);
    const notes = screen.getByRole("textbox", {
        name: "Notes",
    }) as HTMLTextAreaElement;
    const lore = screen.getByRole("textbox", {
        name: "Lore",
    }) as HTMLTextAreaElement;
    fireEvent.change(notes, { target: { value: "Draft notes" } });
    fireEvent.change(lore, { target: { value: "Draft lore" } });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));

    await screen.findByText(
        "Notes changed. Review your draft before saving again.",
    );
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(notes.value).toBe("Draft notes");
    expect(lore.value).toBe("Draft lore");

    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Notes saved.");
    fireEvent.click(screen.getByRole("button", { name: "Save lore" }));
    await screen.findByText("Lore saved.");
    expect(
        fetch.mock.calls.map(([, init]) => [
            init.body.get("act"),
            init.body.get("revision"),
        ]),
    ).toEqual([
        ["notes", "1"],
        ["notes", "2"],
        ["lore", "2"],
    ]);
});

it("restores both drafts after leaving during a save and checks the original submission", async () => {
    const fetch = vi
        .fn()
        .mockImplementationOnce(() => new Promise(() => {}))
        .mockResolvedValueOnce(
            response({
                unchanged: false,
                notes: "Submitted notes",
                lore: "Earlier lore",
                imageUrl: "",
                revisions: { ...props.revisions, notes: "8" },
            }),
        )
        .mockResolvedValueOnce(
            response({
                message: "Notes saved.",
                notes: "Latest notes",
                revision: "9",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const page = render(<GangEdit {...props} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Submitted notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Latest notes" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Lore" }), {
        target: { value: "Unsaved lore" },
    });

    expect(
        JSON.parse(sessionStorage.getItem(props.recoveryKey + ":notes")!),
    ).toEqual({
        value: "Latest notes",
        revision: "1",
        submitted: { value: "Submitted notes", revision: "1" },
    });
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(false);
    expect(
        fireEvent.click(screen.getByRole("link", { name: "The Choir" })),
    ).toBe(false);
    expect(confirm).toHaveBeenCalledOnce();
    page.unmount();

    render(<GangEdit {...props} csrfToken="fresh" />);
    const notes = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Notes",
    });
    const lore = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Lore",
    });
    expect(notes.value).toBe("Latest notes");
    expect(lore.value).toBe("Unsaved lore");
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(
        screen.getByRole<HTMLAnchorElement>("link", { name: "Reload editor" })
            .pathname,
    ).toBe(action);
    fireEvent.click(screen.getByRole("button", { name: "Check saved notes" }));
    await screen.findByText("Notes saved.");
    expect(notes.value).toBe("Latest notes");
    expect(lore.value).toBe("Unsaved lore");
    const [checkUrl, checkInit] = fetch.mock.calls[1];
    expect(checkUrl).toBe(action);
    expect(checkInit.method).toBe("POST");
    expect(checkInit.headers["X-CSRFToken"]).toBe("fresh");
    expect(Array.from(checkInit.body.entries())).toEqual([
        ["act", "check-edit"],
        ["field", "notes"],
        ["revision", "1"],
    ]);
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await waitFor(() =>
        expect(sessionStorage.getItem(props.recoveryKey + ":notes")).toBeNull(),
    );
    const [, init] = fetch.mock.calls[2];
    expect(init.body.get("notes")).toBe("Latest notes");
    expect(init.body.get("revision")).toBe("8");
    expect(init.headers["X-CSRFToken"]).toBe("fresh");
    expect(lore.value).toBe("Unsaved lore");
});

it("restores drafts only for the same editor after a session rejection", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(response({}, 401))
        .mockResolvedValueOnce(
            response({
                notes: "Local notes",
                message: "Notes saved.",
                revision: "3",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const owner = render(<GangEdit {...props} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Notes" }), {
        target: { value: "Local notes" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Lore" }), {
        target: { value: "Local lore" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));

    await screen.findByText("Sign in again to save this change.");
    expect(
        screen.getByRole<HTMLAnchorElement>("link", { name: "Reload editor" })
            .search,
    ).toBe("?tab=notes");
    expect(
        window.dispatchEvent(new Event("beforeunload", { cancelable: true })),
    ).toBe(true);
    owner.unmount();

    const other = render(<GangEdit {...props} recoveryKey="gang-edit:8:one" />);
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Notes" })
            .value,
    ).toBe("Earlier notes");
    other.unmount();

    render(<GangEdit {...props} csrfToken="fresh" />);
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Notes" })
            .value,
    ).toBe("Local notes");
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Lore" })
            .value,
    ).toBe("Local lore");
    expect(
        screen.queryByRole("button", { name: "Check saved notes" }),
    ).toBeNull();
    expect(fetch).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await screen.findByText("Notes saved.");
    expect(fetch.mock.calls[1][1].headers["X-CSRFToken"]).toBe("fresh");
    expect(fetch.mock.calls[1][1].body.get("notes")).toBe("Local notes");
});

it("fences an uncertain picture removal and uses the returned revision for retry", async () => {
    const imageUrl = "/picture.jpg";
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost response"))
        .mockResolvedValueOnce(
            response({
                unchanged: true,
                notes: "Earlier notes",
                lore: "Earlier lore",
                imageUrl,
                revisions: { ...props.revisions, picture: "4" },
            }),
        )
        .mockResolvedValueOnce(
            response({
                message: "Picture removed.",
                imageUrl: "",
                revision: "5",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...props} picture={{ ...props.picture, imageUrl }} />);

    const remove = screen.getByRole("button", { name: "Remove picture" });
    fireEvent.click(remove);
    fireEvent.click(
        await screen.findByRole("button", { name: "Check saved picture" }),
    );
    await screen.findByText(
        "The saved picture has not changed. You can try removing it again.",
    );
    const [checkUrl, checkInit] = fetch.mock.calls[1];
    expect(checkUrl).toBe(action);
    expect(checkInit.method).toBe("POST");
    expect(checkInit.headers["X-CSRFToken"]).toBe("csrf");
    expect(Array.from(checkInit.body.entries())).toEqual([
        ["act", "check-edit"],
        ["field", "picture"],
        ["revision", "3"],
    ]);
    expect(screen.getByAltText(props.picture.alt).getAttribute("src")).toBe(
        imageUrl,
    );
    expect(fetch).toHaveBeenCalledTimes(2);

    fireEvent.click(remove);
    await screen.findByText("Picture removed.");
    expect(fetch.mock.calls[2][1].body.get("revision")).toBe("4");
    expect(screen.queryByAltText(props.picture.alt)).toBeNull();
});

const general: GangEditProps = {
    page,
    action,
    viewer: "7",
    csrfToken: "csrf",
    tab: "general",
    name: "The Choir",
    budget: "1000",
    wealth: 1000,
    credits: 360,
    colour: "",
    gangType: "Escher",
    nameMaxLength: 100,
    cancelUrl: page.gangHref,
    revision: "first",
    errors: {},
};
const firstChoice = {
    key: "one",
    label: "Hideout",
    dismissal: "first-hideout",
    restoreHref: "/restore/one/",
    requestKey: "key1",
};
const lastChoice = {
    key: "two",
    label: "Rival",
    dismissal: "first-rival",
    restoreHref: "/restore/two/",
    requestKey: "key2",
};
const dismissed: GangEditProps = {
    page,
    action,
    viewer: "7",
    csrfToken: "csrf",
    tab: "dismissed",
    choices: [firstChoice, lastChoice],
};
function nameInput() {
    return screen.getByRole<HTMLInputElement>("textbox", {
        name: "Gang name *",
    });
}
function budgetInput() {
    return screen.getByRole<HTMLInputElement>("textbox", {
        name: "Credits budget",
    });
}
function button(label: string) {
    return screen.getByRole<HTMLButtonElement>("button", { name: label });
}
function tab(label: string) {
    fireEvent.click(screen.getAllByRole("link", { name: label })[0]);
}
function edit(field: HTMLElement, value: string) {
    fireEvent.change(field, { target: { value } });
}

it("saves the name, budget and colour and updates the editor", async () => {
    const saved = {
        ...general,
        revision: "second",
        name: "Locks",
        budget: "1300",
        colour: "amber",
        credits: 660,
        wealth: 1300,
    };
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                {
                    errors: {
                        name: ["Enter a name."],
                        starting_credits: ["Budget too low."],
                    },
                },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response({
                previousRevision: "first",
                message: "Saved Locks.",
                form: saved,
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...general} />);
    edit(nameInput(), "");
    edit(budgetInput(), "20");
    fireEvent.click(button("Save changes"));
    await screen.findByText("Please fix 2 issues in the form.");
    expect(nameInput().getAttribute("aria-invalid")).toBe("true");
    expect(budgetInput().getAttribute("aria-invalid")).toBe("true");
    edit(nameInput(), " Locks ");
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    edit(budgetInput(), "1300");
    fireEvent.click(screen.getByRole("radio", { name: /amber/i }));
    fireEvent.click(button("Save changes"));
    fireEvent.click(button("Save changes"));
    await screen.findByRole("heading", { name: "Edit Locks" });
    expect(fetch).toHaveBeenCalledTimes(2);
    const [url, init] = fetch.mock.calls[1];
    expect(url).toBe(action);
    expect(Object.fromEntries(init.body)).toMatchObject({
        name: " Locks ",
        starting_credits: "1300",
        colour: "amber",
        revision: "first",
        act: "general",
    });
    expect(screen.getByText("Credits in hand · 660¢")).toBeTruthy();
    expect(document.title).toBe("Edit Locks | Gyrinx");
    expect(nameInput().value).toBe("Locks");
});

it("sends incomplete credit amounts for validation without clearing the budget", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            response(
                { errors: { starting_credits: ["Enter a whole number."] } },
                422,
            ),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...general} />);
    edit(budgetInput(), "-");
    fireEvent.click(button("Save changes"));
    await screen.findByText("Please fix 1 issue in the form.");
    expect(fetch.mock.calls[0][1].body.get("starting_credits")).toBe("-");
    expect(budgetInput().value).toBe("-");
    expect(budgetInput().getAttribute("aria-invalid")).toBe("true");
});

it("recovers a lost restore only for the same dismissal", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("Lost reply"))
        .mockResolvedValueOnce(
            response({
                outcome: "completed",
                requestKey: "fresh",
                panel: { ...dismissed, choices: [] },
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const original = render(<GangEdit {...dismissed} />);
    expect(button("Restore Hideout").className).toContain("n26-button-subtle");
    fireEvent.click(button("Restore Hideout"));
    await screen.findByRole("button", { name: "Retry restore Hideout" });
    original.unmount();
    const again = render(
        <GangEdit
            {...dismissed}
            choices={[{ ...firstChoice, requestKey: "second-page" }]}
        />,
    );
    expect(button("Retry restore Hideout")).toBeTruthy();
    again.unmount();
    render(
        <GangEdit
            {...dismissed}
            choices={[
                {
                    ...firstChoice,
                    requestKey: "fresh",
                    dismissal: "second-hideout",
                },
            ]}
        />,
    );
    fireEvent.click(button("Restore Hideout"));
    await screen.findByText("No dismissed gang choices.");
    expect(Object.fromEntries(fetch.mock.calls[1][1].body)).toMatchObject({
        request_key: "fresh",
        dismissal: "second-hideout",
    });
});

it("restores a choice and focuses the next available action", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            response({
                outcome: "completed",
                requestKey: "key1",
                panel: { ...dismissed, choices: [lastChoice] },
            }),
        )
        .mockResolvedValueOnce(
            response({
                outcome: "completed",
                requestKey: "key2",
                panel: { ...dismissed, choices: [] },
            }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...dismissed} />);
    fireEvent.click(button("Restore Hideout"));
    await waitFor(() =>
        expect(document.activeElement).toBe(button("Restore Rival")),
    );
    expect(screen.queryByText("Hideout")).toBeNull();
    expect(fetch.mock.calls[0][0]).toBe(firstChoice.restoreHref);
    expect(Object.fromEntries(fetch.mock.calls[0][1].body)).toMatchObject({
        panel: "dismissed",
        request_key: "key1",
        dismissal: "first-hideout",
        back: action + "?tab=dismissed",
    });
    fireEvent.click(button("Restore Rival"));
    const empty = await screen.findByText("No dismissed gang choices.");
    expect(document.activeElement?.contains(empty)).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(2);
});

it("keeps both editors mounted across tab changes and history", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(response(props))
        .mockResolvedValueOnce(response(dismissed));
    vi.stubGlobal("fetch", fetch);
    history.replaceState(null, "", action);
    render(<GangEdit {...general} />);
    edit(nameInput(), "First draft");
    edit(budgetInput(), "0");
    tab("Notes and Lore");
    edit(await screen.findByRole("textbox", { name: "Notes" }), "Rich draft");
    tab("Dismissed choices");
    await screen.findByText("Rival");
    expect(location.search).toBe("?tab=dismissed");
    tab("General");
    expect(nameInput().value).toBe("First draft");
    expect(budgetInput().value).toBe("0");
    tab("Notes and Lore");
    expect(screen.getByRole("textbox", { name: "Notes" })).toHaveProperty(
        "value",
        "Rich draft",
    );
    history.replaceState(null, "", action);
    window.dispatchEvent(new PopStateEvent("popstate"));
    await waitFor(() => expect(nameInput().value).toBe("First draft"));
    expect(fetch).toHaveBeenCalledTimes(2);
});

it("requires review before saving a competing draft and keeps the newer budget", async () => {
    const current = { ...general, budget: "2000", revision: "newer" };
    const fetch = vi.fn().mockResolvedValueOnce(
        response(
            {
                code: "revision_conflict",
                previousRevision: "first",
                current,
                errors: { __all__: ["Settings changed."] },
            },
            409,
        ),
    );
    vi.stubGlobal("fetch", fetch);
    render(<GangEdit {...general} />);
    edit(nameInput(), "My draft");
    fireEvent.click(button("Save changes"));
    await screen.findByRole("region", { name: "Saved settings" });
    expect(nameInput().matches(":disabled")).toBe(true);
    fireEvent.click(button("Review my edits"));
    expect(nameInput().value).toBe("My draft");
    expect(document.activeElement).toBe(nameInput());
    expect(budgetInput().value).toBe("2000");
    expect(fetch).toHaveBeenCalledTimes(1);
});

it("retries the same General change after a reload with a new CSRF token", async () => {
    const saved = { ...general, name: "The Locks", revision: "second" };
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("Offline"))
        .mockResolvedValueOnce(
            response({
                previousRevision: "first",
                message: "Already saved.",
                form: saved,
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const view = render(<GangEdit {...general} />);
    edit(nameInput(), "The Locks");
    fireEvent.click(button("Save changes"));
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    render(<GangEdit {...saved} csrfToken="fresh" />);
    expect(nameInput().matches(":disabled")).toBe(true);
    fireEvent.click(button("Retry save"));
    await screen.findByRole("button", { name: "Save changes" });
    expect(Object.fromEntries(fetch.mock.calls[1][1].body)).toEqual({
        ...Object.fromEntries(fetch.mock.calls[0][1].body),
        csrfmiddlewaretoken: "fresh",
    });
    expect(nameInput().matches(":disabled")).toBe(false);
});

it("unlocks a rejected budget only for the matching revision", async () => {
    const errors = { starting_credits: ["Too low."] };
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("Lost refusal"))
        .mockResolvedValueOnce(
            response(
                { errors, previousRevision: "other", terminal: true },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response(
                { errors, previousRevision: "first", terminal: true },
                422,
            ),
        )
        .mockResolvedValueOnce(
            response({
                message: "Saved.",
                previousRevision: "first",
                form: { ...general, budget: "1250", revision: "next" },
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const view = render(<GangEdit {...general} />);
    edit(budgetInput(), "99");
    fireEvent.click(button("Save changes"));
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    render(<GangEdit {...general} csrfToken="fresh" />);
    fireEvent.click(button("Retry save"));
    await screen.findByText(/The earlier save is still unconfirmed/);
    expect(budgetInput().matches(":disabled")).toBe(true);
    fireEvent.click(button("Retry save"));
    await screen.findByRole("button", { name: "Save changes" });
    expect(budgetInput().matches(":disabled")).toBe(false);
    expect(budgetInput().getAttribute("aria-invalid")).toBe("true");
    edit(budgetInput(), "1250");
    fireEvent.click(button("Save changes"));
    await waitFor(() => expect(fetch).toHaveBeenCalledTimes(4));
    expect(fetch.mock.calls[3][1].body.get("starting_credits")).toBe("1250");
});

it("preserves edits from both tabs after recovering a conflict on reload", async () => {
    const current = {
        ...general,
        revision: "next",
        wealth: 1300,
        budget: "1300",
        credits: 660,
    };
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("Lost conflict"))
        .mockResolvedValueOnce(
            response(
                {
                    code: "revision_conflict",
                    previousRevision: "first",
                    current,
                    errors: { __all__: ["Settings changed."] },
                },
                409,
            ),
        );
    vi.stubGlobal("fetch", fetch);
    const view = render(<GangEdit {...general} />);
    edit(nameInput(), "New name");
    fireEvent.click(button("Save changes"));
    await screen.findByRole("button", { name: "Retry save" });
    view.unmount();
    render(<GangEdit {...current} />);
    fireEvent.click(button("Retry save"));
    fireEvent.click(
        await screen.findByRole("button", { name: "Review my edits" }),
    );
    expect(nameInput().value).toBe("New name");
    expect(budgetInput().value).toBe("1300");
    expect(budgetInput().matches(":disabled")).toBe(false);
});
