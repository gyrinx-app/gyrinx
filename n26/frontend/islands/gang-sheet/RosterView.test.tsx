import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { it, expect, vi, afterEach } from "vitest";
import { readView, CardRow, ViewMenu, useRosterView } from "./RosterView";
import type { Sheet } from "./sheet";

function Controls() {
    const view = useRosterView({ viewer: "owner", gangId: "a" } as Sheet);
    return <ViewMenu {...view} grouped />;
}
afterEach(() => {
    cleanup();
    localStorage.clear();
    vi.restoreAllMocks();
});

it("validates personal preferences and remembers them for each viewer", async () => {
    const key = "n26:roster-view:owner:a";
    for (const raw of ["null", "{", '{"width":"constructor","layout":"row"}']) {
        localStorage.setItem(key, raw);
        expect(readView(key)).toEqual({ width: "standard", layout: "grid" });
    }
    const user = userEvent.setup();
    render(<Controls />);
    await user.click(screen.getByRole("button", { name: "Roster view" }));
    await user.click(
        screen.getByRole("menuitemradio", { name: "Row per group" }),
    );
    expect(readView(key).layout).toBe("groups");
    expect(readView("n26:roster-view:reader:a").layout).toBe("grid");
    await user.click(screen.getByRole("button", { name: "Roster view" }));
    expect(
        screen.getByRole("menuitemradio", {
            name: "Row per group",
            checked: true,
        }),
    ).toBeTruthy();
});
it("shows the scroll position without a live announcement on each change", () => {
    const bounds = vi
        .spyOn(HTMLElement.prototype, "getBoundingClientRect")
        .mockImplementation(function (this: HTMLElement) {
            return new DOMRect(
                this.textContent === "Second" ? 320 : 0,
                0,
                320,
                400,
            );
        });
    render(
        <CardRow
            label="Scouts"
            cards={[
                <span key="first">First</span>,
                <span key="second">Second</span>,
            ]}
        />,
    );
    expect(screen.getByText("1 of 2")).toBeTruthy();
    expect(screen.queryByRole("status")).toBeNull();
    bounds.mockRestore();
});

it("scrolls the focused row and leaves card keys alone", () => {
    render(
        <CardRow
            label="Scouts"
            cards={[
                <button key="first">Card</button>,
                <span key="second">Second</span>,
            ]}
        />,
    );
    const row = screen.getByRole("group", { name: "Scouts" });
    row.scrollTo = vi.fn();
    fireEvent.keyDown(screen.getByText("Card"), { key: "ArrowRight" });
    expect(row.scrollTo).not.toHaveBeenCalled();
    for (const key of ["ArrowLeft", "ArrowRight", "Home", "End"])
        fireEvent.keyDown(row, { key });
    expect(row.scrollTo).toHaveBeenCalledTimes(4);
});
