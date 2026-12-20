import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { ModelScreens } from "./ModelScreens";
import {
    allScreens,
    allGear,
    optionsPage,
    optionsHref,
    here,
    json,
} from "./fixtures";
import type { FighterEditProps } from "./types";

beforeEach(() => {
    sessionStorage.clear();
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
});
afterEach(() => {
    vi.unstubAllGlobals();
    history.replaceState({}, "", "/");
});

type Action = "rename" | "rating" | "status" | "ransom";
type Tab = "Edit" | "Equip" | "Options";

const card = {
    ...allScreens.card,
    stored: {
        ...allScreens.card.stored,
        renameHref: here + "?rename=vex",
        baseRatingHref: "/n26/fighters/vex/rating/",
        statusHref: allScreens.gangHref + "?status=vex&back=edit",
    },
};
const ransom = {
    ...card,
    stored: {
        ...card.stored,
        status: "ransomed",
        statusLabel: "Ransomed",
        statusHref: allScreens.gangHref + "?ransom=vex&back=edit",
    },
};
const rename = {
    review: "original-name",
    name: "Vex",
    value: "Vex",
    errors: [],
    actionUrl: "/n26/fighters/vex/rename/?back=edit",
};
const rating = {
    review: "original-rating",
    value: "35",
    errors: [],
    formErrors: [],
    description: "",
    defaultRating: 35,
    hasOverride: false,
    actionUrl: "/n26/fighters/vex/rating/",
};
function editor(kind: Action): FighterEditProps {
    const headline = {
        revision: "signed",
        title: "Change status",
        lead: "Choose a result.",
    };
    return {
        ...allScreens,
        card: kind === "ransom" ? ransom : card,
        renameDialog: kind === "rename" ? rename : null,
        ratingDialog: kind === "rating" ? rating : null,
        statusDialog:
            kind === "status"
                ? {
                      ...headline,
                      kind,
                      action: "/n26/fighters/vex/status/?back=edit",
                      current: "active",
                      kitDefault: null,
                      statuses: [
                          { value: "active", label: "Active" },
                          { value: "recovery", label: "In Recovery" },
                      ],
                  }
                : kind === "ransom"
                  ? {
                        ...headline,
                        kind,
                        action: "/n26/fighters/vex/ransom/?back=edit",
                        amounts: [20, 30],
                        payees: [{ value: "next", label: "Rivals" }],
                    }
                  : null,
    };
}

const display = (page: unknown) => json({ page });
const name = () =>
    screen.getByRole<HTMLInputElement>("textbox", { name: "Name" });
const link = (label: string) => screen.getByRole("link", { name: label });
const button = (label: string) =>
    within(screen.getByRole("dialog")).getByRole("button", { name: label });
const blade = () =>
    screen.getByRole<HTMLInputElement>("checkbox", { name: /Chainsword/ });
const notes = () =>
    screen.getByRole<HTMLInputElement>("textbox", { name: "Notes" });
const search = () => screen.getByRole<HTMLInputElement>("searchbox");
const price = () =>
    screen.getByRole<HTMLInputElement>("spinbutton", {
        name: "Price for Autogun",
    });
const set = (element: HTMLElement, value: string) =>
    fireEvent.change(element, { target: { value } });
const labels = {
    rename: "Rename Vex",
    rating: "Override Vex's base rating",
    status: "Active",
    ransom: "Ransomed",
};

function ok(body: URLSearchParams) {
    return json({
        requestKey: body.get("request_key"),
        revision: "saved",
        outcome: "completed",
        messages: [],
        message: "Change saved.",
    });
}

