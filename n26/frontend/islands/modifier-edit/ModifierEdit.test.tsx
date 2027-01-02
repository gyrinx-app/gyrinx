import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ModifierEdit, type ModifierEditProps } from "./ModifierEdit";

const field = (
    overrides: Partial<ModifierEditProps["name"]> = {},
): ModifierEditProps["name"] => ({
    kind: "select",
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

const page: ModifierEditProps = {
    action: "/n26/authoring/modifiers/abc/",
    csrfToken: "csrf",
    carriersTitle: "Carried by",
    carriers: [
        {
            pk: "1",
            label: "Beast Handler",
            qualifier: "",
            url: "/n26/authoring/rule/1/",
            staged: false,
            kindName: "special rule",
            help: "",
        },
        {
            pk: "2",
            label: "Outrider",
            qualifier: "",
            url: "/n26/authoring/rule/2/",
            staged: false,
            kindName: "special rule",
            help: "",
        },
    ],
    shared: true,
    sharedTitle: "This modifier is shared",
    sharedText:
        "2 things carry this modifier, and a change here changes what every one of them does.",
    emptyCarriers:
        "Nothing carries this yet — it is waiting in the attach picker on every page that can take a modifier.",
    editTitle: "Correct this modifier",
    editDescription:
        "Its scope and effect stay the kinds they are; everything inside them can be changed.",
    errors: [],
    whoTitle: "Who it reaches",
    whatTitle: "What it does",
    whoCard: {
        label: "The model carrying it",
        blurb: "Only the model this is directly assigned to.",
    },
    whatCard: {
        label: "Gives something",
        blurb: "The target gains a subtype, a rule or a piece of kit.",
    },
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
        value: "Grants Mounted",
        attrs: {},
        options: undefined,
    }),
    submitLabel: "Save changes",
    deleteTitle: "Delete",
    deleteText:
        "Deleting removes the modifier itself, so everything that carries it loses what it does.",
    deleteHref: "/n26/authoring/modifiers/abc/delete/",
    deleteLabel: "Delete this modifier",
};

describe("ModifierEdit", () => {
    it("keeps each topic in its own card and the save action outside the inner panes", () => {
        render(<ModifierEdit {...page} />);
        expect(
            screen.getByRole("heading", { name: "Carried by" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("heading", { name: "Correct this modifier" }),
        ).toBeTruthy();
        expect(screen.getByRole("heading", { name: "Delete" })).toBeTruthy();
        expect(screen.getByText(/2 things carry this modifier/)).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Save changes" }),
        ).toBeTruthy();
        expect(
            screen
                .getByRole("button", { name: "Save changes" })
                .closest("form")
                ?.getAttribute("action"),
        ).toBe("/n26/authoring/modifiers/abc/");
        expect(
            screen
                .getByRole("link", { name: "Delete this modifier" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/modifiers/abc/delete/");
    });

    it("shows the empty carrier sentence when nothing carries the modifier", () => {
        render(<ModifierEdit {...page} carriers={[]} shared={false} />);
        expect(screen.getByText(/Nothing carries this yet/)).toBeTruthy();
        expect(screen.queryByText(/This modifier is shared/)).toBeNull();
    });

    it("shows only the chosen union member and can remove a condition", async () => {
        const user = userEvent.setup();
        render(<ModifierEdit {...page} />);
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
});
