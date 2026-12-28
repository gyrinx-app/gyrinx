import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";
import { Tabs } from "./Tabs";

function ExampleTabs({ wide = false }: { wide?: boolean }) {
    const [selected, setSelected] = useState("first");
    return (
        <Tabs
            label="Editor sections"
            tabs={[
                {
                    id: "first",
                    label: "First",
                    content: <input aria-label="Name" />,
                },
                { id: "second", label: "Second", content: "Second panel" },
                { id: "third", label: "Third", content: "Third panel" },
            ]}
            value={selected}
            showAllPanels={wide}
            onChange={setSelected}
        />
    );
}

it("links each tab to its own panel and retains input when switching panels", async () => {
    const user = userEvent.setup();
    render(<ExampleTabs />);
    expect(
        screen.getByRole("tablist", { name: "Editor sections" }),
    ).toBeTruthy();
    const first = screen.getByRole("tab", { name: "First" });
    const third = screen.getByRole("tab", { name: "Third" });
    const input = screen.getByRole<HTMLInputElement>("textbox", {
        name: "Name",
    });
    await user.type(input, "Unsaved");
    await user.click(first);
    await user.keyboard("{ArrowLeft}");
    expect(document.activeElement).toBe(third);
    const panel = screen.getByRole("tabpanel", { name: "Third" });
    expect(third.getAttribute("aria-controls")).toBe(panel.id);
    expect(panel.getAttribute("aria-labelledby")).toBe(third.id);
    expect(screen.queryByRole("textbox", { name: "Name" })).toBeNull();

    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(first);
    expect(screen.getByRole("textbox", { name: "Name" })).toBe(input);
    expect(input.value).toBe("Unsaved");
});

it("can show all panels without discarding tab contents or the last selection", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<ExampleTabs />);
    const input = screen.getByRole<HTMLInputElement>("textbox");
    await user.type(input, "Vex");
    await user.click(screen.getByRole("tab", { name: "Second" }));

    rerender(<ExampleTabs wide />);
    expect(screen.queryByRole("tablist")).toBeNull();
    expect(screen.queryByRole("tabpanel")).toBeNull();
    expect(screen.getByRole("textbox")).toBe(input);
    expect(input.value).toBe("Vex");
    expect(screen.getByText("Second panel").hidden).toBe(false);
    expect(screen.getByText("Third panel").hidden).toBe(false);

    rerender(<ExampleTabs />);
    expect(screen.getByRole("tab", { selected: true }).textContent).toBe(
        "Second",
    );
    expect(screen.queryByRole("textbox")).toBeNull();
    await user.click(screen.getByRole("tab", { name: "First" }));
    expect(screen.getByRole("textbox")).toBe(input);
});