function setup(
    tab: Tab,
    kind: Action,
    afterSave?: (
        body: URLSearchParams,
        count: number,
    ) => Response | Promise<Response>,
    read?: (url: string, index: number) => Response | Promise<Response>,
) {
    const address = {
        Edit: here,
        Equip: allGear.listingHref,
        Options: optionsHref,
    }[tab];
    history.replaceState({}, "", address);
    const model = kind === "ransom" ? ransom : card;
    const page = (fresh: boolean) => {
        const updated =
            fresh && kind === "rename"
                ? { ...card, name: "Bastion" }
                : fresh && (kind === "status" || kind === "ransom")
                  ? {
                        ...card,
                        stored: {
                            ...card.stored,
                            status: "recovery",
                            statusLabel: "In Recovery",
                        },
                    }
                  : model;
        if (tab === "Options")
            return {
                ...optionsPage(fresh ? 2 : 1),
                card: updated,
                name: updated.name,
            };
        if (tab === "Equip")
            return {
                ...allGear,
                model: { ...allGear.model, name: updated.name, card: updated },
                requestKey: fresh ? "refreshed" : "before",
            };
        return {
            ...allScreens,
            name: updated.name,
            card: {
                ...updated,
                stored: { ...updated.stored, renameHref: rename.actionUrl },
            },
        };
    };
    const bodies: URLSearchParams[] = [];
    const gets: string[] = [];
    const request = vi.fn(async (path: string, init: RequestInit) => {
        const url = new URL(path, location.href);
        if (init.method === "POST") {
            const body = init.body as URLSearchParams;
            bodies.push(body);
            return afterSave ? afterSave(body, bodies.length) : ok(body);
        }
        gets.push(url.href);
        if (read) return read(url.href, gets.length);
        if (url.searchParams.has(kind)) return display(editor(kind));
        return tab === "Options" ? json(page(true)) : display(page(true));
    });
    vi.stubGlobal("fetch", request);
    render(<ModelScreens {...page(false)} />);
    return { bodies, gets, address, request };
}

async function open(kind: Action) {
    await userEvent.click(link(labels[kind]));
    await screen.findByRole("dialog");
}
async function submit(kind: Action) {
    if (kind === "rename") set(name(), "Bastion");
    if (kind === "rating")
        set(screen.getByRole("spinbutton", { name: "Base rating (¢)" }), "55");
    if (kind === "status")
        await userEvent.click(
            screen.getByRole("radio", { name: "In Recovery" }),
        );
    if (kind === "ransom") {
        await userEvent.click(screen.getByRole("radio", { name: "20¢" }));
        await userEvent.click(screen.getByRole("radio", { name: "Rivals" }));
    }
    await userEvent.click(button(kind === "ransom" ? "Pay" : "Save"));
}
async function returned(address: string) {
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.querySelector("[inert]")).toBeNull());
    expect(location.pathname + location.search).toBe(address);
}

const expected = {
    rename: { name: "Bastion", review: "original-name" },
    rating: { rating: "55", review: "original-rating" },
    status: { sheet: "gang", status: "recovery", revision: "signed" },
    ransom: {
        sheet: "gang",
        outcome: "paid",
        to: "next",
        credits: "20",
        revision: "signed",
    },
};

async function edit(kind: Action) {
    const { bodies, address, gets } = setup("Edit", kind);
    const note = notes();
    set(note, "On watch.");
    await open(kind);
    await submit(kind);
    await returned(address);
    expect(Object.fromEntries(bodies[0])).toMatchObject(expected[kind]);
    expect(bodies[0].get("request_key")).toBeTruthy();
    expect(gets).toHaveLength(2);
    expect(notes()).toBe(note);
    expect(note.value).toBe("On watch.");
    expect(
        link(kind === "rename" ? "Rename Bastion" : "In Recovery"),
    ).toBeTruthy();
}

test("keeps the note when renaming the fighter on Edit", async () => {
    await edit("rename");
});
test("keeps the note when changing status on Edit", async () => {
    await edit("status");
});
test("keeps the note when paying a ransom on Edit", async () => {
    await edit("ransom");
});

