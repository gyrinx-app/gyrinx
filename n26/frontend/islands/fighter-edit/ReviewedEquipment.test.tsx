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
    recoveryKey,
    optionsPage,
    optionsHref,
    here,
    json,
} from "./fixtures";
import type { EquipDialog } from "../../equipment/types";
import { harness, sell } from "../../test/equipment";
import { equipmentRecoveryKey } from "./ReviewedEquipment";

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

const labels = {
    accessorise: "Add accessory",
    sell: "Sell",
    reassign: "Reassign",
    refund: "Refund",
    remove: "Remove",
    detach: "Detach",
    fit: "Fit",
    rechoose: "Change options",
};
type Kind = keyof typeof labels;
type Tab = "Edit" | "Options";

function panel(kind: Kind): EquipDialog {
    const route = kind === "fit" || kind === "detach" ? "reassign" : kind;
    return {
        ...sell,
        kind,
        action: "/n26/assignments/gun-copy/" + route + "/",
        title: labels[kind] + " · Autogun",
        lead: "Owned by Vex.",
        review: "terms-" + kind,
        submit_label: kind === "reassign" ? "Move" : labels[kind],
        accessories:
            kind === "accessorise"
                ? [
                      { pk: "sight", name: "Sight", price: 10 },
                      { pk: "scope", name: "Scope", price: 25 },
                  ]
                : undefined,
        models:
            kind === "reassign"
                ? [
                      { key: "rook", name: "Rook" },
                      { key: "ash", name: "Ash" },
                  ]
                : [],
        weapons:
            kind === "fit"
                ? [
                      { pk: "rifle", label: "Rifle" },
                      { pk: "gun", label: "Gun" },
                  ]
                : undefined,
        choices: kind === "rechoose" ? harness.purchase!.choices : [],
        ...(kind === "sell"
            ? {
                  keepable: "Scope",
                  keep_label: "Keep the scope",
                  sell_all_label: "Sell the scope too",
              }
            : {}),
    };
}
const item = {
    key: "gun-copy",
    name: "Autogun",
    profiles: [],
    accessories: [],
    choices: [],
    stats: [],
    traits: [],
    actions: Object.entries(labels).map(([kind, label]) => ({
        label,
        target: here + "?" + kind + "=gun-copy",
        tone: "default",
    })),
};
const card = { ...allScreens.card, weapons: [item] };
const updated = { ...card, weapons: [{ ...item, name: "Lasgun" }] };
const dialogPage = (kind: Kind) => ({
    ...allScreens,
    card,
    equipmentDialog: panel(kind),
});
const display = (page: unknown) => json({ page });
const menu = () => screen.getByRole("button", { name: "More for Autogun" });
const button = (name: string) =>
    within(screen.getByRole("dialog")).getByRole("button", { name });
const select = () =>
    within(screen.getByRole("dialog")).getByRole<HTMLSelectElement>("combobox");
const blade = () =>
    screen.getByRole<HTMLInputElement>("checkbox", { name: /Chainsword/ });
const notes = () =>
    screen.getByRole<HTMLInputElement>("textbox", { name: "Notes" });
const ok = (body: URLSearchParams) =>
    json({
        requestKey: body.get("request_key"),
        outcome: "completed",
        messages: [{ text: "Equipment updated.", tone: "success" }],
    });

function setup(
    kind: Kind,
    tab: Tab = "Options",
    options: {
        write?: (
            body: URLSearchParams,
            count: number,
        ) => Response | Promise<Response>;
        read?: (count: number) => Response | undefined;
        direct?: boolean;
    } = {},
) {
    const from = tab === "Edit" ? here : optionsHref;
    history.replaceState(
        {},
        "",
        options.direct ? here + "?" + kind + "=gun-copy" : from,
    );
    const bodies: URLSearchParams[] = [];
    const posts: string[] = [];
    const gets: string[] = [];
    vi.stubGlobal(
        "fetch",
        vi.fn(async (path: string, init: RequestInit) => {
            const url = new URL(path, location.href);
            if (init.method === "POST") {
                const body = init.body as URLSearchParams;
                bodies.push(body);
                posts.push(url.pathname);
                return options.write
                    ? options.write(body, bodies.length)
                    : ok(body);
            }
            gets.push(url.href);
            const response = options.read?.(gets.length);
            if (response) return response;
            if (url.searchParams.has(kind)) return display(dialogPage(kind));
            if (url.pathname === here)
                return display({ ...allScreens, card: updated });
            return json({ ...optionsPage(2), card: updated });
        }),
    );
    const initial = options.direct
        ? dialogPage(kind)
        : tab === "Edit"
          ? { ...allScreens, card }
          : { ...optionsPage(1), card };
    const view = render(<ModelScreens {...initial} />);
    return { from, bodies, posts, gets, unmount: view.unmount };
}

