import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { it, expect, vi, afterEach } from "vitest";
import { readView, CardRow, ViewMenu, useRosterView } from "./RosterView";
import type { Sheet } from "./sheet";

function Controls({ grouped = true, version = 0 } = {}) {
    const view = useRosterView({
        viewer: "owner",
        gangId: "a",
        layout: { groupVersion: version },
    } as Sheet);
    return <ViewMenu {...view} grouped={grouped} />;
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
it("disables grouping only while there are no groups and preserves the preferred layout", async () => {
    const user = userEvent.setup();
    const open = () =>
        user.click(screen.getByRole("button", { name: "Roster view" }));
    const option = (name: string) =>
        screen.getByRole("menuitemradio", { name });
    const toggle = () =>
        screen.getByRole("menuitemcheckbox", { name: "Show groups" });
    const active = () => screen.queryByTitle("Roster view (groups shown)");
    const { rerender } = render(<Controls />);
    expect(active()).toBeTruthy();
    expect(
        screen
            .getByRole("button", { name: "Roster view" })
            .querySelector("circle"),
    ).toBeNull();
    await open();
    await user.click(option("Row per group"));
    await open();
    await user.click(toggle());
    expect(active()).toBeNull();
    await open();
    expect(option("One row").getAttribute("aria-checked")).toBe("true");
    expect(toggle().getAttribute("aria-disabled")).toBeNull();
    rerender(<Controls grouped={false} />);
    expect(toggle().getAttribute("aria-disabled")).toBe("true");
    expect(toggle().getAttribute("aria-checked")).toBe("false");
    expect(screen.queryByText("Row per group")).toBeNull();
    await user.click(option("Large"));
    rerender(<Controls version={1} />);
    expect(active()).toBeTruthy();
    expect(
        screen
            .getByRole("button", { name: "Roster view" })
            .querySelector("circle"),
    ).toBeNull();
    await open();
    expect(toggle().getAttribute("aria-checked")).toBe("true");
    expect(option("Row per group").getAttribute("aria-checked")).toBe("true");
    expect(option("Large").getAttribute("aria-checked")).toBe("true");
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