test("keeps the note when setting and resetting a base rating", async () => {
    const updated = {
        ...editor("rating"),
        ratingDialog: {
            ...rating,
            value: "55",
            hasOverride: true,
            review: "adjusted",
        },
    };
    const { address, bodies } = setup("Edit", "rating", ok, (_url, n) =>
        display(
            n === 1
                ? editor("rating")
                : n === 3
                  ? updated
                  : {
                        ...allScreens,
                        card: { ...card, rating: n === 2 ? 55 : 35 },
                    },
        ),
    );
    const note = notes();
    set(note, "Waiting.");
    await open("rating");
    expect((button("Remove override") as HTMLButtonElement).disabled).toBe(
        true,
    );
    await submit("rating");
    await returned(address);
    expect(Object.fromEntries(bodies[0])).toMatchObject(expected.rating);
    await open("rating");
    await userEvent.click(button("Remove override"));
    await returned(address);
    expect(Object.fromEntries(bodies[1])).toMatchObject({
        act: "remove-override",
        review: "adjusted",
    });
    expect(notes()).toBe(note);
    expect(note.value).toBe("Waiting.");
});

async function equip(kind: Action) {
    const { bodies, address, gets } = setup("Equip", kind, (body, n) =>
        kind === "ransom" && n === 1 ? json({}, 503) : ok(body),
    );
    const input = search();
    set(input, "Autogun");
    await userEvent.click(
        screen.getByRole("button", { name: "Show Autogun equipped (1)" }),
    );
    set(price(), "37");
    await open(kind);
    await submit(kind);
    if (kind === "ransom") {
        await screen.findByRole("button", { name: "Retry save" });
        expect(screen.getByText(/Your gang won’t pay twice/)).toBeTruthy();
        expect((button("Cancel") as HTMLButtonElement).disabled).toBe(true);
        await userEvent.click(button("Retry save"));
        expect(Object.fromEntries(bodies[1])).toEqual(
            Object.fromEntries(bodies[0]),
        );
    }
    await returned(address + "&owned=gun");
    expect(Object.fromEntries(bodies[0])).toMatchObject(expected[kind]);
    expect(gets[1]).toContain("display/?list=house&owned=gun");
    expect(search()).toBe(input);
    expect(input.value).toBe("Autogun");
    expect(price().value).toBe("37");
    expect(document.activeElement).toBe(
        link(kind === "rename" ? "Rename Bastion" : "In Recovery"),
    );
}
test("keeps the filtered catalogue and price when renaming on Equip", async () => {
    await equip("rename");
});
test("keeps the filtered catalogue and price when changing status on Equip", async () => {
    await equip("status");
});
test("retries a lost ransom payment on Equip without losing the edited price", async () => {
    await equip("ransom");
});

async function options(kind: Action) {
    const { bodies, address } = setup("Options", kind, (body, n) =>
        n === 1
            ? ok(body)
            : json({ errors: { selection: ["Review that quote."] } }, 422),
    );
    const choice = blade();
    await userEvent.click(blade());
    await open(kind);
    await submit(kind);
    await returned(address);
    expect(Object.fromEntries(bodies[0])).toMatchObject(expected[kind]);
    expect(blade().checked).toBe(true);
    expect(blade()).toBe(choice);
    await userEvent.click(screen.getByRole("button", { name: "Save options" }));
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(Object.fromEntries(bodies[1])).toMatchObject({
        snapshot: "snapshot-1",
        request_key: "request-1",
        selection: '["blade"]',
        csrfmiddlewaretoken: "token-2",
    });
}
test("keeps the original quote through a rename on Options", async () => {
    await options("rename");
});
test("keeps the original quote through a status change on Options", async () => {
    await options("status");
});
test("keeps the original quote through a ransom on Options", async () => {
    await options("ransom");
});

async function goBack() {
    await act(async () => {
        const back = new Promise<void>((done) =>
            window.addEventListener("popstate", () => done(), { once: true }),
        );
        history.back();
        await back;
    });
}

