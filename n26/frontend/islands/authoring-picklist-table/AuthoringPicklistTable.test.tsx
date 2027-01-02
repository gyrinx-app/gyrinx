import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import {
    AuthoringPicklistTable,
    type AuthoringPicklistTableProps,
} from "./AuthoringPicklistTable";

const field = {
    name: "pickable",
    id: "id_pickable",
    label: "Pickable",
    help: "",
    required: true,
    kind: "select",
    errors: [] as string[],
    min: null,
    max: null,
    maxLength: null,
    placeholder: "",
    accept: "",
    unionKind: "",
    unionOf: "",
    unionMember: "",
    extras: false,
    value: "",
    choices: [{ value: "abc", label: "Cawdor" }],
};

const page: AuthoringPicklistTableProps = {
    csrfToken: "csrf",
    action: "/n26/authoring/picklists/1/table/",
    rollSaid: "Rolled on a D66 — a roll picks the one row it lands in.",
    coverage: {
        whole: false,
        said: "19 of 36 rolls covered — 12, 61 unclaimed.",
        details: [],
    },
    resultsTitle: "Results",
    emptyResults: "Nothing on this list yet.",
    members: [
        {
            band: "11",
            label: "Lesson Learnt",
            url: "/n26/authoring/pickable/2/",
            removeUrl: "/n26/authoring/picklist-members/3/remove/",
        },
        {
            band: "21-26",
            label: "Out Cold",
            url: "/n26/authoring/pickable/4/",
            removeUrl: "/n26/authoring/picklist-members/5/remove/",
        },
    ],
    addTitle: "Add a result",
    submitLabel: "Add result",
    form: {
        fields: [field],
        extras: [],
        extrasOpen: false,
        hidden: [],
        errors: [],
        multipart: false,
    },
};

describe("AuthoringPicklistTable", () => {
    it("lists bands in the given order and posts the add-result form", () => {
        render(<AuthoringPicklistTable {...page} />);
        const labels = screen
            .getAllByRole("link")
            .map((link) => link.textContent);
        expect(labels.indexOf("Lesson Learnt")).toBeLessThan(
            labels.indexOf("Out Cold"),
        );
        expect(screen.getByText("21-26")).toBeTruthy();
        expect(
            screen
                .getByRole("button", { name: "Add result" })
                .getAttribute("type"),
        ).toBe("submit");
        expect(screen.getByLabelText("Pickable *")).toBeTruthy();
    });

    it("shows coverage and an empty results state", () => {
        render(
            <AuthoringPicklistTable
                {...page}
                members={[]}
                coverage={{
                    whole: true,
                    said: "6 of 6 rolls covered.",
                    details: [],
                }}
            />,
        );
        expect(screen.getByText("6 of 6 rolls covered.")).toBeTruthy();
        expect(screen.getByText("Nothing on this list yet.")).toBeTruthy();
    });
});
