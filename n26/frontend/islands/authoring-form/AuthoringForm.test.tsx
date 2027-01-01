import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { AuthoringForm, type AuthoringFormProps } from "./AuthoringForm";

const field = {
    name: "name",
    id: "id_name",
    label: "Name",
    help: "What this is called.",
    required: true,
    kind: "text",
    errors: [] as string[],
    min: null,
    max: null,
    maxLength: 200,
    placeholder: "",
    accept: "",
    unionKind: "",
    unionOf: "",
    unionMember: "",
    extras: false,
    value: "",
};

const page: AuthoringFormProps = {
    action: "/n26/authoring/rule/new/",
    csrfToken: "csrf",
    multipart: false,
    submitLabel: "Create rule",
    cancelUrl: "/n26/authoring/rule/",
    alert: null,
    notes: [],
    sections: [
        {
            title: "",
            description: "",
            boxed: true,
            form: {
                fields: [
                    field,
                    {
                        ...field,
                        name: "thing_kind",
                        id: "id_thing_kind",
                        label: "Kind",
                        required: false,
                        kind: "select",
                        unionKind: "thing",
                        choices: [
                            { value: "", label: "Nothing" },
                            { value: "skill", label: "Skill" },
                            { value: "rule", label: "Rule" },
                        ],
                    },
                    {
                        ...field,
                        name: "thing_skill",
                        id: "id_thing_skill",
                        label: "Skill",
                        required: false,
                        kind: "select",
                        unionOf: "thing",
                        unionMember: "skill",
                        choices: [{ value: "1", label: "Nerves of Steel" }],
                    },
                ],
                extras: [
                    {
                        ...field,
                        name: "qualifier",
                        id: "id_qualifier",
                        label: "Qualifier",
                        required: false,
                        extras: true,
                    },
                ],
                extrasOpen: false,
                hidden: [],
                errors: [],
                multipart: false,
            },
        },
        {
            title: "Who can see it",
            description: "",
            boxed: true,
            form: {
                fields: [
                    {
                        ...field,
                        name: "staged",
                        id: "id_staged_section",
                        label: "Staged",
                        required: false,
                        kind: "checkbox",
                        checked: true,
                    },
                ],
                extras: [],
                extrasOpen: false,
                hidden: [],
                errors: [],
                multipart: false,
            },
        },
    ],
};

describe("AuthoringForm", () => {
    it("posts the same field names the Django form validates", () => {
        render(<AuthoringForm {...page} />);
        expect(screen.getByLabelText("Name *").getAttribute("name")).toBe(
            "name",
        );
        expect(
            screen
                .getByRole("button", { name: "Create rule" })
                .getAttribute("type"),
        ).toBe("submit");
        expect(
            screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
        ).toBe("/n26/authoring/rule/");
        expect(screen.getByText("Who can see it")).toBeTruthy();
    });

    it("hides union members that do not match the chosen kind", async () => {
        const user = userEvent.setup();
        render(<AuthoringForm {...page} />);
        const skill = document.querySelector('[name="thing_skill"]');
        expect(skill?.closest("[hidden]")).toBeTruthy();
        await user.selectOptions(screen.getByLabelText("Kind"), "skill");
        expect(
            document.querySelector('[name="thing_skill"]')?.closest("[hidden]"),
        ).toBeNull();
    });

    it("keeps qualifier fields in the form while the disclosure is closed", async () => {
        const user = userEvent.setup();
        render(<AuthoringForm {...page} />);
        const qualifier = document.querySelector('[name="qualifier"]');
        expect(qualifier).toBeTruthy();
        expect(qualifier?.closest("[hidden]")).toBeTruthy();
        await user.click(
            screen.getByRole("button", {
                name: "Qualifier and author help — only if you need them",
            }),
        );
        expect(
            document.querySelector('[name="qualifier"]')?.closest("[hidden]"),
        ).toBeNull();
    });

    it("shows union-marked fields when the kind select is absent", () => {
        const withoutKind: AuthoringFormProps = {
            ...page,
            sections: [
                {
                    ...page.sections[0],
                    form: {
                        ...page.sections[0].form,
                        fields: [
                            {
                                ...field,
                                name: "edit-price_override",
                                id: "id_edit-price_override",
                                label: "Price override",
                                required: false,
                                kind: "number",
                                unionOf: "thing",
                                unionMember: "weapon",
                            },
                        ],
                        extras: [],
                    },
                },
            ],
        };
        render(<AuthoringForm {...withoutKind} />);
        expect(
            document
                .querySelector('[name="edit-price_override"]')
                ?.closest("[hidden]"),
        ).toBeNull();
        expect(screen.getByLabelText("Price override")).toBeTruthy();
    });

    it("shows field errors beside the control", () => {
        const withErrors: AuthoringFormProps = {
            ...page,
            sections: [
                {
                    ...page.sections[0],
                    form: {
                        ...page.sections[0].form,
                        fields: [
                            {
                                ...field,
                                errors: ["This field is required."],
                            },
                        ],
                    },
                },
            ],
        };
        render(<AuthoringForm {...withErrors} />);
        expect(screen.getByText("This field is required.")).toBeTruthy();
        expect(
            screen.getByText("Please fix 1 issue in the form."),
        ).toBeTruthy();
    });
});
