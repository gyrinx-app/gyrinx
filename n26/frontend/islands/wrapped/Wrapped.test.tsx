import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { Wrapped, type WrappedProps } from "./Wrapped";

const message = { speaker: "Clerk", intro: "", message: "File found." };
const file: WrappedProps = {
    year: 2026,
    other: 2025,
    alternate: "/wrapped/2025/",
    home: "/",
    create: "/new/",
    player: "Ash",
    edition: "N23 + N26",
    reputation: "The loyalist",
    totals: [["Battles fought", 1]],
    cover: "cover.webp",
    cat: "cat.webp",
    opening: message,
    closing: message,
    comparison: ["N23", "N26"].map((edition) => ({
        edition,
        first: "",
        house: "Escher",
        weapon: "",
        gangs: 1,
        battles: 0,
    })),
    chapters: [
        {
            id: "bridge",
            art: "bridge",
            edition: "",
            image: "bridge.webp",
            title: "Changing of the guard",
            headline: "The loyalist",
            detail: "Same House.",
            entries: [],
            transmission: { ...message, intro: "Checking your allegiance." },
        },
    ],
};

beforeEach(() => {
    vi.useFakeTimers();
    vi.stubGlobal("matchMedia", () => ({ matches: true }));
    vi.stubGlobal("scrollTo", vi.fn());
    window.history.replaceState(null, "", "#bridge");
});
afterEach(() => {
    window.history.replaceState(null, "", "/");
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

it("introduces the comparison before revealing the table", () => {
    render(<Wrapped {...file} />);
    expect(screen.getByText(/Checking your allegiance/)).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
    act(() => {
        vi.advanceTimersByTime(4200);
    });
    expect(screen.getAllByText("Escher")).toHaveLength(2);
});

it("allows an immediate reveal and follows history to the record", () => {
    render(<Wrapped {...file} />);
    fireEvent.click(screen.getByRole("button", { name: /Reveal now/ }));
    expect(screen.getByRole("table")).toBeTruthy();
    window.history.replaceState(null, "", "#record");
    fireEvent(window, new HashChangeEvent("hashchange"));
    expect(screen.getByRole("button", { name: "Print record" })).toBeTruthy();
});

it("prints totals when the player has no individual chapters", () => {
    window.history.replaceState(null, "", "#record");
    render(<Wrapped {...file} edition="N26" comparison={[]} chapters={[]} />);
    expect(screen.getByText("Battles fought")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Print record" })).toBeTruthy();
});