test("Back cancels a slow dialog read and ignores a late response", async () => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    const { address, gets, bodies } = setup(
        "Options",
        "rename",
        ok,
        (_url, n) => (n === 1 ? pending : display(editor("rename"))),
    );
    await userEvent.click(blade());
    await userEvent.click(link("Rename Vex"));
    await waitFor(() => expect(gets).toHaveLength(1));
    expect(location.search).toBe("?rename=vex");
    await goBack();
    await returned(address);
    await act(async () => {
        finish(display(editor("rename")));
    });
    expect(screen.queryByRole("dialog")).toBeNull();
    act(() => history.forward());
    await screen.findByRole("dialog");
    expect(gets).toHaveLength(2);
    await userEvent.click(button("Cancel"));
    await returned(address);
    expect(blade().checked).toBe(true);
    expect(bodies).toHaveLength(0);
});

test("Back and Forward recheck the dialog without replacing the options draft", async () => {
    const { address, bodies, gets } = setup("Options", "rename");
    const choice = blade();
    await userEvent.click(choice);
    await open("rename");
    set(name(), "Discard this");
    act(() => history.back());
    await returned(address);
    expect(document.activeElement).toBe(link("Rename Vex"));
    act(() => history.forward());
    await screen.findByRole("dialog");
    expect(name().value).toBe("Vex");
    await userEvent.click(button("Cancel"));
    await returned(address);
    expect(blade()).toBe(choice);
    expect(choice.checked).toBe(true);
    expect(gets).toHaveLength(2);
    expect(bodies).toHaveLength(0);
});

