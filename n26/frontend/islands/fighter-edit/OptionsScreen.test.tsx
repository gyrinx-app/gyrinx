import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
    within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import { card, model } from "../../test/modelCard";
import { captureSuccessToasts } from "../../test/toasts";
import type { ModelOptionsProps } from "./ModelOptions";
import { ModelScreens } from "./ModelScreens";

const href = (name: string) => "/fighters/" + name + "/options/";
function page(name = "Vex", version = 1, checked = false): ModelOptionsProps {
    const action = href(name);
    const rating = checked ? 60 : 35;
    return {
        modelKey: name,
        navigationKey: "equip:actor:gang",
        name,
        role: "Ganger",
        owner: { name: "agent", badge: null },
        gangName: "Ashen Choir",
        gangHref: "/gang/",
        figures: {
            items: [
                {
                    short: "Cr",
                    label: "Credits",
                    value: checked ? "95¢" : "120¢",
                    absent: "",
                    href: "",
                },
            ],
            roster: {
                count: 1,
                rating,
                groups: [],
                models: [{ name, rating }],
            },
        },
        card: { ...card, name, rating, stored: { ...card.stored, id: name } },
        tabs: [
            {
                label: "Edit",
                href: "/fighters/" + name + "/edit/",
                current: false,
            },
            { label: "Options", href: action, current: true },
        ],
        switcher: {
            ...model.switcher,
            heading: "Fighters",
            menuLabel: "Switch fighter",
            current: action,
            items: ["Vex", "Rook", "Flux"].map((label) => ({
                label,
                href: href(label),
            })),
        },
        groups: [
            {
                key: "blades",
                choose: "any",
                visible: true,
                options: [
                    { key: "sword", name: "Chainsword", price: 25, checked },
                ],
            },
        ],
        values: {
            gang: "gang",
            selection: checked ? '["sword"]' : "[]",
            selection_label: checked ? "Chainsword" : "",
            snapshot: "offer-" + name + version,
            request_key: name + version,
        },
        errors: {},
        conflict: null,
        action,
        recoveryHref: action + "?recover=1",
        back: "/fighters/" + name + "/edit/",
        commandHref: action + "command/",
        signInHref: "/login/?next=" + action,
        csrfToken: "token-" + name + version,
        recoveryKey: "model-options:actor:gang:" + name,
        messages: [],
    };
}
const start = page();
const saved = (message: string, requestKey = "Vex1") => ({
    nextUrl: start.action,
    modelKey: "Vex",
    gang: "gang",
    requestKey,
    replayed: false,
    message,
});
const paid = "Options saved. 25¢ charged.";
const refund = "Options saved. 25¢ returned.";
const json = (value: unknown, status = 200) => Response.json(value, { status });
function network(...answers: unknown[]) {
    const api = vi.fn<(url: string, init: RequestInit) => Promise<Response>>();
    for (const answer of answers) {
        if (answer instanceof Error) api.mockRejectedValueOnce(answer);
        else if (answer instanceof Promise) api.mockReturnValueOnce(answer);
        else
            api.mockResolvedValueOnce(
                answer instanceof Response ? answer : json(answer),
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
const button = (name: string) => screen.getByRole("button", { name });
const pick = () =>
    screen.getByRole("checkbox", { name: /Chainsword/ }) as HTMLInputElement;
const save = () => button("Save options") as HTMLButtonElement;
const menu = () => button("Switch fighter") as HTMLButtonElement;
function open(props = start) {
    history.replaceState(null, "", props.action);
    const navigate = vi.fn();
    const { unmount } = render(
        <ModelScreens {...props} onNavigate={navigate} />,
    );
    const user = userEvent.setup();
    async function choose(name: string) {
        await user.click(menu());
        await user.click(screen.getByRole("menuitem", { name }));
    }
    return { user, choose, navigate, unmount };
}
async function pop(name: string) {
    const state = { htmx: false };
    await act(async () => {
        history.replaceState(state, "", href(name));
        window.dispatchEvent(new PopStateEvent("popstate", { state }));
    });
}
const title = document.title;
afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    sessionStorage.clear();
    history.replaceState(null, "", "/");
    document.title = title;
});

test("updates the card and credits after two saves without navigating", async () => {
    const api = network(
        saved(paid),
        page("Vex", 2, true),
        saved(refund, "Vex2"),
        page("Vex", 3),
    );
    const toasts = captureSuccessToasts();
    const { user, navigate } = open();
    await user.click(pick());
    await user.click(save());
    await screen.findByText(paid);
    await waitFor(() => expect(document.activeElement).toBe(save()));
    expect(screen.getByText("95¢")).toBeTruthy();
    expect(screen.getByText("60¢")).toBeTruthy();
    expect(pick().checked).toBe(true);
    expect(location.search).toBe("");
    await user.click(pick());
    await user.click(save());
    await screen.findByText(refund);
    await waitFor(() => expect(document.activeElement).toBe(save()));
    expect(screen.getByText("120¢")).toBeTruthy();
    expect(screen.getByText("35¢")).toBeTruthy();
    expect(pick().checked).toBe(false);
    expect(api.mock.calls.map(([url]) => url)).toEqual([
        start.commandHref + "?inline=1",
        start.action,
        start.commandHref + "?inline=1",
        start.action,
    ]);
    expect(
        writes(api).map((body) =>
            ["request_key", "snapshot", "selection", "csrfmiddlewaretoken"].map(
                (key) => body.get(key),
            ),
        ),
    ).toEqual([
        ["Vex1", "offer-Vex1", '["sword"]', "token-Vex1"],
        ["Vex2", "offer-Vex2", "[]", "token-Vex2"],
    ]);
    expect(toasts).toEqual([paid, refund]);
    expect(navigate).not.toHaveBeenCalled();
    expect(location.pathname).toBe(start.action);
});
test("shows the latest card when a later edit has superseded a recovered save", async () => {
    const message = "Options already saved. 25¢ charged.";
    const api = network({ ...saved(message), replayed: true }, page("Vex", 3));
    sessionStorage.setItem(
        start.recoveryKey,
        new URLSearchParams({
            ...start.values,
            selection: '["sword"]',
            selection_label: "Chainsword",
        }).toString(),
    );
    const { user } = open(page("Vex", 2));
    await user.click(button("Retry save"));
    await screen.findByText(/The choices have since changed/);
    expect(pick().checked).toBe(false);
    expect(screen.getByText("120¢")).toBeTruthy();
    expect(writes(api)).toHaveLength(1);
});

test("recovers a confirmed save for a removed fighter", async () => {
    const api = network({
        ...saved(paid),
        nextUrl: start.gangHref,
        replayed: true,
    });
    sessionStorage.setItem(
        start.recoveryKey,
        new URLSearchParams({
            ...start.values,
            selection: '["sword"]',
            selection_label: "Chainsword",
        }).toString(),
    );
    const { user, navigate } = open({
        ...start,
        action: start.recoveryHref!,
        recoveryOnly: true,
        groups: [],
        card: null,
        switcher: null,
        tabs: [],
        values: { ...start.values, request_key: "replacement" },
        csrfToken: "new-csrf",
    });
    expect(screen.getByText(/Submitted options: Chainsword/)).toBeTruthy();
    await user.click(button("Retry save"));
    expect(navigate).toHaveBeenCalledWith(start.gangHref);
    expect(api).toHaveBeenCalledOnce();
    expect(writes(api)[0].get("request_key")).toBe("Vex1");
    expect(writes(api)[0].get("csrfmiddlewaretoken")).toBe("new-csrf");
    expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
});

test("associates a rejected choice with the picker and reports it by Save", async () => {
    const api = network(
        json({ errors: { __all__: ["Not enough credits."] } }, 422),
    );
    const { user } = open();
    await user.click(pick());
    await user.click(save());
    const error = await screen.findByText("Not enough credits.");
    const summary = error.closest('[role="alert"]');
    expect(document.activeElement).toBe(summary);
    expect(
        pick()
            .closest('[aria-invalid="true"]')
            ?.getAttribute("aria-describedby"),
    ).toBe(summary?.id);
    expect(
        within(save().parentElement!).getByText(
            "Please fix 1 issue in the form.",
        ),
    ).toBeTruthy();
    expect(pick().checked).toBe(true);
    await user.click(pick());
    expect(screen.queryByText(/Please fix/)).toBeNull();
    expect(screen.queryByText("Not enough credits.")).toBeNull();
    expect(api).toHaveBeenCalledOnce();
});

test("keeps an unsaved draft on its own fighter across switches, Back and Forward", async () => {
    const other = page("Rook");
    const api = network(
        other,
        { ...page("Flux"), groups: [] },
        page("Rook", 2),
        page("Vex", 2),
        page("Rook", 3),
        { ...saved(paid, "Rook1"), modelKey: "Rook", nextUrl: other.action },
        page("Rook", 4, true),
    );
    const { user, choose } = open();
    await user.click(pick());
    await choose("Rook");
    expect(await screen.findByRole("heading", { name: "Rook", level: 1 })).toBe(
        document.activeElement,
    );
    expect(location.pathname).toBe(other.action);
    expect(pick().checked).toBe(false);
    await user.click(pick());
    await choose("Flux");
    await screen.findByText(/offers no options/);
    expect(screen.queryByRole("button", { name: "Save options" })).toBeNull();
    await pop("Rook");
    expect(pick().checked).toBe(true);
    await pop("Vex");
    expect(pick().checked).toBe(true);
    expect(document.title).toBe("Vex options | Gyrinx");
    await pop("Rook");
    expect(pick().checked).toBe(true);
    await user.click(save());
    await screen.findByText(paid);
    expect(writes(api)).toHaveLength(1);
    expect(writes(api)[0].get("snapshot")).toBe("offer-Rook1");
    expect(writes(api)[0].get("csrfmiddlewaretoken")).toBe("token-Rook3");
    expect(location.pathname).toBe(other.action);
});
test("reviews a changed offer without resubmitting a stale draft", async () => {
    const api = network(
        page("Rook"),
        page("Vex", 2, true),
        page("Vex", 3, true),
    );
    const { user, choose } = open();
    await user.click(pick());
    await choose("Rook");
    await choose("Vex");
    expect(
        await screen.findByText(/options changed\. Review the current options/),
    ).toBeTruthy();
    expect(screen.getByText(/Current options for Vex/)).toBeTruthy();
    await user.click(button("Review current options"));
    await waitFor(() => expect(save().disabled).toBe(false));
    expect(writes(api)).toHaveLength(0);
    expect(pick().checked).toBe(true);
});

test("reviews the current selection after a concurrent save", async () => {
    const api = network(
        json(
            {
                errors: { __all__: ["Choices changed."] },
                code: "revision_conflict",
                current: { name: "Vex", options: ["Sword"] },
            },
            409,
        ),
        page("Vex", 2, true),
    );
    const { user } = open();
    await user.click(pick());
    await user.click(save());
    await screen.findByText("Choices changed.");
    expect(menu().disabled).toBe(true);
    await user.click(button("Review current options"));
    await screen.findByRole("button", { name: "Save options" });
    expect(pick().checked).toBe(true);
    expect(location.search).toBe("");
    expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
    expect(api).toHaveBeenCalledTimes(2);
    expect(writes(api)).toHaveLength(1);
});
test("Back and the other tabs keep a lost save on its recovery URL until the read succeeds", async () => {
    const api = network(
        new Error("lost response"),
        { ...saved(paid), replayed: true },
        new Error("offline"),
        page("Vex", 2, true),
    );
    const { user } = open();
    await user.click(pick());
    await user.click(save());
    await screen.findByRole("button", { name: "Retry save" });
    async function tryToLeave() {
        await user.click(screen.getByRole("link", { name: "Edit" }));
        await act(async () => {
            history.replaceState({}, "", "/fighters/Rook/equip/");
            window.dispatchEvent(new PopStateEvent("popstate"));
        });
        expect(location.pathname + location.search).toBe(start.recoveryHref);
    }
    await tryToLeave();
    expect(api).toHaveBeenCalledTimes(1);
    await user.click(button("Retry save"));
    await screen.findByRole("button", { name: "Retry load" });
    await tryToLeave();
    expect(api).toHaveBeenCalledTimes(3);
    await user.click(button("Retry load"));
    await screen.findByText(paid);
    expect(location.pathname + location.search).toBe(start.action);
    expect(api).toHaveBeenCalledTimes(4);
    expect(writes(api)).toHaveLength(2);
    expect([...writes(api)[0]]).toEqual([...writes(api)[1]]);
});

test("a cancelled fighter read leaves the original form, draft and address intact", async () => {
    const api = network(new Error("offline"));
    const { user, choose } = open();
    await user.click(pick());
    await choose("Rook");
    await screen.findByText(/could not be loaded/);
    expect(save().disabled).toBe(true);
    await user.click(button("Cancel"));
    expect(pick().checked).toBe(true);
    expect(save().disabled).toBe(false);
    expect(location.pathname).toBe(start.action);
    expect(writes(api)).toHaveLength(0);
});
function deferred() {
    let resolve!: (result: Response) => void;
    const promise = new Promise<Response>((ready) => {
        resolve = ready;
    });
    return { promise, resolve };
}

test("ignores an older switch response after a history visit", async () => {
    const { promise, resolve } = deferred();
    const api = network(page("Rook"), promise, page("Vex", 2));
    const { choose } = open();
    await choose("Rook");
    await choose("Flux");
    await pop("Vex");
    await act(async () => resolve(json(page("Flux"))));
    expect(api.mock.calls[1][1].signal?.aborted).toBe(true);
    expect(document.title).toBe("Vex options | Gyrinx");
    expect(location.pathname).toBe(start.action);
});

test("blocks edits, switching and duplicate submissions until the saved view arrives", async () => {
    const write = deferred();
    const read = deferred();
    const api = network(write.promise, read.promise);
    const { user } = open();
    await user.click(pick());
    await user.click(save());
    const form = save().closest("form")!;
    expect(menu().disabled).toBe(true);
    expect(save().getAttribute("aria-busy")).toBe("true");
    fireEvent.submit(form);
    await act(async () => write.resolve(json(saved(paid))));
    expect(save().disabled).toBe(true);
    expect(pick().matches(":disabled")).toBe(true);
    expect(menu().disabled).toBe(true);
    fireEvent.submit(form);
    await act(async () => read.resolve(json(page("Vex", 2, true))));
    expect(api).toHaveBeenCalledTimes(2);
    expect(save().disabled).toBe(false);
    expect(menu().disabled).toBe(false);
});
const fresh = page("Vex", 2, true);
test.each([
    ["offline", new Error("offline")],
    ["session", json({}, 401)],
    ["html", new Response("<html>")],
    ["actor", { ...fresh, recoveryKey: "model-options:other:gang:Vex" }],
    ["reused key", start],
    ["another fighter", page("Rook")],
    ["missing card", { ...fresh, card: null }],
    ["stale choices", { ...fresh, groups: start.groups }],
    [
        "external command",
        { ...fresh, commandHref: "https://elsewhere.example/cmd" },
    ],
])("retries only the read after acknowledgement and %s", async (_, failure) => {
    const api = network(saved(paid), failure, fresh);
    const toasts = captureSuccessToasts();
    const { user } = open();
    await user.click(pick());
    await user.click(save());
    await screen.findByText(/25¢ charged. The updated options/);
    expect(save().disabled).toBe(true);
    expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
    fireEvent.submit(save().closest("form")!);
    await user.click(button("Retry load"));
    await screen.findByText(paid);
    expect(writes(api)).toHaveLength(1);
    expect(toasts).toEqual([paid]);
    expect(screen.getByText("95¢")).toBeTruthy();
});

test.each([
    ["lost response", new Error("offline")],
    ["different key", saved(paid, "Vex19")],
    ["different gang", { ...saved(paid), gang: "other" }],
    ["different fighter", { ...saved(paid), modelKey: "Rook" }],
    [
        "different link",
        { ...saved(paid), nextUrl: "https://elsewhere.example/" },
    ],
])(
    "recovers the same choices with fresh credentials after a %s",
    async (_, failure) => {
        const api = network(
            failure,
            { ...saved(paid), replayed: true },
            page("Vex", 3, true),
        );
        const { user, unmount, navigate } = open();
        await user.click(pick());
        await user.click(save());
        await screen.findByRole("button", { name: "Retry save" });
        expect(navigate).not.toHaveBeenCalled();
        expect(menu().disabled).toBe(true);
        expect(sessionStorage.getItem(start.recoveryKey)).not.toContain(
            "csrfmiddlewaretoken",
        );
        expect(location.search).toBe("?recover=1");
        unmount();
        open(fresh);
        expect(pick().checked).toBe(true);
        expect(pick().matches(":disabled")).toBe(true);
        await user.click(button("Retry save"));
        await screen.findByText(paid);
        const [first, retry] = writes(api);
        expect(retry.get("csrfmiddlewaretoken")).toBe("token-Vex2");
        first.delete("csrfmiddlewaretoken");
        retry.delete("csrfmiddlewaretoken");
        expect([...retry]).toEqual([...first]);
        expect(sessionStorage.getItem(start.recoveryKey)).toBeNull();
    },
);

const cardKey = "equip:actor:gang:card:Vex";
const increment = () => button("Add one to Ammo");
const hide = () => button("Dismiss Skills");
function receipt(init: RequestInit, scope = cardKey) {
    return json({
        requestKey: (init.body as URLSearchParams).get("request_key"),
        cardKey: scope,
        notice: "Saved.",
    });
}
function refreshed(version = 2) {
    const next = page("Vex", version);
    next.card = structuredClone(next.card!);
    const part = next.card.details[0].parts[0];
    if (part.kind !== "counter") throw new Error("Expected a counter");
    part.value = 6;
    return next;
}

function dialogs() {
    HTMLDialogElement.prototype.showModal = function () {
        this.open = true;
    };
    HTMLDialogElement.prototype.close = function () {
        this.open = false;
    };
}

test("counter steps keep the signed choices and refresh once after the final click", async () => {
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
        release = resolve;
    });
    const api = network()
        .mockImplementationOnce(async (_url, init) => {
            await gate;
            return receipt(init);
        })
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json(refreshed()))
        .mockResolvedValueOnce(json(saved(paid)))
        .mockResolvedValueOnce(json(page("Vex", 3, true)));
    const { user, navigate } = open();
    await user.click(pick());
    const first = increment();
    expect(first.closest("form")).toBeNull();
    first.focus();
    fireEvent.click(first);
    fireEvent.click(first);
    fireEvent.click(first);
    expect(api).toHaveBeenCalledOnce();
    expect(save().disabled && menu().disabled).toBe(true);
    expect(hide().matches(":disabled")).toBe(true);
    fireEvent.submit(save().closest("form")!);
    await pop("Rook");
    expect(location.pathname).toBe(start.action);
    release();
    await waitFor(() => expect(save().disabled).toBe(false));
    expect(api.mock.calls.map(([url]) => url)).toEqual([
        "/counter/",
        "/counter/",
        "/counter/",
        start.action,
    ]);
    expect(
        new Set(writes(api).map((body) => body.get("request_key"))).size,
    ).toBe(3);
    for (const body of writes(api)) {
        expect(Object.fromEntries(body)).toMatchObject({
            card_key: cardKey,
            change: "1",
            gang: "gang",
            model: "Vex",
            source: "model",
        });
        expect(body.has("selection")).toBe(false);
    }
    expect(screen.getByText("6")).toBeTruthy();
    expect(document.activeElement).toBe(increment());
    expect(pick().checked).toBe(true);
    await user.click(save());
    await screen.findByText(paid);
    expect(Object.fromEntries(writes(api)[3])).toMatchObject({
        request_key: "Vex1",
        snapshot: "offer-Vex1",
        selection: '["sword"]',
        csrfmiddlewaretoken: "token-Vex2",
    });
    expect(navigate).not.toHaveBeenCalled();
});

