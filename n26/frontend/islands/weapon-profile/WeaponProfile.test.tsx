import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import {
    WeaponProfile,
    type AuthoringField,
    type WeaponProfileProps,
} from "./WeaponProfile";

function field(
    overrides: Partial<AuthoringField> & Pick<AuthoringField, "name" | "label">,
): AuthoringField {
    return {
        id: `id_${overrides.name}`,
        required: false,
        help: "",
        kind: "text",
        value: "",
        checked: false,
        selected: [],
        errors: [],
        options: [],
        placeholder: "",
        maxLength: null,
        min: null,
        max: null,
        ...overrides,
    };
}

const editProps: WeaponProfileProps = {
    csrfToken: "csrf",
    mode: "edit",
    hidden: [],
    fields: [
        field({ name: "edit-name", label: "Name", value: "Warp round" }),
        field({
            name: "edit-price",
            label: "Price",
            kind: "number",
            value: "10",
        }),
        field({
            name: "edit-is_exclusive",
            label: "Is exclusive",
            kind: "checkbox",
        }),
        field({
            name: "edit-traits",
            label: "Traits",
            kind: "selectmultiple",
            selected: ["trait-1"],
            options: [
                { value: "trait-1", label: "Rapid Fire (1)", selected: true },
                { value: "trait-2", label: "Unwieldy", selected: false },
            ],
        }),
    ],
    extras: [
        field({ name: "edit-qualifier", label: "Qualifier" }),
        field({
            name: "edit-library_author_help",
            label: "Library author help",
            kind: "textarea",
        }),
    ],
    extrasOpen: false,
    extrasLabel: "Qualifier and author help — only if you need them",
    errors: [],
    multipart: false,
    sectionTitle: "This weapon profile",
    fieldsTitle: "",
    staged: null,
    stagedTitle: "",
    statline: {
        title: "Weapon",
        description:
            "An empty box is a characteristic this weapon profile does not have; a card prints it as a dash.",
        cells: [
            {
                name: "statline-short_range",
                shortName: "SR",
                fullName: "Short Range",
                value: '8"',
                placeholder: '4"',
                error: "",
            },
        ],
    },
    statlineMissing: "",
    submitLabel: "Save changes",
    cancelUrl: "",
    backUrl: "/n26/authoring/weapon/1/",
    backLabel: "Back to Autogun",
};

const addProps: WeaponProfileProps = {
    ...editProps,
    mode: "add",
    fields: [
        field({ name: "name", label: "Name" }),
        field({ name: "price", label: "Price", kind: "number", value: "0" }),
        field({
            name: "traits",
            label: "Traits",
            kind: "selectmultiple",
            options: [
                { value: "trait-1", label: "Rapid Fire (1)", selected: false },
            ],
        }),
    ],
    extras: [field({ name: "qualifier", label: "Qualifier" })],
    sectionTitle: "",
    staged: field({
        name: "staged",
        label: "Staged",
        kind: "checkbox",
        checked: true,
        help: "Players cannot add staged content to gangs until you put it live. Existing gangs keep what they already hold.",
    }),
    stagedTitle: "Who can see it",
    submitLabel: "Add weapon profile",
    cancelUrl: "/n26/authoring/weapon/1/",
    backUrl: "",
    backLabel: "",
};

describe("WeaponProfile", () => {
    it("draws the edit form in boxed sections and posts native field names", () => {
        render(<WeaponProfile {...editProps} />);
        expect(
            screen.getByRole("heading", { name: "This weapon profile" }),
        ).toBeTruthy();
        expect(screen.getByDisplayValue("Warp round")).toHaveProperty(
            "name",
            "edit-name",
        );
        expect(screen.getByLabelText("Short Range")).toHaveProperty(
            "name",
            "statline-short_range",
        );
        const traits = screen.getByLabelText("Traits") as HTMLSelectElement;
        expect(traits.multiple).toBe(true);
        expect(traits.name).toBe("edit-traits");
        expect(
            screen.getByRole("button", { name: "Save changes" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Back to Autogun" }),
        ).toHaveProperty(
            "href",
            "http://localhost:3000/n26/authoring/weapon/1/",
        );
        expect(
            screen.getByLabelText("Qualifier").closest("[hidden]"),
        ).toBeTruthy();
        const form = screen
            .getByRole("button", { name: "Save changes" })
            .closest("form")!;
        expect(form.querySelector('[name="edit-qualifier"]')).toBeTruthy();
        expect(
            form.querySelector('[name="edit-library_author_help"]'),
        ).toBeTruthy();
    });

    it("opens qualifier and author help from the existing disclosure label", async () => {
        const user = userEvent.setup();
        render(<WeaponProfile {...editProps} />);
        await user.click(
            screen.getByRole("button", {
                name: "Qualifier and author help — only if you need them",
            }),
        );
        expect(screen.getByLabelText("Qualifier")).toBeTruthy();
        expect(screen.getByLabelText("Library author help")).toBeTruthy();
    });

    it("draws the add form with staged visibility and cancel", () => {
        render(<WeaponProfile {...addProps} />);
        expect(
            screen.getByRole("heading", { name: "Who can see it" }),
        ).toBeTruthy();
        expect(screen.getByRole("switch", { name: "Staged" })).toHaveProperty(
            "ariaChecked",
            "true",
        );
        const traits = screen.getByLabelText("Traits") as HTMLSelectElement;
        expect(traits.multiple).toBe(true);
        expect(traits.name).toBe("traits");
        expect(
            screen.getByRole("button", { name: "Add weapon profile" }),
        ).toBeTruthy();
        expect(screen.getByRole("link", { name: "Cancel" })).toBeTruthy();
    });

    it("shows field errors and the missing-statline message", () => {
        render(
            <WeaponProfile
                {...editProps}
                fields={[
                    field({
                        name: "edit-name",
                        label: "Name",
                        value: "",
                        errors: [
                            "This weapon already has its own unnamed line. Give this profile a name.",
                        ],
                    }),
                ]}
                extras={[]}
                statline={null}
                statlineMissing="Club has no statline shape set, so its weapon profiles carry no stats."
            />,
        );
        expect(
            screen.getByText(
                "This weapon already has its own unnamed line. Give this profile a name.",
            ),
        ).toBeTruthy();
        expect(
            screen.getByText(
                "Club has no statline shape set, so its weapon profiles carry no stats.",
            ),
        ).toBeTruthy();
        expect(
            screen.getByText("Please fix 1 issue in the form."),
        ).toBeTruthy();
    });
});
