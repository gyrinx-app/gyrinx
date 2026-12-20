import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { model, props } from "../../test/crew";
import { card } from "../../test/modelCard";
import { captureSuccessToasts } from "../../test/toasts";
import { CrewScreens } from "./CrewScreens";
import type { CrewSheetProps } from "./CrewSheet";
import type { CrewWorkflowProps } from "./CrewWorkflow";

const cards = "/crew/cards/";
const start = props();

function editor(revision = 2, role = "out"): CrewWorkflowProps {
    const page = props([
        model("a", "Mara", "reserve"),
        model("b", "Nell", role),
    ]);
    page.values.revision = String(revision);
    page.values.request_key = "key-" + revision;
    page.current.revision = revision;
    return {
        ...page,
        kind: "editor",
        sheetHref: cards,
        revision,
        confirmed: false,
    };
}

function sheet(revision = 3): CrewSheetProps {
    return {
        kind: "cards",
        campaignName: start.campaignName,
        campaignUrl: start.campaignUrl,
        battleName: start.battleName,
        battleUrl: start.battleUrl,
        battleDate: "2 December 2026",
        gangName: start.gangName,
        revision,
        confirmed: true,
        sheetHref: cards,
        editorHref: start.action,
        displayHref: start.displayHref,
        recoveryKey: start.recoveryKey,
        starting: [],
        startingRating: 0,
        reserveRating: 120,
        reserves: [
            {
                id: "a",
                name: "Mara",
                cardName: "Long range",
                source: "Chosen",
                cardSource: "chosen",
                override: false,
                missingEquipment: false,
                pets: [],
                model: {
                    card: {
                        ...card,
                        name: "Mara",
                        details: [],
                        stored: {
                            ...card.stored,
                            id: "a",
                            renameHref: "",
                            statusHref: "",
                            modelCardsHref: "",
                        },
                    },
                    notes: ["Cover the gate."],
                    lore: [],
                },
            },
        ],
    };
}

const json = (value: unknown, status = 200) => Response.json(value, { status });
function receipt(action = "draft", revision = 3) {
    return {
        requestKey: "key-" + (revision - 1),
        message:
            action === "draw"
                ? "Draw saved."
                : action === "save"
                  ? "Crew saved."
                  : "Crew draft saved.",
        nextUrl: action === "save" ? cards : start.action,
        newer: false,
        readOnly: false,
        acknowledged: {
            revision,
            action,
            drawn: action === "draw" ? ["Nell"] : [],
            selections: [],
        },
    };
}
function network(...results: unknown[]) {
    const api =
        vi.fn<(url: string, options: RequestInit) => Promise<Response>>();
    for (const result of results) {
        if (result instanceof Error) api.mockRejectedValueOnce(result);
        else
            api.mockResolvedValueOnce(
                result instanceof Response ? result : json(result),
            );
    }
    vi.stubGlobal("fetch", api);
    return api;
}
function writes(api: ReturnType<typeof network>) {
    return api.mock.calls
        .filter(([, init]) => init.method === "POST")
        .map(([, init]) => init.body as URLSearchParams);
}
const title = document.title;
function open(page: CrewWorkflowProps | CrewSheetProps = editor()) {
    history.replaceState(null, "", page.kind === "cards" ? cards : page.action);
    render(<CrewScreens {...page} />);
    return userEvent.setup();
}
const search = () =>
    screen.getByPlaceholderText("Find a model") as HTMLInputElement;
const button = (name: string) => screen.getByRole("button", { name });
const link = (name: string) => screen.getByRole("link", { name });
const save = () => button("Save crew");
const draft = () => button("Save draft");
const draw = () => button("Draw and save draft");
const select = (name: string) =>
    screen.getByRole("checkbox", {
        name: "Select " + name,
    }) as HTMLInputElement;
async function pop(path: string) {
    await act(async () => {
        history.replaceState(null, "", path);
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
}

afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
    history.replaceState(null, "", "/");
    document.title = title;
});