async function open(kind: Kind) {
    await userEvent.click(menu());
    await userEvent.click(screen.getByRole("menuitem", { name: labels[kind] }));
    await screen.findByRole("dialog");
}
async function returned(address: string) {
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    await waitFor(() => expect(document.querySelector("[inert]")).toBeNull());
    expect(location.pathname + location.search).toBe(address);
}

async function change(tab: Tab, kind: Kind) {
    const { bodies, posts, from } = setup(kind, tab);
    const draft = tab === "Edit" ? notes : blade;
    const control = draft();
    if (tab === "Edit")
        fireEvent.change(control, { target: { value: "Keep this note" } });
    else await userEvent.click(control);
    await open(kind);
    const selected: Record<string, string> = {};
    switch (kind) {
        case "sell":
            await userEvent.click(
                screen.getByRole("radio", { name: /Sell the scope too/ }),
            );
            selected.accessories = "sell";
            break;
        case "fit":
            await userEvent.selectOptions(select(), "gun");
            selected.to = "weapon";
            selected.weapon = "gun";
            break;
        case "reassign":
            await userEvent.selectOptions(select(), "ash");
            selected.to = "model";
            selected.miniature = "ash";
            break;
        case "accessorise":
            await userEvent.selectOptions(select(), "scope");
            selected.accessory = "scope";
            break;
        case "detach":
            selected.to = "held";
            break;
        case "rechoose":
            await userEvent.click(screen.getByRole("radio", { name: /Armed/ }));
            selected.selection = '["armed"]';
            break;
    }
    await userEvent.click(button(panel(kind).submit_label));
    await returned(from);
    expect(posts).toEqual([panel(kind).action]);
    expect(Object.fromEntries(bodies[0])).toMatchObject({
        ...selected,
        assignment: "gun-copy",
        act: kind,
        model: "vex",
        equipment_review: "terms-" + kind,
        recovery_key: recoveryKey,
        csrfmiddlewaretoken: "fresh",
        request_key: expect.any(String),
    });
    expect(draft()).toBe(control);
    if (tab === "Edit") expect(control.value).toBe("Keep this note");
    else expect(control.checked).toBe(true);
    expect(
        screen.getByRole("button", { name: "More for Lasgun" }),
    ).toBeTruthy();
}

test("keeps the note on Edit through sell", () => change("Edit", "sell"));
test("keeps the note on Edit through refund", () => change("Edit", "refund"));
test("keeps the note on Edit through remove", () => change("Edit", "remove"));
test("keeps the note on Edit through reassign", () =>
    change("Edit", "reassign"));
test("keeps the note on Edit through accessorise", () =>
    change("Edit", "accessorise"));
test("keeps the note on Edit through fit", () => change("Edit", "fit"));
test("keeps the note on Edit through detach", () => change("Edit", "detach"));
test("keeps the note on Edit through rechoose", () =>
    change("Edit", "rechoose"));
test("keeps the quote on Options through sell", () =>
    change("Options", "sell"));
test("keeps the quote on Options through refund", () =>
    change("Options", "refund"));
test("keeps the quote on Options through remove", () =>
    change("Options", "remove"));
test("keeps the quote on Options through reassign", () =>
    change("Options", "reassign"));
test("keeps the quote on Options through accessorise", () =>
    change("Options", "accessorise"));
test("keeps the quote on Options through fit", () => change("Options", "fit"));
test("keeps the quote on Options through detach", () =>
    change("Options", "detach"));
