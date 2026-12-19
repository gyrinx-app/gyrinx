import { captureSuccessToasts } from "../../test/toasts";
import {
    act,
    fireEvent,
    render,
    screen,
    waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
    AddPlayer,
    inviteHref,
    searchHref,
    type AddPlayerProps,
} from "./AddPlayer";

const vex = { name: "vex_ordo", href: "/user/@vex_ordo/", badge: null };

function page(overrides: Partial<AddPlayerProps> = {}): AddPlayerProps {
    return {
        action: "/n26/campaigns/1/players/add/",
        csrfToken: "csrf",
        viewer: "3",
        removing: null,
        query: "",
        badges: {},
        players: [],
        people: [],
        empty: "Nobody yet.",
        result: "Type a username to search.",
        asking: null,
        ...overrides,
    };
}

afterEach(() => {
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

beforeEach(() => {
    history.replaceState(null, "", page().action);
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.setAttribute("open", "");
        },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
        configurable: true,
        value(this: HTMLDialogElement) {
            this.removeAttribute("open");
        },
    });
});

it("builds the search and invitation addresses from the typed name", () => {
    expect(searchHref("/n26/campaigns/1/players/add/", "  ")).toBe(
        "/n26/campaigns/1/players/add/",
    );
    expect(searchHref("/n26/campaigns/1/players/add/", "vex ordo")).toBe(
        "/n26/campaigns/1/players/add/?q=vex+ordo",
    );
    expect(inviteHref("/n26/campaigns/1/players/add/", "vex", "9")).toBe(
        "/n26/campaigns/1/players/add/?q=vex&invite=9",
    );
});

function foundPage(note = "") {
    const body = page({
        query: "vex",
        result: "",
        people: [{ id: "9", person: vex, note }],
    });
    return JSON.stringify(body);
}

it("refreshes a search in place and keeps the field", async () => {
    vi.useFakeTimers();
    const onNavigate = vi.fn();
    const fetchMock = vi.fn(
        async () =>
            new Response(foundPage(), {
                status: 200,
                headers: { "Content-Type": "application/json" },
            }),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} onNavigate={onNavigate} />);
        const field = screen.getByRole<HTMLInputElement>("searchbox", {
            name: "Search by username",
        });
        field.focus();
        fireEvent.change(field, { target: { value: "vex" } });
        expect(fetchMock).not.toHaveBeenCalled();
        await act(async () => {
            vi.advanceTimersByTime(300);
            await Promise.resolve();
        });
        expect(fetchMock).toHaveBeenCalledWith(
            "/n26/campaigns/1/players/add/?q=vex",
            {
                credentials: "same-origin",
                headers: { Accept: "application/json" },
            },
        );
        expect(onNavigate).not.toHaveBeenCalled();
        expect(screen.getByRole("link", { name: "Invite" })).toBeTruthy();
        expect(document.activeElement).toBe(field);
    } finally {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});

it("searches immediately for Enter and the Search button", async () => {
    const fetchMock = vi.fn(
        async () => new Response(foundPage(), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} />);
        const field = screen.getByRole("searchbox", {
            name: "Search by username",
        });
        fireEvent.change(field, { target: { value: "vex" } });
        fireEvent.keyDown(field, { key: "Enter" });
        expect(
            await screen.findByRole("link", { name: "Invite" }),
        ).toBeTruthy();
        fireEvent.click(screen.getByRole("button", { name: "Search" }));
        expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(1);
    } finally {
        vi.unstubAllGlobals();
    }
});

