import Inset from "./tabs/30-inset";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import Assets from "./bulk-selection/10-campaign-assets";
import Minimum from "./counter-adjustment/10-at-the-minimum";
import Empty from "./counter-adjustment/20-starting-at-zero";

it("keeps the selection count and master checkbox in sync with the assets", async () => {
    const user = userEvent.setup();
    render(<Assets />);
    const [all, ...assets] = screen.getAllByRole<HTMLInputElement>("checkbox");
    const count = screen.getByRole("status");

    expect(all.indeterminate).toBe(true);
    expect(count.textContent).toBe("1 selected");
    await user.click(all);
    expect(assets.every((asset) => asset.checked)).toBe(true);
    expect(count.textContent).toBe("3 selected");
    await user.click(screen.getByRole("button", { name: "None" }));
    expect(assets.every((asset) => !asset.checked)).toBe(true);
    expect(count.textContent).toBe("0 selected");
    await user.click(assets[0]);
    expect(all.indeterminate).toBe(true);
    await user.click(screen.getByRole("button", { name: "All" }));
    expect(all.checked).toBe(true);
    expect(all.indeterminate).toBe(false);
});

it("keeps contributions at the minimum and previews a new change locally", async () => {
    const user = userEvent.setup();
    render(<Minimum />);
    const change = screen.getByRole<HTMLInputElement>("spinbutton");
    expect(change.form).toBeNull();
    expect(change.value).toBe("-3");
    expect(screen.getByText("-2")).toBeTruthy();
    expect(screen.getByText("The minimum total is 3.")).toBeTruthy();
    await user.clear(change);
    expect(screen.getByText("5")).toBeTruthy();
    await user.type(change, "2");
    expect(screen.getByText("7")).toBeTruthy();
    expect(screen.getByText("3 from contributions")).toBeTruthy();
});

it("explains a removal at zero until a positive change is entered", async () => {
    const user = userEvent.setup();
    render(<Empty />);
    const change = screen.getByRole("spinbutton");
    await user.type(change, "-1");
    expect(screen.getByText(/The recorded value is 0/)).toBeTruthy();
    await user.clear(change);
    await user.type(change, "4");
    expect(screen.queryByText(/The recorded value is 0/)).toBeNull();
    expect(screen.getByText("+4")).toBeTruthy();
});

it("keeps inset actions out of the tablist and its arrow key order", async () => {
    const user = userEvent.setup();
    render(<Inset />);
    await user.click(screen.getByRole("tab", { name: "Notes" }));
    await user.keyboard("{ArrowRight}");
    expect(document.activeElement).toBe(
        screen.getByRole("tab", { name: "Card" }),
    );
    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "Show picture" }),
    );
    await user.click(
        screen.getByRole("button", { name: "More actions for Vex" }),
    );
    await user.keyboard("{Escape}");
    expect(screen.getByRole("tabpanel", { name: "Card" })).toBeTruthy();
});