test("keeps the quote on Options through rechoose", () =>
    change("Options", "rechoose"));

test("Back, Forward and Cancel preserve the original option quote and menu focus", async () => {
    const { from, bodies, gets } = setup("accessorise", "Options", {
        write: () =>
            json({ errors: { selection: ["Check the original quote."] } }, 422),
    });
    const control = blade();
    await userEvent.click(control);
    const trigger = menu();
    await open("accessorise");
    await userEvent.selectOptions(select(), "scope");
    act(() => history.back());
    await returned(from);
    expect(document.activeElement).toBe(trigger);
    act(() => history.forward());
    await screen.findByRole("dialog");
    expect(select().value).toBe("sight");
    await userEvent.click(button("Cancel"));
    await returned(from);
    expect(document.activeElement).toBe(trigger);
    expect(blade()).toBe(control);
    expect(control.checked).toBe(true);
    expect(bodies).toHaveLength(0);
    expect(gets).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Save options" }));
    await waitFor(() => expect(bodies).toHaveLength(1));
    expect(Object.fromEntries(bodies[0])).toMatchObject({
        snapshot: "snapshot-1",
        request_key: "request-1",
        selection: '["blade"]',
    });
});

test("a field refusal keeps the selection and focuses the input until corrected", async () => {
    const { from, bodies } = setup("accessorise", "Edit", {
        write: (body, n) =>
            n === 1
                ? json(
                      { errors: { accessory: ["Choose another sight."] } },
                      422,
                  )
                : ok(body),
    });
    await open("accessorise");
    await userEvent.selectOptions(select(), "scope");
    await userEvent.click(button("Add accessory"));
    await screen.findByText("Choose another sight.");
    expect(select().value).toBe("scope");
    expect(select().getAttribute("aria-invalid")).toBe("true");
    expect(document.activeElement).toBe(select());
    expect(screen.getByText("Please fix 1 issue in the form.")).toBeTruthy();
    await userEvent.selectOptions(select(), "sight");
    expect(screen.queryByText("Choose another sight.")).toBeNull();
    expect(screen.queryByText("Please fix 1 issue in the form.")).toBeNull();
    await userEvent.click(button("Add accessory"));
    await returned(from);
    expect(bodies[1].get("accessory")).toBe("sight");
    expect(bodies[0].get("request_key")).not.toBe(bodies[1].get("request_key"));
});

test("a stale destination needs another review and refreshes the draft in place", async () => {
    const { from, bodies } = setup("reassign", "Options", {
        write: (body) =>
            json(
                {
                    requestKey: body.get("request_key"),
                    terminal: true,
                    code: "target_unavailable",
                    errors: { __all__: ["That model has left."] },
                },
                409,
            ),
    });
    const control = blade();
    await userEvent.click(control);
    await open("reassign");
    await userEvent.click(button("Move"));
    await screen.findByText("That model has left.");
    expect(select().matches(":disabled")).toBe(true);
    await userEvent.click(button("Review model"));
    await returned(from);
    expect(bodies).toHaveLength(1);
    expect(blade()).toBe(control);
    expect(control.checked).toBe(true);
    expect(sessionStorage.getItem(equipmentRecoveryKey(allScreens))).toBeNull();
});

