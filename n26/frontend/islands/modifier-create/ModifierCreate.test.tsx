import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ModifierCreate, type ModifierCreateProps } from "./ModifierCreate";

const picker: ModifierCreateProps["kindPicker"] = {
    submitLabel: "Continue →",
    served: { scope: "", effect: "" },
    scope: {
        name: "scope_kind",
        legend: "Who it reaches",
        cards: [
            {
                value: "targets_model",
                label: "The model carrying it",
                description: "Reaches one model.",
                example: "A fighter gains a subtype.",
                produces: "model",
                checked: false,
                disabled: false,
                reason: "",
                deprecated: false,
            },
        ],
    },
    effect: {
        name: "effect_kind",
        legend: "What it does",
        cards: [
            {
                value: "ef_adds",
                label: "Gives something",
                description: "Adds kit.",
                example: "Adds Mounted.",
                accepts: ["model"],
                checked: false,
            },
            {
                value: "ef_changes_stat",
                label: "Changes a characteristic",
                description: "Alters a stat.",
                example: "Worsens Strength.",
                accepts: ["model"],
                checked: false,
            },
        ],
    },
};

const field = (
    overrides: Partial<
        ModifierCreateProps["composer"] extends infer C
            ? C extends { whatFields: { fields: Array<infer F> } }
                ? F
                : never
            : never
    > = {},
) => ({
    kind: "select" as const,
    htmlName: "what-thing_kind",
    id: "id_what-thing_kind",
    label: "Kind",
    helpText: "",
    required: true,
    value: "subtype",
    errors: [],
    attrs: { "data-union-kind": "thing" },
    placeholder: "",
    options: [
        { value: "subtype", label: "Subtype" },
        { value: "skill", label: "Skill" },
    ],
    ...overrides,
});

const page: ModifierCreateProps = {
    title: "New modifier",
    lead: "Pick who it reaches and what it does; the fields for both follow.",
    intro: "What this makes is reusable: it does nothing until you attach it to something.",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "Modifiers", href: "/n26/authoring/modifiers/" },
        { label: "New" },
    ],
    action: "/n26/authoring/modifiers/new/",
    csrfToken: "csrf",
    carrier: null,
    kindPicker: picker,
    composer: {
        scopeKind: "targets_model",
        effectKind: "ef_adds",
        errors: [],
        whoTitle: "Who it reaches",
        whatTitle: "What it does",
        whoFields: { hidden: [], fields: [] },
        whatFields: {
            hidden: [],
            fields: [
                field({ value: "" }),
                field({
                    htmlName: "what-thing_subtype",
                    id: "id_what-thing_subtype",
                    label: "Subtype",
                    required: false,
                    value: "",
                    attrs: {
                        "data-union-of": "thing",
                        "data-union-member": "subtype",
                    },
                    options: [{ value: "1", label: "Mounted" }],
                }),
                field({
                    htmlName: "what-thing_skill",
                    id: "id_what-thing_skill",
                    label: "Skill",
                    required: false,
                    value: "",
                    attrs: {
                        "data-union-of": "thing",
                        "data-union-member": "skill",
                    },
                    options: [{ value: "2", label: "Nerves of Steel" }],
                }),
            ],
        },
        conditions: {
            management: [
                { htmlName: "conditions-TOTAL_FORMS", value: "1" },
                { htmlName: "conditions-INITIAL_FORMS", value: "0" },
            ],
            chips: [
                {
                    index: 0,
                    fields: {
                        hidden: [],
                        fields: [
                            field({
                                htmlName: "conditions-0-kind",
                                id: "id_conditions-0-kind",
                                label: "Kind",
                                attrs: {},
                                options: [
                                    {
                                        value: "has_subtypes",
                                        label: "Has subtypes",
                                    },
                                ],
                                value: "has_subtypes",
                            }),
                        ],
                    },
                },
            ],
        },
        addConditionHref: "?chips=2",
        addConditionLabel: "Add a condition",
        removeConditionLabel: "Remove this condition",
        name: field({
            kind: "text",
            htmlName: "name",
            id: "id_name",
            label: "Name",
            required: false,
            value: "",
            attrs: {},
            options: undefined,
        }),
        naming: null,
        submitLabel: "Create modifier",
        cancelUrl: "/n26/authoring/modifiers/",
    },
};