test("keeps the filter and shows the chosen names after a draw", async () => {
    const toasts = captureSuccessToasts();
    const api = network(receipt("draw"), editor(3, "reserve"));
    const user = open();
    await user.type(search(), "mar");
    await user.selectOptions(screen.getByLabelText("Draw into"), "reserve");
    await user.click(draw());
    await screen.findByText("Drawn models: Nell.");
    expect(search().value).toBe("mar");
    expect(document.activeElement).toBe(draw());
    expect(screen.queryByLabelText("Select Nell")).toBeNull();
    expect(toasts).toEqual(["Draw saved."]);
    expect(writes(api)[0].get("random_role")).toBe("reserve");
    expect(writes(api)[0].get("action")).toBe("draw");
    expect(writes(api)[0].get("role_b")).toBe("out");
    expect(api.mock.calls[1][0]).toBe(start.displayHref);
    expect(location.pathname).toBe(start.action);
    await user.clear(search());
    expect(select("Nell").checked).toBe(true);
    expect(
        (screen.getByLabelText("Draw into") as HTMLSelectElement).value,
    ).toBe("reserve");
});

test("saves successive drafts with fresh keys and the current revision", async () => {
    const toasts = captureSuccessToasts();
    const api = network(
        receipt(),
        editor(3, "starting"),
        receipt("draft", 4),
        editor(4),
    );
    const user = open();
    await user.click(select("Nell"));
    await user.click(draft());
    await screen.findByText(/Revision 3/);
    expect(document.activeElement).toBe(draft());
    await user.click(select("Nell"));
    await user.click(draft());
    await screen.findByText(/Revision 4/);
    expect(
        writes(api).map((body) =>
            ["request_key", "revision", "role_b"].map((key) => body.get(key)),
        ),
    ).toEqual([
        ["key-2", "2", "starting"],
        ["key-3", "3", "out"],
    ]);
    expect(select("Nell").checked).toBe(false);
    expect(toasts).toEqual(["Crew draft saved.", "Crew draft saved."]);
    expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
});

test("confirms the crew and returns to the filtered editor", async () => {
    const api = network(
        receipt("save"),
        sheet(),
        editor(3),
        sheet(),
        editor(3),
    );
    const toasts = captureSuccessToasts();
    const user = open();
    await user.type(search(), "mara");
    await user.click(save());
    await screen.findByText("Long range");
    expect(location.pathname).toBe(cards);
    expect(toasts).toEqual(["Crew saved."]);
    expect(link("Print").getAttribute("href")).toBe(cards + "?print=1");
    expect(api.mock.calls[1][1].headers).toMatchObject({
        Accept: "application/json",
    });
    await user.click(screen.getByRole("tab", { name: "Notes" }));
    expect(screen.getByText("Cover the gate.")).toBeTruthy();
    await user.click(link("Edit crew"));
    await screen.findByPlaceholderText("Find a model");
    expect(search().value).toBe("mara");
    expect(location.pathname).toBe(start.action);
    await pop(cards);
    await screen.findByText("Long range");
    await pop(start.action);
    await screen.findByPlaceholderText("Find a model");
    expect(search().value).toBe("mara");
    expect(writes(api)).toHaveLength(1);
});

test("edits and saves from a direct card link", async () => {
    const api = network(
        { ...editor(3), confirmed: true },
        receipt("draft", 4),
        editor(4, "starting"),
    );
    const user = open(sheet());
    await user.click(link("Edit crew"));
    await screen.findByPlaceholderText("Find a model");
    expect(link("View saved crew").getAttribute("href")).toBe(cards);
    await user.click(select("Nell"));
    await user.click(draft());
    await screen.findByText(/Revision 4/);
    expect(link("View draft").getAttribute("href")).toBe(cards);
    expect(writes(api)[0].get("request_key")).toBe("key-3");
    expect(writes(api)[0].get("role_b")).toBe("starting");
    expect(writes(api)[0].get("role_a")).toBe("reserve");
});

