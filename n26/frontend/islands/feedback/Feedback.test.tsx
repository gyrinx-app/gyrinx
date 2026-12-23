import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { Feedback } from "./Feedback";

it("keeps the description and checks the number and size of screenshots", () => {
    render(
        <Feedback
            category="bug"
            description="Saved text"
            csrfToken="token"
            categories={[["bug", "Bug"]]}
            maxImages={5}
            maxMB={5}
            errors={{
                __all__: ["Could not save"],
                screenshots: ["Invalid image"],
            }}
        />,
    );
    expect(
        (screen.getByLabelText("Description") as HTMLTextAreaElement).value,
    ).toBe("Saved text");
    expect(screen.getByRole("alert").textContent).toContain("Could not save");
    expect(screen.getByText("Invalid image")).toBeTruthy();
    expect(
        screen.getByText("Do not upload private information using this form."),
    ).toBeTruthy();
    const input = screen.getByLabelText(
        "Screenshots (optional)",
    ) as HTMLInputElement;
    expect(input.multiple).toBe(true);
    const file = new File(["a"], "a.png");
    fireEvent.change(input, { target: { files: Array(6).fill(file) } });
    expect(input.checkValidity()).toBe(false);
    fireEvent.change(input, { target: { files: [{ size: 6 * 1024 * 1024 }] } });
    expect(input.checkValidity()).toBe(false);
    fireEvent.change(input, { target: { files: [file, file] } });
    expect(input.checkValidity()).toBe(true);
});