test("dismissal keeps the option draft and retries only the failed read", async () => {
    const toasts = captureSuccessToasts();
    const next = page("Vex", 2);
    next.card = { ...next.card!, details: next.card!.details.slice(0, 1) };
    const api = network()
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json({}, 503))
        .mockResolvedValueOnce(json(next));
    const { user } = open();
    await user.click(pick());
    await user.click(hide());
    const retry = await screen.findByRole("button", { name: "Retry load" });
    expect(save().disabled).toBe(true);
    expect(increment().matches(":disabled")).toBe(true);
    expect(pick().checked).toBe(true);
    expect(sessionStorage.getItem(cardKey)).toBeNull();
    expect(toasts).toEqual([]);
    expect(
        screen.getByText(/Saved\. The updated options could not be loaded/),
    ).toBeTruthy();
    await user.click(retry);
    await waitFor(() =>
        expect(
            screen.queryByRole("button", { name: "Dismiss Skills" }),
        ).toBeNull(),
    );
    expect(toasts).toEqual(["Saved."]);
    expect(api.mock.calls.map(([url]) => url)).toEqual([
        "/dismiss/",
        start.action,
        start.action,
    ]);
    expect(writes(api)).toHaveLength(1);
    expect(Object.fromEntries(writes(api)[0])).toMatchObject({
        source: "model",
        back: "/equip/",
        card_key: cardKey,
    });
    expect(save().disabled).toBe(false);
    expect(pick().checked).toBe(true);
});

