import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import {
    AuthoringDeletion,
    type AuthoringDeletionProps,
} from "./AuthoringDeletion";

const page: AuthoringDeletionProps = {
    title: "Deleted",
    lead: "Everything below is done.",
    refresh: false,
    error: "",
    sectionTitle: "What was done",
    lines: ["Deleted Test lasgun.", "Deleted Checking."],
    asked: "Asked for by author, 2 Jan 2027, 17:00.",
    breadcrumbs: [
        { label: "Content management", href: "/n26/authoring/" },
        { label: "Deletion" },
    ],
};

it("shows the finished deletion report", () => {
    render(<AuthoringDeletion {...page} />);
    expect(screen.getByRole("heading", { name: "Deleted" })).toBeTruthy();
    expect(screen.getByText("Everything below is done.")).toBeTruthy();
    expect(screen.getByText("Deleted Test lasgun.")).toBeTruthy();
    expect(
        screen.getByText("Asked for by author, 2 Jan 2027, 17:00."),
    ).toBeTruthy();
});

it("shows what stopped a failed deletion", () => {
    render(
        <AuthoringDeletion
            {...page}
            title="Not deleted"
            lead="Nothing was changed."
            error="The gang could not be locked."
            sectionTitle="What was asked"
        />,
    );
    expect(screen.getByRole("alert").textContent).toContain(
        "The gang could not be locked.",
    );
    expect(screen.getByText("Nothing was changed.")).toBeTruthy();
});
