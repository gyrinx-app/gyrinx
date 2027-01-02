import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
    AuthoringCollection,
    type AuthoringCollectionProps,
} from "./AuthoringCollection";

const field = {
    name: "edit-name",
    id: "id_edit-name",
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
    value: "House List",
};

const emptyForm = {
    fields: [field],
    extras: [],
    extrasOpen: false,
    hidden: [],
    errors: [],
    multipart: false,
};

const page: AuthoringCollectionProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/collection/1/",
    edit: {
        title: "This collection",
        act: "edit",
        submitLabel: "Save changes",
        form: emptyForm,
        deleteUrl: "/n26/authoring/collection/1/delete/",
        deleteLabel: "Delete this collection…",
    },
    definition: {
        title: "Definition",
        sweeps: [],
        empty: "Nothing defined yet — no sweeps, no entries.",
        entries: [
            {
                label: "Mesh Armour",
                notes: ["10cr here"],
                itemRestriction: null,
                editUrl: "/n26/authoring/entries/2/edit/",
                removeUrl: "/n26/authoring/entries/2/remove/",
            },
        ],
    },
    entry: {
        title: "Add an entry",
        description: "One more item this collection lists.",
        help: [],
        act: "entry",
        submitLabel: "Add entry",
        form: {
            ...emptyForm,
            fields: [{ ...field, name: "thing_kind", id: "id_thing_kind" }],
        },
    },
    schema: {
        title: "Sections",
        description: "The collection's schema.",
        empty: "No sections — the whole collection is one flat listing.",
        defaultNote: "default — unplaced categories fall here",
        rows: [],
        act: "section",
        submitLabel: "Add section",
        form: {
            ...emptyForm,
            fields: [{ ...field, name: "name", id: "id_name", value: "" }],
        },
    },
    preview: {
        title: "Preview (1 line)",
        description: "What the definition means right now.",
        priced: true,
        empty: "Empty — nothing matches the definition yet.",
        noSection: "(no section)",
        sections: [
            {
                name: "",
                categories: [
                    {
                        name: "",
                        rows: [
                            {
                                name: "Mesh Armour",
                                credits: "10cr",
                                tp: "1",
                                nested: false,
                                notes: ["priced by this list"],
                            },
                        ],
                    },
                ],
            },
        ],
    },
};

describe("AuthoringCollection", () => {
    it("posts each collection act through its own form", () => {
        render(<AuthoringCollection {...page} />);
        expect(
            screen.getByRole("button", { name: "Save changes" }),
        ).toBeTruthy();
        expect(screen.getByRole("button", { name: "Add entry" })).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Add section" }),
        ).toBeTruthy();
        expect(
            document.querySelector('input[name="act"][value="edit"]'),
        ).toBeTruthy();
        expect(
            document.querySelector('input[name="act"][value="entry"]'),
        ).toBeTruthy();
        expect(
            document.querySelector('input[name="act"][value="section"]'),
        ).toBeTruthy();
    });

    it("lists definition entries and the priced preview", () => {
        render(<AuthoringCollection {...page} />);
        expect(screen.getByText("10cr here")).toBeTruthy();
        expect(screen.getByText("priced by this list")).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Edit" }).getAttribute("href"),
        ).toBe("/n26/authoring/entries/2/edit/");
        expect(
            screen
                .getByRole("link", { name: "Delete this collection…" })
                .getAttribute("href"),
        ).toBe("/n26/authoring/collection/1/delete/");
    });

    it("shows the empty definition and preview copy", () => {
        render(
            <AuthoringCollection
                {...page}
                definition={{ ...page.definition, entries: [] }}
                preview={{ ...page.preview, sections: [] }}
            />,
        );
        expect(
            screen.getByText("Nothing defined yet — no sweeps, no entries."),
        ).toBeTruthy();
        expect(
            screen.getByText("Empty — nothing matches the definition yet."),
        ).toBeTruthy();
    });
});
