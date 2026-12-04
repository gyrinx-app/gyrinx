import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { expect, it } from "vitest";
import { Tabs } from "./Tabs";

function ExampleTabs() {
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
