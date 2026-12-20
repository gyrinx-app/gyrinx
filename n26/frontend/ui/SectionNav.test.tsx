import {
    act,
    cleanup,
    fireEvent,
    render,
    screen,
} from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { SectionNav } from "./SectionNav";

afterEach(() => {
    cleanup();
    window.history.replaceState(null, "", "/");
    vi.restoreAllMocks();
});

const items = [
    { id: "gangs", label: "Gangs" },
    { id: "battles", label: "Battles" },
    { id: "players", label: "Players" },
];

function page() {
    render(
        <>
            <SectionNav label="Campaign sections" items={items} />
            {items.map(({ id }) => (
                <section id={id} key={id} />
            ))}
        </>,
    );
}

it("links to the actual page sections and keeps their order", () => {
    page();
    expect(
        screen.getByRole("navigation", { name: "Campaign sections" }),
    ).toBeTruthy();
    const links = screen.getAllByRole("link");
    expect(links.map((link) => link.getAttribute("href"))).toEqual([
        "#gangs",
        "#battles",
        "#players",
    ]);
    expect(links[0].getAttribute("aria-current")).toBe("location");
});

it("marks the section at the reading edge, including after a change to a neighbouring column", () => {
    let positions = { gangs: 100, battles: 500, players: 950 };
    vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(
        function (this: HTMLElement) {
            const top = positions[this.id as keyof typeof positions] ?? 56;
            return {
                top,
                bottom: top + (this.id ? 400 : 44),
                height: this.id ? 400 : 44,
            } as DOMRect;
        },
    );
    page();
    const current = () => screen.getByRole("link", { current: "location" });
    expect(current().textContent).toBe("Gangs");
    positions = { gangs: -300, battles: 100, players: 550 };
    fireEvent.scroll(window);
    expect(current().textContent).toBe("Battles");
    expect(location.hash).toBe("");
    positions = { gangs: -300, battles: 100, players: 100 };
    act(() => window.history.pushState({}, "", "#players"));
    fireEvent(window, new Event("hashchange"));
    expect(current().textContent).toBe("Players");
    positions = { gangs: -300, battles: 116, players: 480 };
    fireEvent.scroll(window);
    expect(current().textContent).toBe("Battles");
    // Scroll tracking never rewrites the URL or steals focus.
    positions = { gangs: 100, battles: 500, players: 920 };
    fireEvent.scroll(window);
    expect(current().textContent).toBe("Gangs");
    expect(location.hash).toBe("#players");
    expect(document.activeElement).toBe(document.body);
});
