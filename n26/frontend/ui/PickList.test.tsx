import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { PickList, type PickListProps } from "./PickList";

type Option = PickListProps["addable"][number];

const catfall: Option = {
    key: "catfall",
    name: "Catfall",
    detail: "",
    grantedBy: "",
    fixedBecause: "",
    picked: true,
};
const clamber: Option = {
    ...catfall,
    key: "clamber",
    name: "Clamber",
    picked: false,
};
const ironWill: Option = {
    ...clamber,
    key: "iron-will",
    name: "Iron Will",
};
const props: PickListProps = {
    name: "skills",
    groups: [],
    addable: [],
    addLabel: "Add a skill",
    placeholder: "Search",
    grouped: true,
    addedLabel: "Other sets",
    save: "Save skills",
    resetForm: "",
};

function picker(options: Option[], addable = [ironWill]) {
    return (
        <form>
            <PickList
                {...props}
                addable={addable}
                groups={[{ name: "Agility", caption: "", options }]}
            />
        </form>
    );
}

function posted() {
    return new FormData(document.querySelector("form")!).getAll("skills");
}

function saveButton() {
    return screen.getByRole<HTMLButtonElement>("button", {
        name: "Save skills",
    });
}

it("keeps only genuine edits across refreshes and follows later changes once they are satisfied", async () => {
    const user = userEvent.setup();
    const { rerender } = render(picker([catfall, clamber]));
    await user.click(screen.getByRole("checkbox", { name: "Catfall" }));
    await user.click(screen.getByRole("button", { name: "Add a skill" }));
    await user.click(screen.getByRole("menuitem", { name: "Iron Will" }));
    expect(posted()).toEqual(["iron-will"]);

    rerender(picker([catfall, { ...clamber, picked: true }, ironWill], []));
    expect(posted()).toEqual(["clamber", "iron-will"]);
    expect(saveButton().disabled).toBe(false);

    rerender(
        picker(
            [
                { ...catfall, picked: false },
                { ...clamber, picked: true },
                { ...ironWill, picked: true },
            ],
            [],
        ),
    );
    expect(posted()).toEqual(["clamber", "iron-will"]);
    expect(saveButton().disabled).toBe(true);

    rerender(picker([catfall, clamber]));
    expect(posted()).toEqual(["catfall"]);
    expect(saveButton().disabled).toBe(true);
});

it.each([{ grantedBy: "Scout" }, { fixedBecause: "Sell it from Equip" }])(
    "drops a removed option and respects an option fixed by the server (%j)",
    async (fixed) => {
        const user = userEvent.setup();
        const { rerender } = render(picker([catfall, clamber]));
        await user.click(screen.getByRole("checkbox", { name: "Catfall" }));
        await user.click(screen.getByRole("button", { name: "Add a skill" }));
        await user.click(screen.getByRole("menuitem", { name: "Iron Will" }));
        expect(saveButton().disabled).toBe(false);

        rerender(picker([{ ...catfall, ...fixed }, clamber], []));
        const held = screen.getByRole<HTMLInputElement>("checkbox", {
            name: /Catfall/,
        });
        expect(held.checked).toBe(true);
        expect(held.disabled).toBe(true);
        expect(
            screen.queryByRole("checkbox", { name: "Iron Will" }),
        ).toBeNull();
        expect(posted()).toEqual([]);
        expect(saveButton().disabled).toBe(true);

        rerender(picker([catfall, clamber]));
        expect(posted()).toEqual(["catfall"]);
        expect(saveButton().disabled).toBe(true);
        await user.click(screen.getByRole("button", { name: "Add a skill" }));
        expect(
            screen.getByRole("menuitem", { name: "Iron Will" }),
        ).toBeTruthy();
    },
);
