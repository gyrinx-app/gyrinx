import {
    cleanup,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import { beforeEach, afterEach, expect, test, vi } from "vitest";
import { GangTactics, type GangTacticsProps } from "./GangTactics";

const props: GangTacticsProps = {
    cards: [
        {
            pk: "one",
            name: "Chem Queen",
            table_name: "Escher",
            dice_label: "D6",
            roll: 3,
            notes: "",
            notes_content: [],
            notes_revision: 0,
            timing: "",
            effect: "",
            reference: "Book · Page 42",
            tableKey: "escher",
        },
    ],
    yours: true,
    revision: "initial",
    toGenerate: 0,
    tableChoices: [
        {
            value: "escher",
            label: "Escher (D6)",
            description: "6 tactics.",
            checked: true,
            full: false,
        },
    ],
    count: "1",
    errors: {},
    csrfToken: "token",
    rollUrl: "/tactics/",
    batchUrl: "/tactics/batch/",
    notesUrl: "/tactics/TACTIC/notes/",
    notesActor: "owner",
    bonusChoices: [
        {
            value: "universal",
            label: "Universal (D66)",
            description: "18 tactics.",
            checked: true,
            full: false,
        },
        {
            value: "goliath",
            label: "Goliath (D6)",
            description: "6 tactics.",
            checked: false,
            full: false,
        },
    ],
    bonusUrl: "/tactics/bonus/",
    printView: false,
    initialLayout: "grid",
};
beforeEach(() => {
    vi.stubGlobal(
        "ResizeObserver",
        class {
            observe() {}
            disconnect() {}
        },
    );
    vi.stubGlobal("matchMedia", () => ({
        matches: false,
        addEventListener() {},
        removeEventListener() {},
    }));
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
        configurable: true,
        value() {
            this.setAttribute("open", "");
        },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
        configurable: true,
        value() {
            this.removeAttribute("open");
        },
    });
});
afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
});
function open(kind: "delete" | "reroll") {
    render(<GangTactics {...props} />);
    fireEvent.click(
        screen.getByRole("checkbox", { name: "Select Chem Queen" }),
    );
    fireEvent.click(
        screen.getByRole("button", { name: "Gang tactics actions" }),
    );
    fireEvent.click(
        screen.getByRole("menuitem", {
            name: kind === "delete" ? "Delete" : "Re-roll",
        }),
    );
    return screen.getByRole("dialog");
}
test("cancel closes the React dialog without a request", () => {
    const fetch = vi.fn();
    vi.stubGlobal("fetch", fetch);
    const dialog = open("delete");
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(fetch).not.toHaveBeenCalled();
});
test("delete submits CSRF and selection and updates the collection in place", async () => {
    const fetch = vi.fn().mockResolvedValue(
        new Response(
            JSON.stringify({
                cards: [],
                toGenerate: 1,
                tableChoices: props.tableChoices,
                message: "Deleted 1 gang tactic.",
            }),
            { headers: { "Content-Type": "application/json" } },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    const dialog = open("delete");
    fireEvent.click(within(dialog).getByRole("button", { name: /^Delete$/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(
        screen.getByText("No gang tactics yet.", { exact: false }),
    ).toBeTruthy();
    const [, request] = fetch.mock.calls[0];
    expect(request.headers["X-CSRFToken"]).toBe("token");
    expect(request.body.getAll("selected")).toEqual(["one"]);
    expect(request.body.get("confirmed")).toBe("yes");
});
test("reroll retains the dialog and current cards after a server refusal", async () => {
    vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
            new Response(
                JSON.stringify({
                    error: "Choose an available gang tactics set.",
                }),
                {
                    status: 400,
                    headers: { "Content-Type": "application/json" },
                },
            ),
        ),
    );
    const dialog = open("reroll");
    fireEvent.click(within(dialog).getByRole("button", { name: /^Re-roll$/ }));
    await waitFor(() =>
        expect(within(dialog).getByRole("alert").textContent).toBe(
            "Choose an available gang tactics set.",
        ),
    );
    expect(screen.getByRole("checkbox", { name: "Chem Queen" })).toBeTruthy();
});

test("the reference-only disclaimer follows the cards, and only when there are cards", () => {
    const disclaimer =
        "All text is provided for reference only. Please consult the official Necromunda Skirmish books/journals for official wording.";
    const view = render(<GangTactics {...props} />);
    expect(screen.getByText(disclaimer)).toBeTruthy();
    view.unmount();
    render(<GangTactics {...props} cards={[]} />);
    expect(screen.queryByText(disclaimer)).toBeNull();
});

test("re-rolling several cards asks for one set and sends it", async () => {
    const fetch = vi.fn().mockResolvedValue(
        new Response(
            JSON.stringify({
                cards: [],
                toGenerate: 0,
                tableChoices: [],
                message: "Re-rolled 2 gang tactics.",
            }),
            { headers: { "Content-Type": "application/json" } },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    const two: GangTacticsProps = {
        ...props,
        cards: [
            props.cards[0],
            {
                ...props.cards[0],
                pk: "two",
                name: "Crossfire",
                table_name: "Universal",
                tableKey: "universal",
            },
        ],
        tableChoices: [
            ...props.tableChoices,
            {
                value: "universal",
                label: "Universal (D66)",
                description: "18 tactics.",
                checked: false,
                full: false,
            },
        ],
    };
    render(<GangTactics {...two} />);
    fireEvent.click(screen.getByRole("button", { name: /^All$/ }));
    fireEvent.click(
        screen.getByRole("button", { name: "Gang tactics actions" }),
    );
    fireEvent.click(screen.getByRole("menuitem", { name: /Re-roll/ }));
    const dialog = screen.getByRole("dialog");
    const set = within(dialog).getByLabelText(
        "Re-roll all selected cards from",
    );
    expect((set as HTMLSelectElement).value).toBe("escher");
    fireEvent.change(set, { target: { value: "universal" } });
    fireEvent.click(within(dialog).getByRole("button", { name: /^Re-roll$/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const [, request] = fetch.mock.calls[0];
    expect(request.body.getAll("selected").sort()).toEqual(["one", "two"]);
    expect(request.body.get("table")).toBe("universal");
});

test("one remaining draw submits one tactic without offering a quantity choice", () => {
    const view = render(<GangTactics {...props} toGenerate={1} />);
    expect(
        screen.queryByRole("spinbutton", { name: "Number to roll" }),
    ).toBeNull();
    const roll = screen.getByRole("button", {
        name: "Roll 1 tactic",
    }) as HTMLButtonElement;
    expect(new FormData(roll.form!).get("count")).toBe("1");
    view.rerender(<GangTactics {...props} toGenerate={3} key="several" />);
    const count = screen.getByRole("spinbutton", {
        name: "Number to roll",
    }) as HTMLInputElement;
    expect(count.min).toBe("1");
    expect(count.max).toBe("3");
    fireEvent.change(count, { target: { value: "2" } });
    expect(new FormData(count.form!).get("count")).toBe("2");
});

test("zoom buttons step the slider and stop at either end", () => {
    render(<GangTactics {...props} />);
    const slider = screen.getByRole("slider", { name: "Card size" });
    const zoomIn = screen.getByRole("button", {
        name: "Zoom in",
    }) as HTMLButtonElement;
    const zoomOut = screen.getByRole("button", {
        name: "Zoom out",
    }) as HTMLButtonElement;
    fireEvent.click(zoomIn);
    expect(slider.getAttribute("aria-valuetext")).toBe("4 cards across");
    fireEvent.click(zoomIn);
    expect(zoomIn.disabled).toBe(true);
    fireEvent.click(zoomOut);
    expect(slider.getAttribute("aria-valuetext")).toBe("4 cards across");
    fireEvent.change(slider, { target: { value: "3" } });
    expect(zoomOut.disabled).toBe(true);
    expect(zoomIn.disabled).toBe(false);
    fireEvent.click(zoomIn);
    expect(slider.getAttribute("aria-valuetext")).toBe("6 cards across");
});

test("selection enables card actions and changes which cards print", () => {
    const openWindow = vi.fn();
    vi.stubGlobal("open", openWindow);
    render(<GangTactics {...props} />);
    const menu = screen.getByRole("button", {
        name: "Gang tactics actions",
    }) as HTMLButtonElement;
    expect(menu.disabled).toBe(true);
    fireEvent.click(menu);
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Print" }));
    expect(
        new URL(openWindow.mock.lastCall![0]).searchParams.getAll("selected"),
    ).toEqual([]);
    fireEvent.click(screen.getByRole("button", { name: "All" }));
    expect(menu.disabled).toBe(false);
    fireEvent.click(screen.getByRole("button", { name: "Print" }));
    expect(
        new URL(openWindow.mock.lastCall![0]).searchParams.getAll("selected"),
    ).toEqual(["one"]);
    fireEvent.click(screen.getByRole("button", { name: "None" }));
    expect(menu.disabled).toBe(true);
    expect(screen.getByRole("button", { name: "Print" })).toBeTruthy();
});

test("generate bonus card draws from any set and shows the new cards", async () => {
    const fetch = vi.fn().mockResolvedValue(
        new Response(
            JSON.stringify({
                cards: [
                    {
                        ...props.cards[0],
                        pk: "bonus",
                        name: "Ironhide",
                        table_name: "Goliath",
                        tableKey: "goliath",
                        bonus: true,
                    },
                ],
                toGenerate: 0,
                tableChoices: props.tableChoices,
                bonusChoices: props.bonusChoices,
                message: "Drew 1 bonus card: Ironhide.",
            }),
            { headers: { "Content-Type": "application/json" } },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    render(<GangTactics {...props} />);
    fireEvent.click(
        screen.getByRole("button", { name: "Generate bonus card" }),
    );
    const dialog = screen.getByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("Draw from"), {
        target: { value: "goliath" },
    });
    fireEvent.change(within(dialog).getByLabelText("Number to draw"), {
        target: { value: "2" },
    });
    fireEvent.click(within(dialog).getByRole("button", { name: /^Draw$/ }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    const [url, request] = fetch.mock.calls[0];
    expect(url).toBe("/tactics/bonus/");
    expect(request.body.get("table")).toBe("goliath");
    expect(request.body.get("count")).toBe("2");
    expect(screen.getByText("Bonus")).toBeTruthy();
});

test("rolling updates the collection and preserves the zoom control", async () => {
    const newCard = { ...props.cards[0], pk: "second", name: "Counter-attack" };
    const fetch = vi.fn().mockResolvedValue(
        new Response(
            JSON.stringify({
                ...props,
                cards: [...props.cards, newCard],
                revision: "next",
                toGenerate: 1,
                message: "Rolled 1 Gang Tactic: Counter-attack.",
            }),
            { headers: { "Content-Type": "application/json" } },
        ),
    );
    vi.stubGlobal("fetch", fetch);
    render(<GangTactics {...props} toGenerate={2} />);
    const zoom = screen.getByRole("slider", { name: "Card size" });
    fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    fireEvent.click(screen.getByRole("button", { name: "Roll" }));
    const edit = screen.getByRole<HTMLButtonElement>("button", {
        name: "Add notes for Chem Queen",
    });
    expect(edit.disabled).toBe(true);
    fireEvent.click(edit);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(
        await screen.findByRole("heading", { name: newCard.name }),
    ).toBeTruthy();
    const [url, request] = fetch.mock.calls[0];
    expect(url).toBe(props.rollUrl);
    expect(Object.fromEntries(request.body)).toEqual({
        table: "escher",
        how: "some",
        count: "1",
        revision: "initial",
    });
    expect(screen.getByRole("slider", { name: "Card size" })).toBe(zoom);
    expect(zoom.getAttribute("aria-valuetext")).toBe("4 cards across");
});

function editNote() {
    render(<GangTactics {...props} />);
    fireEvent.click(
        screen.getByRole("button", { name: "Add notes for Chem Queen" }),
    );
    const field = screen.getByRole<HTMLTextAreaElement>("textbox", {
        name: "Card notes",
    });
    fireEvent.change(field, { target: { value: "My draft" } });
    fireEvent.click(screen.getByRole("button", { name: "Save notes" }));
    return field;
}

test("saves a note in place and restores focus to its card", async () => {
    const fetch = vi.fn().mockResolvedValue(
        Response.json({
            notes: "My draft",
            revision: 1,
            content: ["My draft"],
        }),
    );
    vi.stubGlobal("fetch", fetch);
    editNote();
    await waitFor(() => {
        expect(screen.queryByRole("dialog")).toBeNull();
        expect(document.activeElement).toBe(
            screen.getByRole("button", { name: "Edit notes for Chem Queen" }),
        );
    });
    expect(screen.getByText("My draft")).toBeTruthy();
    const [url, request] = fetch.mock.calls[0];
    expect(url).toBe("/tactics/one/notes/");
    expect(request.body.get("revision")).toBe("0");
    expect(request.body.get("notes")).toBe("My draft");
});

test.each([
    new Response("Login page"),
    Response.json({}),
    new Response(null, { status: 401 }),
])("an unconfirmed save keeps the draft", async (response) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(response));
    const field = editNote();
    await screen.findByRole("alert");
    expect(field.value).toBe("My draft");
    expect(screen.getByRole("dialog")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
});

test("a stale note needs explicit replacement and sends the reviewed revision", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { notes: "Other note", revision: 1, content: ["Other note"] },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({
                notes: "My draft",
                revision: 2,
                content: ["My draft"],
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const field = editNote();
    await within(screen.getByRole("dialog")).findByText("Other note");
    expect(field.value).toBe("My draft");
    fireEvent.click(
        screen.getByRole("button", { name: "Replace saved notes" }),
    );
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(fetch.mock.calls[1][1].body.get("revision")).toBe("1");
});

test("the owner can try a suggestion and restore an unsaved note", () => {
    const card = {
        ...props.cards[0],
        timing: "Round <two>",
        effect: "Keep the marker.",
    };
    render(<GangTactics {...props} cards={[card]} />);
    fireEvent.click(
        screen.getByRole("button", { name: "Add notes for Chem Queen" }),
    );
    fireEvent.change(screen.getByRole("textbox", { name: "Card notes" }), {
        target: { value: "My own reminder" },
    });
    fireEvent.click(
        screen.getByRole("button", { name: "Use suggested summary" }),
    );
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Card notes" })
            .value,
    ).toContain("Round &lt;two&gt;");
    fireEvent.click(screen.getByRole("button", { name: "Restore my notes" }));
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Card notes" })
            .value,
    ).toBe("My own reminder");
});