test("an interrupted step drops unsent clicks and retries the same key under fresh credentials", async () => {
    dialogs();
    let interrupt!: (error: Error) => void;
    const gate = new Promise<Response>((_, reject) => {
        interrupt = reject;
    });
    const api = network(gate)
        .mockImplementationOnce(async (_url, init) =>
            receipt(init, "another-model"),
        )
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json(page("Vex", 3)));
    const { user, unmount } = open();
    await user.click(pick());
    await user.click(increment());
    await user.click(increment());
    await user.click(increment());
    interrupt(new TypeError("connection lost"));
    await screen.findByText(/2 more counter changes were not sent/);
    expect(writes(api)).toHaveLength(1);
    expect(save().disabled).toBe(true);
    const key = writes(api)[0].get("request_key");
    expect(key).toBeTruthy();
    expect(sessionStorage.getItem(cardKey)).not.toContain("token-Vex1");
    await user.click(button("Retry save"));
    await waitFor(() =>
        expect(button("Retry save").matches(":disabled")).toBe(false),
    );
    expect(pick().checked).toBe(true);
    expect(sessionStorage.getItem(cardKey)).toBeTruthy();
    unmount();
    const other = open(page("Rook"));
    expect(screen.queryByRole("dialog")).toBeNull();
    other.unmount();
    open(page("Vex", 2));
    expect(save().disabled).toBe(true);
    expect(writes(api)).toHaveLength(2);
    await user.click(button("Retry save"));
    await waitFor(() => expect(save().disabled).toBe(false));
    expect(writes(api).map((b) => b.get("request_key"))).toEqual([
        key,
        key,
        key,
    ]);
    expect(writes(api)[2].get("csrfmiddlewaretoken")).toBe("token-Vex2");
    expect(sessionStorage.getItem(cardKey)).toBeNull();
    expect(api).toHaveBeenCalledTimes(4);
});