describe("ModifierCreate", () => {
    it("keeps the heading and intro outside the boxed composer", () => {
        render(<ModifierCreate {...page} />);
        expect(
            screen.getByRole("heading", { name: "New modifier" }),
        ).toBeTruthy();
        expect(screen.getByText(/What this makes is reusable/)).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Create modifier" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
        ).toBe("/n26/authoring/modifiers/");
    });

    it("enables Continue after a new kind pair is chosen", async () => {
        const user = userEvent.setup();
        render(<ModifierCreate {...page} composer={null} />);
        const submit = screen.getByRole("button", {
            name: "Continue →",
        }) as HTMLButtonElement;
        expect(submit.disabled).toBe(true);
        await user.click(
            screen.getByRole("radio", { name: /The model carrying it/ }),
        );
        await user.click(
            screen.getByRole("radio", { name: /Gives something/ }),
        );
        expect(submit.disabled).toBe(false);
    });

    it("does not let an incompatible effect stay selected", async () => {
        const user = userEvent.setup();
        render(
            <ModifierCreate
                {...page}
                composer={null}
                kindPicker={{
                    ...picker,
                    scope: {
                        ...picker.scope,
                        cards: [
                            ...picker.scope.cards,
                            {
                                value: "targets_weapons",
                                label: "The model's weapons",
                                description: "Reaches every weapon.",
                                example: "Every weapon gains a trait.",
                                produces: "weapon_profile",
                                checked: false,
                                disabled: false,
                                reason: "",
                                deprecated: false,
                            },
                        ],
                    },
                }}
            />,
        );
        await user.click(
            screen.getByRole("radio", { name: /The model carrying it/ }),
        );
        await user.click(
            screen.getByRole("radio", { name: /Changes a characteristic/ }),
        );
        await user.click(
            screen.getByRole("radio", { name: /The model's weapons/ }),
        );
        const blocked = screen.getByRole("radio", {
            name: /Changes a characteristic/,
        }) as HTMLInputElement;
        expect(blocked.disabled).toBe(true);
        expect(blocked.checked).toBe(false);
    });

    it("shows only the chosen union member and can remove a condition", async () => {
        const user = userEvent.setup();
        render(<ModifierCreate {...page} />);
        const subtype = document.getElementById(
            "id_what-thing_subtype",
        ) as HTMLSelectElement;
        const skill = document.getElementById(
            "id_what-thing_skill",
        ) as HTMLSelectElement;
        expect(subtype.closest("[hidden]")).toBeNull();
        expect(skill.closest("[hidden]")).not.toBeNull();
        expect(screen.getByLabelText("Name")).toBeTruthy();
        await user.selectOptions(subtype, "1");
        await user.selectOptions(
            document.getElementById("id_what-thing_kind")!,
            "skill",
        );
        expect(skill.closest("[hidden]")).toBeNull();
        expect(subtype.closest("[hidden]")).not.toBeNull();
        await user.selectOptions(
            document.getElementById("id_what-thing_kind")!,
            "subtype",
        );
        expect(subtype.value).toBe("1");
        expect(
            screen
                .getByRole("button", { name: "Remove this condition" })
                .getAttribute("name"),
        ).toBe("drop_condition");
        expect(
            screen
                .getByRole("link", { name: "Add a condition" })
                .getAttribute("href"),
        ).toBe("?chips=2");
    });

    it("previews a carrier-specific name until Make reusable is on", async () => {
        const user = userEvent.setup();
        render(
            <ModifierCreate
                {...page}
                title="New modifier for Berserker"
                intro=""
                carrier={{ kind: "rule", pk: "abc" }}
                composer={{
                    ...page.composer!,
                    name: null,
                    naming: {
                        carrier: "Berserker",
                        name: {
                            htmlName: "name",
                            label: "Name",
                            helpText:
                                "Blank writes the modifier's own sentence as its name.",
                            value: "",
                            errors: [],
                        },
                        reusable: {
                            htmlName: "make_reusable",
                            label: "Make reusable",
                            helpText: "Name this modifier generically.",
                            value: false,
                            errors: [],
                        },
                    },
                    submitLabel: "Attach modifier",
                    cancelUrl: "/n26/authoring/rule/abc/",
                }}
            />,
        );
        expect(
            screen.getByText("Will be named Berserker: what it does"),
        ).toBeTruthy();
        await user.click(screen.getByRole("switch", { name: "Make reusable" }));
        expect(screen.getByText("Will be named what it does")).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Attach modifier" }),
        ).toBeTruthy();
    });
});
