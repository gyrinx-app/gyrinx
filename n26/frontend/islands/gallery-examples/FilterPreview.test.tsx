import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import NoMatches from "./filter-form/20-no-matches";

it("clears only a plain click in the active filter preview", () => {
    render(<NoMatches />);
    const clear = screen.getByRole("link", { name: "Clear filters" });

    for (const modifiers of [
        { ctrlKey: true },
        { metaKey: true },
        { shiftKey: true },
        { altKey: true },
        { button: 1 },
    ]) {
        expect(fireEvent.click(clear, modifiers)).toBe(true);
        expect(screen.getByRole("status").textContent).toBe(
            "No battles match these filters.",
        );
    }
    expect(fireEvent.click(clear)).toBe(false);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
});