test("signing back in cannot send an uncertain change to a different owner or fighter", async () => {
    dialogs();
    const api = network(
        new TypeError("disconnected"),
        json({}, 403),
        { ...page("Vex", 2), navigationKey: "equip:other:gang" },
        page("Vex", 3),
    )
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json(page("Vex", 4)));
    const { user } = open();
    await user.click(pick());
    await user.click(increment());
    const retry = await screen.findByRole("button", { name: "Retry save" });
    expect(screen.queryByRole("link", { name: "Sign in again" })).toBeNull();
    await user.click(retry);
    const link = await screen.findByRole("link", { name: "Sign in again" });
    expect(link.getAttribute("target")).toBe("_blank");
    expect(link.getAttribute("href")).toBe(start.signInHref);
    expect(document.activeElement).toBe(
        screen.getByRole("alert", { name: "Save errors" }),
    );
    await user.click(button("Retry save"));
    await waitFor(() => expect(api).toHaveBeenCalledTimes(3));
    expect(writes(api)).toHaveLength(2);
    expect(sessionStorage.getItem(cardKey)).toBeTruthy();
    await user.click(await screen.findByRole("button", { name: "Retry save" }));
    await waitFor(() => expect(save().disabled).toBe(false));
    const [sent, rejected, confirmed] = writes(api);
    expect(confirmed.get("csrfmiddlewaretoken")).toBe("token-Vex3");
    expect(sent.get("request_key")).toBe(rejected.get("request_key"));
    for (const body of [sent, confirmed]) body.delete("csrfmiddlewaretoken");
    expect([...confirmed]).toEqual([...sent]);
    expect(pick().checked).toBe(true);
    expect(sessionStorage.getItem(cardKey)).toBeNull();
});

