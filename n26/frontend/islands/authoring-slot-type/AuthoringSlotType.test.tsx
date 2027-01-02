import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    AuthoringSlotType,
    type AuthoringSlotTypeProps,
} from "./AuthoringSlotType";

const emptyForm = {
    fields: [
        {
            name: "name",
            id: "id_name",
            label: "Name",
            help: "",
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
        },
    ],
    extras: [],
    extrasOpen: false,
    hidden: [{ name: "act", value: "pickable" }],
    errors: [],
    multipart: false,
};

const props: AuthoringSlotTypeProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/slot-type/legacy/",
    edit: {
        title: "This slot type",
        form: {
            ...emptyForm,
            hidden: [{ name: "act", value: "edit" }],
            fields: [
                {
                    ...emptyForm.fields[0],
                    name: "edit-name",
                    id: "id_edit-name",
                    value: "Gang Legacy",
                },
            ],
        },
        submitLabel: "Save changes",
        deleteUrl: "/n26/authoring/slot-type/legacy/delete/",
        deleteLabel: "Delete this slot type…",
    },
    sections: [
        {
            title: "Pickables",
            description: "The values available to a choice of this slot type.",
            nothingYet: "No pickables yet.",
            rows: [
                {
                    label: "Cawdor",
                    qualifier: "House",
                    url: "/n26/authoring/pickable/cawdor/",
                    staged: true,
                    detail: "on 1 list",
                },
            ],
            addTitle: "Add a pickable",
            partHelp: ["An option for a choice, such as an augmentation tier."],
            form: emptyForm,
            submitLabel: "Add pickable",
        },
        {
            title: "Picklists",
            description: "A list of pickables, in order.",
            nothingYet:
                "No picklists yet — a choice draws its pickables from one of these.",
            rows: [],
            addTitle: "Add a picklist",
            partHelp: [],
            form: {
                ...emptyForm,
                hidden: [{ name: "act", value: "picklist" }],
            },
            submitLabel: "Add picklist",
        },
    ],
};

it("posts each slot-type form with its own act and lists the parts", () => {
    render(<AuthoringSlotType {...props} />);
    expect(screen.getByText("This slot type")).toBeTruthy();
    expect(screen.getByDisplayValue("Gang Legacy")).toHaveProperty(
        "name",
        "edit-name",
    );
    expect(
        screen
            .getByRole("button", { name: "Save changes" })
            .getAttribute("type"),
    ).toBe("submit");
    expect(
        screen
            .getByRole("link", { name: "Delete this slot type…" })
            .getAttribute("href"),
    ).toBe("/n26/authoring/slot-type/legacy/delete/");
    expect(
        screen.getByRole("link", { name: "Cawdor" }).getAttribute("href"),
    ).toBe("/n26/authoring/pickable/cawdor/");
    expect(screen.getByText(/House/)).toBeTruthy();
    expect(screen.getByText("Staged")).toBeTruthy();
    expect(
        screen.getByText(
            "No picklists yet — a choice draws its pickables from one of these.",
        ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add pickable" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add picklist" })).toBeTruthy();
    const acts = Array.from(document.querySelectorAll('input[name="act"]')).map(
        (input) => (input as HTMLInputElement).value,
    );
    expect(acts).toEqual(["edit", "pickable", "picklist"]);
});

it("shows a field error from a refused part form", () => {
    render(
        <AuthoringSlotType
            {...props}
            sections={[
                {
                    ...props.sections[0],
                    form: {
                        ...emptyForm,
                        fields: [
                            {
                                ...emptyForm.fields[0],
                                errors: [
                                    "Pickable “Cawdor” already exists in this pack.",
                                ],
                            },
                        ],
                    },
                },
            ]}
        />,
    );
    expect(
        screen.getByText("Pickable “Cawdor” already exists in this pack."),
    ).toBeTruthy();
});
