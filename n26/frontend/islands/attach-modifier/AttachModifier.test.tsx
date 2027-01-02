import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AttachModifier, type AttachModifierProps } from "./AttachModifier";

const page: AttachModifierProps = {
    title: "Attach a modifier to 2 gang types",
    lead: "This attaches the modifier to each gang type below. One that already carries it is left as it is.",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "Gang types", href: "/n26/authoring/gang-type/" },
        { label: "Attach a modifier" },
    ],
    action: "/n26/authoring/gang-type/attach-modifier/",
    csrfToken: "csrf",
    selection: "",
    pks: ["escher", "goliath"],
    attachTitle: "What to attach",
    modifierLabel: "Modifier",
    modifierPlaceholder: "Pick a modifier",
    modifiers: [
        {
            pk: "grant",
            label: "Everyone is Agile — every model: adds Agile",
        },
    ],
    rowsTitle: "Gang types it goes on",
    rows: [
        {
            pk: "escher",
            label: "Escher",
            qualifier: "",
            url: "/n26/authoring/gang-type/escher/",
            staged: false,
            help: "",
        },
        {
            pk: "goliath",
            label: "Goliath",
            qualifier: "",
            url: "/n26/authoring/gang-type/goliath/",
            staged: false,
            help: "",
        },
    ],
    submitLabel: "Attach to 2 gang types",
    cancelUrl: "/n26/authoring/gang-type/",
};

describe("AttachModifier", () => {
    it("keeps the heading and actions outside the boxed topics", () => {
        render(<AttachModifier {...page} />);
        expect(
            screen.getByRole("heading", {
                name: "Attach a modifier to 2 gang types",
            }),
        ).toBeTruthy();
        expect(
            screen.getByRole("heading", { name: "What to attach" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("heading", { name: "Gang types it goes on" }),
        ).toBeTruthy();
        expect(screen.getByRole("link", { name: "Escher" })).toBeTruthy();
        expect(screen.getByRole("link", { name: "Goliath" })).toBeTruthy();
        expect(
            screen.getByRole("button", { name: "Attach to 2 gang types" }),
        ).toBeTruthy();
        expect(
            screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
        ).toBe("/n26/authoring/gang-type/");
    });

    it("posts the packed selection instead of one field per row", () => {
        const { container } = render(
            <AttachModifier
                {...page}
                selection='["escher","goliath"]'
                pks={[]}
            />,
        );
        expect(
            container
                .querySelector('input[name="intent"]')
                ?.getAttribute("value"),
        ).toBe("attach");
        expect(
            container
                .querySelector('input[name="selection"]')
                ?.getAttribute("value"),
        ).toBe('["escher","goliath"]');
        expect(container.querySelectorAll('input[name="pk"]')).toHaveLength(0);
    });
});