test("a counter read cannot silently update the price on a held selection", async () => {
    const changed = page("Vex", 2);
    changed.groups[0].options[0].price = 40;
    const api = network()
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json(changed))
        .mockResolvedValueOnce(
            json({
                ...changed,
                values: { ...changed.values, request_key: "Vex3" },
            }),
        );
    const { user } = open();
    await user.click(pick());
    await user.click(increment());
    const review = await screen.findByRole("button", {
        name: "Review current options",
    });
    expect(pick().checked && pick().matches(":disabled")).toBe(true);
    expect(screen.queryByRole("button", { name: "Save options" })).toBeNull();
    await user.click(review);
    await screen.findByRole("button", { name: "Save options" });
    expect(pick().checked).toBe(false);
    expect(writes(api)).toHaveLength(1);
});

test("a failed refresh on a fighter with no options can still be retried", async () => {
    const simple = { ...start, groups: [] };
    const api = network()
        .mockImplementationOnce(async (_url, init) => receipt(init))
        .mockResolvedValueOnce(json({}, 503))
        .mockResolvedValueOnce(json({ ...page("Vex", 2), groups: [] }));
    const { user } = open(simple);
    await user.click(increment());
    await user.click(await screen.findByRole("button", { name: "Retry load" }));
    await waitFor(() => expect(increment().matches(":disabled")).toBe(false));
    expect(writes(api)).toHaveLength(1);
});
