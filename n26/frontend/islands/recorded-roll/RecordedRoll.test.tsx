import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { RecordedRoll, type RecordedRollProps } from "./RecordedRoll";

const page: RecordedRollProps = {
    title: "Rare trade",
    lead: "Dice roll recorded",
    action: "/n26/campaigns/dust/rolls/roll/",
    csrfToken: "token",
    submitLabel: "Save note",
    cancelUrl: "/n26/campaigns/dust/",
    cancelLabel: "Done",
    breadcrumbs: [{ label: "Dice roll" }],
    errors: [],
    sourceLine: "Result · Physical dice",
    groups: [{ value: 42, faces: ["4", "2"] }],
    beforeModifier: "",
    total: 44,
    calculation: "D66: 42 + 2 = 44",
    modifierLine: "",
    details: ["Model: Skabb"],
    battle: { label: "Stand-off", href: "/n26/campaigns/dust/battles/one/" },
    mayNote: true,
    outcome: { value: "Rare item available.", errors: [] },
    savedOutcome: "",
};

it("names each die and keeps the outcome note in its own section", () => {
    render(<RecordedRoll {...page} />);
    expect(screen.getByRole("img", { name: "A die showing 4" })).toBeTruthy();
    expect(screen.getByRole("img", { name: "A die showing 2" })).toBeTruthy();
    expect(screen.getByText("Model: Skabb")).toBeTruthy();
    expect(screen.getByRole("link", { name: "Stand-off" })).toBeTruthy();
    const note = screen
        .getByRole("heading", { name: "Outcome note" })
        .closest("section");
    expect(note?.className).toContain("n26-form-section-card");
    expect((screen.getByLabelText("Note") as HTMLTextAreaElement).value).toBe(
        "Rare item available.",
    );
    expect(screen.getByRole("button", { name: "Save note" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Done" })).toBeTruthy();
});

it("shows a saved note without a submit button when the player cannot edit it", () => {
    render(
        <RecordedRoll
            {...page}
            mayNote={false}
            savedOutcome="Rare item available."
            groups={[]}
            beforeModifier="Total before modifier: 4"
        />,
    );
    expect(screen.queryByRole("button", { name: "Save note" })).toBeNull();
    expect(screen.getByText("Rare item available.")).toBeTruthy();
    expect(screen.getByText("Total before modifier: 4")).toBeTruthy();
    expect(
        screen.getByRole("heading", { name: "Outcome note" }).closest("section")
            ?.className,
    ).not.toContain("n26-form-section-card");
});
