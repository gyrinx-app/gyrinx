import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import Create from "./form-page/frame";
import Confirm from "./form-page/with-cancel";
import Grouped from "./pick-list/grouped";
import Skills from "./pick-list/long";

it.each([Skills, Grouped])(
    "practises editing and saving locally without removing granted skills",
    async (Example) => {
        const user = userEvent.setup();
        render(<Example />);
        const save = screen.getByRole<HTMLButtonElement>("button", {
            name: "Save skills",
        });
        const fixed = screen.getByRole<HTMLInputElement>("checkbox", {
            name: /Dodge/,
        });
        expect(fixed.disabled).toBe(true);
        expect(save.disabled).toBe(true);
        await user.click(screen.getByRole("button", { name: "Add a skill" }));
        await user.click(screen.getByRole("menuitem", { name: "Backstab" }));
        const extra = screen.getByRole<HTMLInputElement>("checkbox", {
            name: "Backstab",
        });
        expect(extra.checked).toBe(true);
        expect(save.disabled).toBe(false);
        expect(fireEvent.submit(save.form!)).toBe(false);
        expect(save.disabled).toBe(true);
        expect(fixed.checked).toBe(true);
        expect(screen.getByRole("status").textContent).toContain("Last save");
        await user.click(extra);
        expect(screen.queryByRole("checkbox", { name: "Backstab" })).toBeNull();
        expect(save.disabled).toBe(false);
        await user.click(save);
        expect(save.disabled).toBe(true);
        expect(fixed.checked).toBe(true);
    },
);

it("keeps the example create and delete actions inside the gallery", async () => {
    const user = userEvent.setup();
    render(
        <>
            <Create />
            <Confirm />
        </>,
    );
    await user.click(screen.getByRole("button", { name: "Create gang" }));
    expect(screen.queryByRole("status")).toBeNull();
    await user.type(screen.getByLabelText("Gang name *"), "Rivet Crew");
    await user.click(screen.getByRole("button", { name: "Create gang" }));
    expect(screen.getByRole("status").textContent).toContain(
        "No gang was created",
    );
    await user.click(screen.getByRole("link", { name: "Cancel" }));
    expect(screen.getByText("Deletion cancelled.")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Delete gang" }));
    expect(screen.getByText(/No gang was deleted/)).toBeTruthy();
});