test("retrying a failed card refresh only repeats the read", async () => {
    const { from, bodies, gets } = setup("reassign", "Options", {
        read: (n) => (n === 2 ? json({}, 503) : undefined),
    });
    await userEvent.click(blade());
    await open("reassign");
    await userEvent.click(button("To the stash"));
    await screen.findByText(/The model could not be refreshed/);
    expect(blade().closest("[inert]")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await returned(from);
    expect(gets[1]).toBe(gets[2]);
    expect(bodies).toHaveLength(1);
    expect(bodies[0].get("to")).toBe("stash");
    expect(blade().checked).toBe(true);
});

test("a missing copy offers a fresh read without sending a command", async () => {
    const { from, bodies } = setup("refund", "Options", {
        read: () => display(allScreens),
    });
    await open("refund");
    expect(screen.queryByRole("button", { name: "Refund" })).toBeNull();
    await userEvent.click(button("Cancel"));
    await returned(from);
    expect(bodies).toHaveLength(0);
});

test("a dialog for another item cannot authorise the selected sale", async () => {
    const { from, bodies } = setup("sell", "Edit", {
        read: () =>
            display({
                ...allScreens,
                equipmentDialog: { ...panel("sell"), assignment: "other" },
            }),
    });
    await userEvent.click(menu());
    await userEvent.click(screen.getByRole("menuitem", { name: "Sell" }));
    await screen.findByText(/Could not open the model/);
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await returned(from);
    expect(bodies).toHaveLength(0);
});

test("replays the original sale after reload even when the copy is gone", async () => {
    const { unmount, posts, bodies } = setup("sell", "Options", {
        write: (body, n) =>
            n === 1 ? Promise.reject(new Error("Lost response")) : ok(body),
    });
    await open("sell");
    await userEvent.click(
        screen.getByRole("radio", { name: /Sell the scope too/ }),
    );
    await userEvent.click(button("Sell"));
    await screen.findByRole("button", { name: "Retry the same change" });
    const key = equipmentRecoveryKey(allScreens);
    expect(sessionStorage.getItem(key)).not.toContain("csrfmiddlewaretoken");
    expect(new URL(location.href).searchParams.get("recover")).toBe(
        bodies[0].get("request_key"),
    );
    unmount();
    render(<ModelScreens {...allScreens} csrfToken="new" />);
    await screen.findByText("Sell the scope too");
    await userEvent.click(button("Retry the same change"));
    await returned(here);
    expect(posts).toEqual([panel("sell").action, panel("sell").action]);
    expect(Object.fromEntries(bodies[1])).toEqual({
        ...Object.fromEntries(bodies[0]),
        csrfmiddlewaretoken: "new",
    });
    expect(sessionStorage.getItem(key)).toBeNull();
});

test("uncertain changes need a matching receipt even after a second refusal", async () => {
    const { from, bodies } = setup("remove", "Edit", {
        write: (body, n) =>
            n === 1
                ? json({ outcome: "completed", requestKey: "someone-else" })
                : n === 2
                  ? json({ errors: { __all__: ["Try again."] } }, 422)
                  : ok(body),
    });
    await open("remove");
    await userEvent.click(button("Remove"));
    await screen.findByRole("button", { name: "Retry the same change" });
    await userEvent.click(button("Retry the same change"));
    await screen.findByText(/earlier save is still unconfirmed/);
    expect(button("Cancel").matches(":disabled")).toBe(true);
    await userEvent.click(button("Retry the same change"));
    await returned(from);
    expect(bodies.map((b) => b.toString())).toEqual(
        Array(3).fill(bodies[0].toString()),
    );
});

test("a direct link rechecks the actor before getting a new session token", async () => {
    const { bodies } = setup("refund", "Edit", {
        direct: true,
        write: (body, n) => (n === 1 ? json({}, 403) : ok(body)),
        read: (n) =>
            n === 1
                ? display({ ...allScreens, navigationKey: "other" })
                : display({ ...allScreens, csrfToken: "renewed" }),
    });
    await userEvent.click(button("Refund"));
    await screen.findByText("Sign in again");
    await userEvent.click(button("Refund"));
    await screen.findByText(/Sign in with the same account/);
    expect(bodies).toHaveLength(1);
    await userEvent.click(button("Refund"));
    await returned(here);
    expect(bodies[1].get("csrfmiddlewaretoken")).toBe("renewed");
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

test("a second submit and Back cannot send another accessory purchase", async () => {
    let finish!: (response: Response) => void;
    const pending = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    const { from, bodies } = setup("accessorise", "Options", {
        write: () => pending,
    });
    await open("accessorise");
    await userEvent.click(button("Add accessory"));
    fireEvent.submit(screen.getByRole("dialog").querySelector("form")!);
    await goBack();
    expect(new URL(location.href).searchParams.get("recover")).toBe(
        bodies[0].get("request_key"),
    );
    expect(bodies).toHaveLength(1);
    expect(button("Cancel").matches(":disabled")).toBe(true);
    finish(ok(bodies[0]));
    await returned(from);
    expect(bodies).toHaveLength(1);
});