test("points to a rejected name, clears both messages on edit and accepts a correction", async () => {
    const { address, bodies } = setup("Edit", "rename", (body, count) =>
        count === 1
            ? json({ errors: { name: ["Enter a name."] } }, 422)
            : ok(body),
    );
    await open("rename");
    set(name(), " ");
    await userEvent.click(button("Save"));
    await screen.findByText("Enter a name.");
    expect(name().getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(name());
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    set(name(), "Bastion");
    expect(screen.queryByText("Enter a name.")).toBeNull();
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
    await userEvent.click(button("Save"));
    await returned(address);
    expect(bodies[1].get("name")).toBe("Bastion");
    expect(bodies[0].get("request_key")).not.toBe(bodies[1].get("request_key"));
});

test("a different receipt does not close the editor or allow another rename", async () => {
    const { address, bodies } = setup("Options", "rename", (body, count) =>
        count === 1
            ? json({
                  outcome: "completed",
                  requestKey: "different",
                  revision: "saved",
              })
            : ok(body),
    );
    await open("rename");
    await submit("rename");
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(document.activeElement).toBe(retry);
    expect(name().matches(":disabled")).toBe(true);
    fireEvent(
        screen.getByRole("dialog"),
        new Event("cancel", { cancelable: true }),
    );
    await goBack();
    expect(location.search).toBe("?rename=vex");
    expect(bodies).toHaveLength(1);
    await userEvent.click(retry);
    await returned(address);
    expect(bodies[1].toString()).toBe(bodies[0].toString());
});

test("a second tab changing the fighter leaves the note and requires a fresh review", async () => {
    const { address, bodies, gets } = setup("Edit", "rename", () =>
        json(
            {
                code: "detail_changed",
                errors: {
                    __all__: ["This model changed. The saved name is “Sable”."],
                },
            },
            409,
        ),
    );
    set(notes(), "On patrol");
    await open("rename");
    await submit("rename");
    await screen.findByText(/The saved name is “Sable”/);
    expect(name().value).toBe("Bastion");
    expect(document.activeElement).toBe(button("Review model"));
    expect(name().matches(":disabled")).toBe(true);
    await userEvent.click(button("Review model"));
    await returned(address);
    expect(notes().value).toBe("On patrol");
    expect(bodies).toHaveLength(1);
    expect(gets).toHaveLength(2);
});

test("a failed refresh keeps the card locked and only retries the read", async () => {
    const { address, bodies, gets } = setup(
        "Options",
        "rename",
        ok,
        (_url, index) => {
            if (index === 1) return display(editor("rename"));
            if (index === 2) return json({}, 503);
            return json({
                ...optionsPage(2),
                card: { ...card, name: "Bastion" },
                name: "Bastion",
            });
        },
    );
    await userEvent.click(blade());
    await open("rename");
    await submit("rename");
    await screen.findByText(/The model could not be refreshed/);
    expect(blade().closest("[inert]")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await returned(address);
    expect(blade().checked).toBe(true);
    expect(link("Rename Bastion")).toBeTruthy();
    expect(bodies).toHaveLength(1);
    expect(gets[2]).toBe(gets[1]);
});

test("another account's editor cannot supply a token to resubmit", async () => {
    const { bodies, gets } = setup(
        "Edit",
        "rename",
        () => json({}, 403),
        (_url, index) =>
            display(
                index === 1
                    ? editor("rename")
                    : { ...allScreens, navigationKey: "someone else" },
            ),
    );
    await open("rename");
    await submit("rename");
    const notice = "Sign in with the same account, then try saving again.";
    await screen.findByText(notice);
    await userEvent.click(button("Save"));
    await screen.findByText(notice);
    expect(name().value).toBe("Bastion");
    expect(gets).toHaveLength(2);
    expect(bodies).toHaveLength(1);
});

test("rejects a dialog read for another fighter before exposing the command", async () => {
    const { address, bodies } = setup("Options", "rename", ok, () =>
        display({
            ...editor("rename"),
            renameDialog: {
                ...rename,
                actionUrl: "/n26/fighters/other/rename/?back=edit",
            },
        }),
    );
    await userEvent.click(blade());
    await userEvent.click(link("Rename Vex"));
    await screen.findByText(/Could not open the model/);
    expect(screen.queryByRole("dialog")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await returned(address);
    expect(blade().checked).toBe(true);
    expect(bodies).toHaveLength(0);
});

test("a lost payment can be confirmed after reloading the settled ransom link", async () => {
    const current = editor("ransom");
    const paid = new URLSearchParams({
        ...expected.ransom,
        request_key: "in-flight",
    });
    const key = current.recoveryKey + ":dialog:ransom";
    sessionStorage.setItem(key, paid.toString());
    history.replaceState({}, "", here + "?ransom=vex");
    const request = vi.fn(async (_url: string, init: RequestInit) =>
        init.method === "POST"
            ? ok(init.body as URLSearchParams)
            : display(allScreens),
    );
    vi.stubGlobal("fetch", request);
    render(
        <ModelScreens
            {...current}
            statusDialog={{
                ...current.statusDialog!,
                revision: undefined,
                recoveryOnly: true,
            }}
        />,
    );
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(
        (screen.getByRole("radio", { name: "20¢" }) as HTMLInputElement)
            .checked,
    ).toBe(true);
    expect(screen.getByText(/Your gang won’t pay twice/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Pay" })).toBeNull();
    await userEvent.click(retry);
    await returned(here);
    expect(request).toHaveBeenCalledTimes(2);
    const [url, init] = request.mock.calls[0];
    expect(url).toBe(current.statusDialog!.action);
    expect(Object.fromEntries(init.body as URLSearchParams)).toMatchObject(
        Object.fromEntries(paid),
    );
    expect(sessionStorage.getItem(key)).toBeNull();
});

test("keeps a single payment in flight through a second submit and Back", async () => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    const { address, bodies } = setup("Equip", "ransom", () => pending);
    await open("ransom");
    await submit("ransom");
    fireEvent.submit(button("Pay").closest("form")!);
    await goBack();
    expect(location.search).toBe("?ransom=vex");
    expect(bodies).toHaveLength(1);
    expect((button("Cancel") as HTMLButtonElement).disabled).toBe(true);
    finish(ok(bodies[0]));
    await returned(address);
    expect(bodies).toHaveLength(1);
});