it("drops a failed search once the username has changed", async () => {
    vi.useFakeTimers();
    let rejectFirst: (error: unknown) => void = () => {};
    const onNavigate = vi.fn();
    let calls = 0;
    const fetchMock = vi.fn((href: string) => {
        calls += 1;
        if (String(href).includes("q=vex")) {
            return new Promise<Response>((_resolve, reject) => {
                rejectFirst = reject;
            });
        }
        return Promise.resolve(new Response(foundPage(), { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} onNavigate={onNavigate} />);
        const field = screen.getByRole("searchbox", {
            name: "Search by username",
        });
        fireEvent.change(field, { target: { value: "vex" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        expect(calls).toBe(1);
        fireEvent.change(field, { target: { value: "nyx" } });
        await act(async () => {
            rejectFirst(new Error("down"));
            await Promise.resolve();
        });
        expect(onNavigate).not.toHaveBeenCalled();
        expect(field).toHaveProperty("value", "nyx");
        await act(async () => {
            vi.advanceTimersByTime(300);
            await Promise.resolve();
        });
        expect(fetchMock.mock.calls.map((call) => call[0])).toContain(
            "/n26/campaigns/1/players/add/?q=nyx",
        );
    } finally {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});

it("runs one search at a time and then reads the latest name", async () => {
    vi.useFakeTimers();
    let release: (response: Response) => void = () => {};
    const fetchMock = vi.fn(
        (_href: string) =>
            new Promise<Response>((resolve) => {
                release = resolve;
            }),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} />);
        const field = screen.getByRole("searchbox", {
            name: "Search by username",
        });
        const search = screen.getByRole("button", { name: "Search" });
        fireEvent.change(field, { target: { value: "v" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        expect(search.getAttribute("aria-busy")).toBe("true");
        fireEvent.change(field, { target: { value: "nyx" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        await act(async () => {
            release(new Response(foundPage(), { status: 200 }));
            await Promise.resolve();
        });
        expect(fetchMock.mock.calls.map((call) => call[0])).toEqual([
            "/n26/campaigns/1/players/add/?q=v",
            "/n26/campaigns/1/players/add/?q=nyx",
        ]);
    } finally {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});

it("Enter replaces a search that is still waiting on the same name", async () => {
    vi.useFakeTimers();
    let release: (response: Response) => void = () => {};
    const fetchMock = vi.fn(
        () =>
            new Promise<Response>((resolve) => {
                release = resolve;
            }),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} />);
        const field = screen.getByRole("searchbox", {
            name: "Search by username",
        });
        fireEvent.change(field, { target: { value: "vex" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        fireEvent.keyDown(field, { key: "Enter" });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        await act(async () => {
            release(new Response(foundPage("stale"), { status: 200 }));
            await Promise.resolve();
        });
        expect(screen.queryByText("stale")).toBeNull();
        expect(fetchMock).toHaveBeenCalledTimes(2);
        await act(async () => {
            release(new Response(foundPage("fresh"), { status: 200 }));
            await Promise.resolve();
        });
        expect(screen.getByText("fresh")).toBeTruthy();
    } finally {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});

it("does not run a queued search after the username has moved on", async () => {
    vi.useFakeTimers();
    let release: (response: Response) => void = () => {};
    const onNavigate = vi.fn();
    const fetchMock = vi.fn(
        (href: string) =>
            new Promise<Response>((resolve, reject) => {
                release = String(href).includes("q=vex")
                    ? () => reject(new Error("down"))
                    : (response) => resolve(response);
            }),
    );
    vi.stubGlobal("fetch", fetchMock);
    try {
        render(<AddPlayer {...page()} onNavigate={onNavigate} />);
        const field = screen.getByRole("searchbox", {
            name: "Search by username",
        });
        fireEvent.change(field, { target: { value: "v" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        fireEvent.change(field, { target: { value: "vex" } });
        await act(async () => {
            vi.advanceTimersByTime(300);
        });
        expect(fetchMock).toHaveBeenCalledTimes(1);
        fireEvent.change(field, { target: { value: "nyx" } });
        await act(async () => {
            release(new Response(foundPage("from vex"), { status: 200 }));
            await Promise.resolve();
        });
        expect(onNavigate).not.toHaveBeenCalled();
        expect(screen.queryByText("from vex")).toBeNull();
        expect(fetchMock).toHaveBeenCalledTimes(1);
        await act(async () => {
            vi.advanceTimersByTime(300);
            await Promise.resolve();
        });
        expect(fetchMock.mock.calls.map((call) => call[0])).toContain(
            "/n26/campaigns/1/players/add/?q=nyx",
        );
    } finally {
        vi.unstubAllGlobals();
        vi.useRealTimers();
    }
});

it("restores an invitation address without pushing another entry", async () => {
    const asking = {
        requestKey: "first",
        id: "9",
        name: "nyx",
        title: "Invite nyx",
        lead: "This will send a notification. They can accept or decline.",
    };
    const html = JSON.stringify(page({ query: "nyx", asking, result: "" }));
    vi.stubGlobal(
        "fetch",
        vi.fn(async () => new Response(html, { status: 200 })),
    );
    const push = vi.spyOn(history, "pushState");
    try {
        render(<AddPlayer {...page()} />);
        push.mockClear();
        window.history.pushState(
            null,
            "",
            "/n26/campaigns/1/players/add/?q=nyx&invite=9",
        );
        push.mockClear();
        await act(async () => {
            window.dispatchEvent(new PopStateEvent("popstate"));
            await Promise.resolve();
        });
        expect(
            screen.getByRole("heading", { name: "Invite nyx" }),
        ).toBeTruthy();
        expect(push).not.toHaveBeenCalled();
    } finally {
        push.mockRestore();
        vi.unstubAllGlobals();
    }
});

it("names who is already in and who can be invited", () => {
    render(
        <AddPlayer
            {...page({
                query: "vex",
                result: "",
                empty: "",
                players: [
                    {
                        id: "9",
                        person: vex,
                        state: { label: "Invited", color: "orange" },
                        removeHref: "/n26/campaigns/1/players/9/remove/",
                    },
                ],
                people: [
                    { id: "9", person: vex, note: "Already asked" },
                    {
                        id: "10",
                        person: {
                            name: "kesh",
                            href: "/user/@kesh/",
                            badge: null,
                        },
                        note: "",
                    },
                ],
            })}
        />,
    );
    expect(screen.getByText("Invited")).toBeTruthy();
    expect(screen.getByText("Already asked")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Remove vex_ordo" })
            .getAttribute("href"),
    ).toBe("/n26/campaigns/1/players/9/remove/");
    expect(
        screen.getByRole("link", { name: "Invite" }).getAttribute("href"),
    ).toBe("/n26/campaigns/1/players/add/?q=vex&invite=10");
});

it("posts the invitation message for the person named in the address", () => {
    render(
        <AddPlayer
            {...page({
                query: "vex",
                asking: {
                    requestKey: "first",
                    id: "9",
                    name: "vex_ordo",
                    title: "Invite vex_ordo",
                    lead: "This will send a notification. They can accept or decline.",
                },
            })}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Invite vex_ordo" }),
    ).toBeTruthy();
    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
        target: { value: "Sunday." },
    });
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Send invitation",
    }).form!;
    const data = new FormData(form);
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe("/n26/campaigns/1/players/add/");
    expect(data.get("user")).toBe("9");
    expect(data.get("message")).toBe("Sunday.");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(screen.getByRole("button", { name: "Cancel" })).toBeTruthy();
});

const asking = {
    requestKey: "first",
    id: "9",
    name: "vex_ordo",
    title: "Invite vex_ordo",
    lead: "",
};
const player = {
    id: "9",
    person: vex,
    state: { label: "Invited", color: "orange" as const },
    removeHref: "/n26/campaigns/1/players/9/remove/",
};
const result = { id: "9", person: vex, note: "" };
const initial = page({ query: "vex", people: [result], result: "" });
const invited = page({
    query: "vex",
    players: [player],
    empty: "",
    people: [{ ...result, note: "Already asked" }],
    result: "",
});
const success = {
    requestKey: "first",
    roster: invited,
    notice: "Invited vex_ordo.",
};

it("returns to search once when the invitation disappears", async () => {
    let finish!: (response: Response) => void;
    const search = new Promise<Response>((resolve) => {
        finish = resolve;
    });
    vi.stubGlobal(
        "fetch",
        vi
            .fn()
            .mockResolvedValueOnce(Response.json(initial))
            .mockReturnValueOnce(search),
    );
    render(<AddPlayer {...initial} />);
    const field = screen.getByRole("searchbox");
    const link = screen.getByRole("link", { name: "Invite" });
    fireEvent.click(link);
    await screen.findByText("That account is no longer available.");
    await waitFor(() => expect(document.activeElement).toBe(field));
    link.focus();
    history.replaceState(null, "", searchHref(initial.action, initial.query));
    act(() => {
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(document.activeElement).toBe(link);
    await act(async () => finish(Response.json(initial)));
    expect(
        screen.queryByText("That account is no longer available."),
    ).toBeNull();
    expect(document.activeElement).toBe(link);
});

it("updates the roster without losing the filtered results", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json({ ...initial, asking }))
        .mockResolvedValueOnce(Response.json(success));
    vi.stubGlobal("fetch", fetchMock);
    const onNavigate = vi.fn();
    render(<AddPlayer {...initial} onNavigate={onNavigate} />);
    const search = screen.getByRole("searchbox");
    const link = screen.getByRole("link", { name: "Invite" });
    fireEvent.click(link);
    const message = await screen.findByRole("textbox", { name: "Message" });
    expect(location.search).toBe("?q=vex&invite=9");
    fireEvent.change(message, { target: { value: "Sunday." } });
    const send = screen.getByRole<HTMLButtonElement>("button", {
        name: "Send invitation",
    });
    const form = send.form!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(send.disabled).toBe(true);
    await waitFor(() => expect(toasts).toEqual(["Invited vex_ordo."]));
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const [href, init] = fetchMock.mock.calls[1]!;
    expect(href).toBe(initial.action + "?q=vex");
    expect(Object.fromEntries(init.body)).toMatchObject({
        user: "9",
        message: "Sunday.",
        request_key: "first",
        csrfmiddlewaretoken: "csrf",
    });
    expect(screen.getByText("Already asked")).toBeTruthy();
    expect(screen.getByText("Invited")).toBeTruthy();
    expect(screen.getByRole("searchbox")).toBe(search);
    await waitFor(() => expect(document.activeElement).toBe(search));
    expect(search).toHaveProperty("value", "vex");
    expect(location.search).toBe("?q=vex");
    expect(onNavigate).not.toHaveBeenCalled();
});

it("retries the original invitation after a lost response and reload", async () => {
    const toasts = captureSuccessToasts();
    const fetchMock = vi
        .fn()
        .mockRejectedValueOnce(new Error("offline"))
        .mockResolvedValueOnce(Response.json(success));
    vi.stubGlobal("fetch", fetchMock);
    const form = render(<AddPlayer {...initial} asking={asking} />);
    fireEvent.change(screen.getByRole("textbox"), {
        target: { value: "Sunday." },
    });
    fireEvent.click(screen.getByRole("button", { name: "Send invitation" }));
    await screen.findByText("Retry save");
    form.unmount();
    render(
        <AddPlayer {...initial} asking={{ ...asking, requestKey: "new" }} />,
    );
    expect(screen.getByRole("textbox")).toHaveProperty("value", "Sunday.");
    expect(screen.getByRole("textbox")).toHaveProperty("disabled", true);
    fireEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await waitFor(() => expect(toasts).toEqual(["Invited vex_ordo."]));
    expect(fetchMock.mock.calls[1]![1].body.toString()).toBe(
        fetchMock.mock.calls[0]![1].body.toString(),
    );
    expect(sessionStorage.length).toBe(0);
});

it("reviews a stale removal before updating the roster", async () => {
    const toasts = captureSuccessToasts();
    const removing: NonNullable<AddPlayerProps["removing"]> = {
        title: "Remove vex_ordo?",
        lead: "",
        action: player.removeHref,
        csrfToken: "csrf",
        submitLabel: "Remove",
        submitVariant: "danger",
        cancelUrl: initial.action,
        cancelLabel: "Cancel",
        breadcrumbs: [],
        alerts: [],
        facts: [],
        checkbox: null,
        hidden: [],
        notes: [],
        sections: [],
        empty: "",
        bullets: [],
        errors: [],
        choice: {
            name: "gangs",
            legend: "Their gangs",
            items: ["Rust Kings"],
            options: [
                {
                    label: "Keep",
                    description: "",
                    value: "keep",
                    checked: true,
                },
                {
                    label: "Remove gangs",
                    description: "",
                    value: "remove",
                    checked: false,
                },
            ],
        },
        command: { viewer: "3", requestKey: "first", revision: "old" },
    };
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(Response.json({ ...invited, removing }))
        .mockResolvedValueOnce(
            Response.json(
                { errors: { __all__: ["Things changed."] } },
                { status: 409 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({
                ...invited,
                removing: {
                    ...removing,
                    command: {
                        ...removing.command,
                        requestKey: "second",
                        revision: "new",
                    },
                    choice: {
                        ...removing.choice,
                        items: ["Rust Kings", "Iron Hounds"],
                    },
                },
            }),
        )
        .mockResolvedValueOnce(
            Response.json({
                requestKey: "second",
                roster: initial,
                notice: "Removed vex_ordo.",
            }),
        );
    vi.stubGlobal("fetch", fetchMock);
    render(<AddPlayer {...invited} />);
    fireEvent.click(screen.getByRole("link", { name: "Remove vex_ordo" }));
    const remove = await screen.findByRole("button", { name: "Remove" });
    fireEvent.click(screen.getByLabelText("Remove gangs"));
    fireEvent.click(remove);
    expect(await screen.findByText("Things changed.")).toBeTruthy();
    expect(screen.getByText("Invited")).toBeTruthy();
    expect(fetchMock.mock.calls[1]![1].body.get("gangs")).toBe("remove");
    fireEvent.click(screen.getByRole("button", { name: "Review changes" }));
    const reviewed = await screen.findByRole("button", { name: "Remove" });
    expect(screen.getByText("Iron Hounds")).toBeTruthy();
    expect(screen.getByLabelText("Keep")).toHaveProperty("checked", true);
    fireEvent.click(reviewed);
    await waitFor(() => expect(toasts).toEqual(["Removed vex_ordo."]));
    expect(screen.getByRole("link", { name: "Invite" })).toBeTruthy();
    expect(Object.fromEntries(fetchMock.mock.calls[3]![1].body)).toMatchObject({
        request_key: "second",
        revision: "new",
        gangs: "keep",
    });
});

it("keeps Back guarded until the first submit completes", async () => {
    const toasts = captureSuccessToasts();
    let release: (response: Response) => void = () => {};
    const fetchMock = vi.fn(
        () =>
            new Promise<Response>((resolve) => {
                release = resolve;
            }),
    );
    vi.stubGlobal("fetch", fetchMock);
    history.replaceState(null, "", initial.action + "?q=vex&invite=9");
    render(<AddPlayer {...initial} asking={asking} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Send invitation",
    }).form!;
    fireEvent.submit(form);
    fireEvent.submit(form);
    await act(async () => {
        await Promise.resolve();
    });
    act(() => {
        history.replaceState(null, "", initial.action + "?q=vex");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(location.search).toBe("?q=vex&invite=9");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await act(async () => release(Response.json(success)));
    await waitFor(() => expect(toasts).toEqual(["Invited vex_ordo."]));
});
