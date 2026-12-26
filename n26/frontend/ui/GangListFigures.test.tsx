import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { GangListFigures } from "./index";

const gang = {
    models: 4,
    rating: 360,
    credits: 1037,
    equipment: 100,
    wealth: 1497,
};

it("leads with the model count and gives each figure a keyboard explanation", async () => {
    const user = userEvent.setup();
    render(<GangListFigures gang={gang} />);
    expect(
        screen.getAllByRole("definition").map((cell) => cell.textContent),
    ).toEqual(["4", "360¢", "1037¢", "100¢", "1497¢"]);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.queryByRole("button")).toBeNull();
    for (const label of [
        "Models in the gang",
        "Rating",
        "Credits",
        "Stashed equipment value",
        "Wealth",
    ]) {
        await user.tab();
        expect(screen.getByRole("tooltip").textContent).toBe(label);
    }
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("tooltip")).toBeNull();
});

it("uses the help cursor on each figure heading", () => {
    const { container } = render(<GangListFigures gang={gang} />);
    const headings = [...container.querySelectorAll("dt")];
    expect(headings).toHaveLength(5);
    for (const heading of headings) {
        expect(heading.className.split(/\s+/)).toContain("cursor-help");
    }
});

it("keeps the difference between zero and unlimited credits", () => {
    const { rerender } = render(
        <GangListFigures gang={{ ...gang, credits: 0 }} />,
    );
    expect(screen.getByText("0¢")).toBeTruthy();
    rerender(<GangListFigures gang={{ ...gang, credits: null }} />);
    expect(screen.getByText("—")).toBeTruthy();
});

it("keeps a tapped label or unlimited balance explained until dismissal", async () => {
    const user = userEvent.setup();
    render(<GangListFigures gang={{ ...gang, credits: null }} />);
    await user.click(screen.getByText("R"));
    expect(screen.getByRole("tooltip").textContent).toBe("Rating");
    await user.click(screen.getByText("—"));
    expect(screen.getByRole("tooltip").textContent).toBe("Unlimited credits");
    await user.click(document.body);
    expect(screen.queryByRole("tooltip")).toBeNull();
});