test.each([
    ["offline", new Error("offline")],
    ["expired", json({}, 401)],
    ["old revision", editor(2)],
    ["older bundle", new Response("<html></html>")],
    ["wrong actor", { ...editor(3), recoveryKey: "another-user" }],
    ["wrong url", { ...editor(3), action: "/another/" }],
    ["wrong roster", { ...editor(3), models: [{}] }],
    [
        "reused key",
        { ...editor(3), values: { ...editor(3).values, request_key: "key-2" } },
    ],
])(
    "retries only the read after a saved draw when the response is %s",
    async (_, failure) => {
        const toasts = captureSuccessToasts();
        const api = network(receipt("draw"), failure, editor(3, "starting"));
        const user = open();
        await user.click(draw());
        const retry = await screen.findByRole("button", {
            name: "Retry loading crew",
        });
        expect(
            screen.getByText(/Draw saved. Drawn models: Nell./),
        ).toBeTruthy();
        expect((save() as HTMLButtonElement).disabled).toBe(true);
        expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
        fireEvent.submit(document.querySelector("form")!);
        await user.click(retry);
        await screen.findByText(/Revision 3/);
        expect(api.mock.calls.map(([url]) => url)).toEqual([
            start.commandHref,
            start.displayHref,
            start.displayHref,
        ]);
        expect(writes(api)).toHaveLength(1);
        expect(toasts).toEqual(["Draw saved."]);
        expect(select("Nell").checked).toBe(true);
    },
);

test("keeps a confirmed save separate from a bad card read", async () => {
    const api = network(
        receipt("save"),
        { ...sheet(), reserves: [{ ...sheet().reserves[0], model: {} }] },
        sheet(),
    );
    const user = open();
    await user.click(save());
    await user.click(
        await screen.findByRole("button", { name: "Retry loading crew" }),
    );
    await screen.findByText("Long range");
    expect(location.pathname).toBe(cards);
    expect(writes(api)).toHaveLength(1);
});

test("recovers the exact draw after a lost or mismatched response", async () => {
    const api = network(
        new Error("network"),
        { ...receipt("draw"), requestKey: "wrong" },
        receipt("draw"),
        editor(3, "starting"),
    );
    const user = open();
    await user.click(draw());
    await user.click(await screen.findByRole("button", { name: "Retry draw" }));
    expect(sessionStorage.getItem(start.recoveryKey)).toBeTruthy();
    await user.click(button("Retry draw"));
    await screen.findByText("Drawn models: Nell.");
    const bodies = writes(api).map((body) => body.toString());
    expect(bodies).toEqual([bodies[0], bodies[0], bodies[0]]);
    expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
});

