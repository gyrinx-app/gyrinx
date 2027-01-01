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
