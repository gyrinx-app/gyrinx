import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ConfirmAction, type ConfirmActionProps } from "./ConfirmAction";

const page: ConfirmActionProps = {
    title: "Stop listing Knife?",
    lead: "House List will no longer offer it. The thing itself stays in the library, and on every other list that names it.",
    action: "/n26/authoring/entries/1/remove/",
    csrfToken: "csrf",
    submitLabel: "Stop listing it",
    submitVariant: "danger",
    cancelUrl: "/n26/authoring/collection/1/",
    cancelLabel: "Cancel",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "House List", href: "/n26/authoring/collection/1/" },
        { label: "Stop listing" },
    ],
    alerts: [
        {
            tone: "info",
            title: "Nothing already bought changes",
            body: "A purchase pinned its own record when it was made. This changes what the next buyer is offered.",
            aside: null,
        },
    ],
    facts: [],
    checkbox: null,
    hidden: [],
    notes: [],
    sections: [],
    empty: "",
    bullets: [],
    choice: null,
    errors: [],
};

it("lists a deletion plan and hides submit when something still holds the row", () => {
    render(
        <ConfirmAction
            {...page}
            title="Delete Test lasgun?"
            lead="For good: the weapon leaves the library. You cannot undo this."
            submitLabel=""
            alerts={[
                {
                    tone: "error",
                    title: "Something still holds it",
                    body: "",
                    aside: null,
                },
            ]}
            bullets={["Theirs is held by a player who is not staff."]}
            notes={["Nothing is deleted while any of these stands."]}
        />,
    );
    expect(screen.queryByRole("button", { name: "Delete it" })).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain(
        "Something still holds it",
    );
    expect(
        screen.getByText("Theirs is held by a player who is not staff."),
    ).toBeTruthy();
});

it("posts an authoring removal and keeps cancel as a link", () => {
    render(<ConfirmAction {...page} />);
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Stop listing it",
    }).form!;
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe(
        "/n26/authoring/entries/1/remove/",
    );
    expect(new FormData(form).get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/n26/authoring/collection/1/");
    expect(screen.getByRole("alert").textContent).toContain(
        "Nothing already bought changes",
    );
});

it("lists blocking assets as links on an asset type removal", () => {
    render(
        <ConfirmAction
            {...page}
            title="Remove the Territory asset type?"
            submitLabel="Remove asset type"
            alerts={[
                {
                    tone: "warning",
                    title: "Assets are still of this type",
                    body: "You cannot remove it until you delete these assets:",
                    aside: null,
                },
            ]}
            sections={[
                {
                    title: "Assets are still of this type",
                    lines: [],
                    links: [
                        {
                            label: "Old Ruins",
                            href: "/n26/authoring/asset/1/",
                        },
                    ],
                },
            ]}
        />,
    );
    expect(
        screen.getByRole("link", { name: "Old Ruins" }).getAttribute("href"),
    ).toBe("/n26/authoring/asset/1/");
});