test("surfaces hidden invalid fields and counts them beside save", async () => {
    const api = network(
        json(
            {
                code: "invalid",
                errors: {
                    card_b: ["Choose another set."],
                    random_count: ["Enter a number."],
                },
            },
            422,
        ),
    );
    const user = open();
    await user.click(select("Nell"));
    await user.type(search(), "mar");
    await user.click(draw());
    const summary = await screen.findByRole("alert", { name: "Form issues" });
    expect(summary.textContent).toContain("Please fix 2 issues in the form.");
    expect(screen.getByText("Choose another set.")).toBeTruthy();
    expect(screen.getByText("Enter a number.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Sign in again" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Reload page" })).toBeNull();
    await user.selectOptions(
        screen.getByLabelText("Equipment set for Nell"),
        "short",
    );
    expect(summary.textContent).toContain("Please fix 1 issue in the form.");
    expect(screen.queryByLabelText("Select Nell")).toBeNull();
    await user.type(screen.getByLabelText("Number"), "2");
    expect(screen.queryByRole("alert", { name: "Form issues" })).toBeNull();
    expect(writes(api)).toHaveLength(1);
});

test("shows a later crew without implying that the old save selected it", async () => {
    const api = network(receipt("draw"), editor(5));
    const user = open();
    await user.click(draw());
    await screen.findByText(/latest revision/);
    expect(select("Nell").checked).toBe(false);
    expect(screen.getByText(/Drawn models: Nell/)).toBeTruthy();
    expect(writes(api)).toHaveLength(1);
});

test("reviews the current roster without resending a historical save", async () => {
    const api = network({ ...receipt("draft"), newer: true }, editor(6));
    const user = open();
    await user.click(draft());
    await user.click(
        await screen.findByRole("link", { name: "Review current crew" }),
    );
    await screen.findByText(/Revision 6/);
    expect(api.mock.calls[1][0]).toBe(start.displayHref + "?recover=1");
    expect(writes(api)).toHaveLength(1);
});

test("retains edits when viewing a draft and blocks a stale return", async () => {
    const api = network(
        { ...sheet(2), confirmed: false },
        editor(),
        sheet(3),
        editor(3),
        editor(3),
    );
    const user = open();
    await user.click(select("Nell"));
    await user.click(link("View draft"));
    await user.click(await screen.findByRole("link", { name: "Edit crew" }));
    await screen.findByText(/editing your unsaved changes/);
    expect(select("Nell").checked).toBe(true);
    await user.click(link("View draft"));
    await user.click(await screen.findByRole("link", { name: "Edit crew" }));
    await screen.findByText(/The saved crew is now revision/);
    expect((save() as HTMLButtonElement).disabled).toBe(true);
    await user.click(button("Review current crew"));
    await waitFor(() =>
        expect((save() as HTMLButtonElement).disabled).toBe(false),
    );
    expect(select("Nell").checked).toBe(false);
    expect(writes(api)).toHaveLength(0);
});

test("keeps read-only cards, missing selections and pets visible without edit controls", () => {
    const read = sheet();
    const line = read.reserves[0];
    line.pets = [
        { ...line.model!, card: { ...line.model!.card, name: "Fang" } },
    ];
    read.starting = [
        { ...line, id: "b", model: null, pets: [], name: "Retired" },
    ];
    line.missingEquipment = true;
    open({ ...read, editorHref: "", displayHref: "", recoveryKey: "" });
    expect(screen.queryByRole("link", { name: "Edit crew" })).toBeNull();
    expect(screen.getByText("Fang")).toBeTruthy();
    expect(screen.getByText(/no longer on the roster/)).toBeTruthy();
    expect(screen.getByText(/omits saved equipment/)).toBeTruthy();
    expect(link("Print")).toBeTruthy();
});

test("cancels a failed sheet read without disturbing unsaved selections", async () => {
    const api = network(
        new Error("offline"),
        receipt("draft"),
        editor(3, "starting"),
    );
    const user = open();
    await user.click(select("Nell"));
    await user.click(link("View draft"));
    await user.click(await screen.findByRole("button", { name: "Cancel" }));
    expect(select("Nell").checked).toBe(true);
    expect(location.pathname).toBe(start.action);
    await user.click(draft());
    await screen.findByText(/Revision 3/);
    expect(writes(api)[0].get("role_b")).toBe("starting");
});

test("blocks a second save until the fresh draft arrives", async () => {
    const api = network(receipt());
    let provide: (value: Response) => void;
    api.mockImplementationOnce(
        () =>
            new Promise((resolve) => {
                provide = resolve;
            }),
    );
    const user = open();
    await user.click(draft());
    await screen.findByText(/Loading saved crew/);
    fireEvent.submit(document.querySelector("form")!);
    await user.click(save());
    await pop(cards);
    expect(location.pathname).toBe(start.action);
    expect(writes(api)).toHaveLength(1);
    await act(async () => provide(json(editor(3))));
    await screen.findByText(/Revision 3/);
    expect((save() as HTMLButtonElement).disabled).toBe(false);
});

test("does not reopen the editor on a read-only acknowledgement", async () => {
    const api = network({ ...receipt(), readOnly: true });
    const user = open();
    await user.click(draft());
    await screen.findByText(/This crew is archived/);
    expect(screen.queryByRole("button", { name: "Save crew" })).toBeNull();
    expect(api).toHaveBeenCalledTimes(1);
});
