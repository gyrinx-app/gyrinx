import { render, screen } from "@testing-library/react";
import { createRef } from "react";
import { expect, it } from "vitest";
import { FieldErrorSummary } from "./index";

it("points to the fields when no form message or notice is present", () => {
    const summary = createRef<HTMLDivElement>();
    render(
        <FieldErrorSummary
            ref={summary}
            aria-label="Hire errors"
            messages={[undefined, [], ""]}
        />,
    );
    const alert = screen.getByRole("alert", { name: "Hire errors" });
    expect(alert.textContent).toBe("Check the highlighted fields.");
    expect(summary.current).toBe(alert);
    expect(alert.tabIndex).toBe(-1);
    summary.current?.focus();
    expect(document.activeElement).toBe(alert);
});

it("keeps form and hidden-field errors in order, followed by notices", () => {
    render(
        <FieldErrorSummary
            aria-label="Save errors"
            messages={[
                ["First error", "Second error"],
                undefined,
                ["Stale version"],
                "Retry the save",
                "Removal is pending",
            ]}
        />,
    );
    const alert = screen.getByRole("alert", { name: "Save errors" });
    const messages = [
        "First error",
        "Second error",
        "Stale version",
        "Retry the save",
        "Removal is pending",
    ];
    expect(alert.textContent).toBe(messages.join(""));
    for (const message of messages)
        expect(screen.getByText(message)).toBeTruthy();
    expect(alert.hasAttribute("messages")).toBe(false);
});

it("still accepts caller-specific instructions", () => {
    render(
        <FieldErrorSummary aria-label="Form issues">
            Please fix 2 issues in the form.
        </FieldErrorSummary>,
    );
    expect(screen.getByRole("alert").textContent).toBe(
        "Please fix 2 issues in the form.",
    );
});
