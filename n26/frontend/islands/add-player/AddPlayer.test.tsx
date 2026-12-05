import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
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

it("searches after a pause and leaves an empty search alone", () => {
    vi.useFakeTimers();
    const onNavigate = vi.fn();
    render(<AddPlayer {...page()} onNavigate={onNavigate} />);
    expect(screen.getByText("Nobody yet.")).toBeTruthy();
    expect(screen.getByText("Type a username to search.")).toBeTruthy();
    fireEvent.change(
        screen.getByRole("searchbox", { name: "Search by username" }),
        {
            target: { value: "vex" },
        },
    );
    expect(onNavigate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(onNavigate).toHaveBeenCalledWith(
        "/n26/campaigns/1/players/add/?q=vex",
    );
    onNavigate.mockClear();
    fireEvent.keyDown(
        screen.getByRole("searchbox", { name: "Search by username" }),
        { key: "Enter" },
    );
    expect(onNavigate).toHaveBeenCalledWith(
        "/n26/campaigns/1/players/add/?q=vex",
    );
    onNavigate.mockClear();
    vi.advanceTimersByTime(300);
    expect(onNavigate).toHaveBeenCalledWith(
        "/n26/campaigns/1/players/add/?q=vex",
    );
    vi.useRealTimers();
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
