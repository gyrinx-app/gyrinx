import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import {
    AddPlayer,
    inviteHref,
    readPlayerPage,
    searchHref,
    type AddPlayerProps,
} from "./AddPlayer";

const vex = { name: "vex_ordo", href: "/user/@vex_ordo/", badge: null };

function page(overrides: Partial<AddPlayerProps> = {}): AddPlayerProps {
    return {
        action: "/n26/campaigns/1/players/add/",
        csrfToken: "csrf",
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

beforeEach(() => {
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
    return `<div data-react-name="add-player" data-react-props="player-props"></div><script id="player-props" type="application/json">${JSON.stringify(body)}</script>`;
}

it("reads the players island out of a page response", () => {
    const read = readPlayerPage(foundPage("Already asked"));
    expect(read?.people[0]?.note).toBe("Already asked");
    expect(readPlayerPage("<p>Missing</p>")).toBeNull();
});

it("refreshes a search in place and keeps the field", async () => {
    vi.useFakeTimers();
    const onNavigate = vi.fn();
    const fetchMock = vi.fn(
        async () =>
            new Response(foundPage(), {
                status: 200,
                headers: { "Content-Type": "text/html" },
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
            { credentials: "same-origin" },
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
        fireEvent.click(
            screen.getByRole("button", { name: "Search", exact: true }),
        );
        expect(fetchMock.mock.calls.length).toBeGreaterThanOrEqual(1);
    } finally {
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
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/campaigns/1/players/add/?q=vex");
});

it("ignores a second invitation while the first is still leaving the page", () => {
    render(
        <AddPlayer
            {...page({
                asking: {
                    id: "9",
                    name: "vex_ordo",
                    title: "Invite vex_ordo",
                    lead: "This will send a notification. They can accept or decline.",
                },
            })}
        />,
    );
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Send invitation",
    }).form!;
    const first = new Event("submit", { bubbles: true, cancelable: true });
    const second = new Event("submit", { bubbles: true, cancelable: true });
    act(() => {
        form.dispatchEvent(first);
        form.dispatchEvent(second);
    });
    expect(first.defaultPrevented).toBe(false);
    expect(second.defaultPrevented).toBe(true);
    expect(
        screen.getByRole<HTMLButtonElement>("button", {
            name: "Send invitation",
        }).disabled,
    ).toBe(true);
    act(() => {
        window.dispatchEvent(
            new PageTransitionEvent("pageshow", { persisted: true }),
        );
    });
    expect(
        screen.getByRole<HTMLButtonElement>("button", {
            name: "Send invitation",
        }).disabled,
    ).toBe(false);
});
