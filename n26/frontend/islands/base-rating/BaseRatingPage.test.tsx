import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { BaseRatingPage, type BaseRatingPageProps } from "./BaseRatingPage";

const props: BaseRatingPageProps = {
    title: "Override base rating",
    sectionTitle: "Base rating",
    breadcrumbs: [
        { label: "Ashen Choir", href: "/gangs/ash/" },
        { label: "Vex", href: "/fighters/vex/edit/" },
        { label: "Override base rating" },
    ],
    rating: "100",
    errors: [],
    formErrors: [],
    description:
        "Equipment and advancements add to this figure. Credits paid stay the same.",
    cancelUrl: "/fighters/vex/edit/",
    defaultRating: 100,
    hasOverride: false,
    csrfToken: "token",
};

test("boxes the rating field and leaves the heading and actions outside the card", () => {
    render(<BaseRatingPage {...props} />);
    const card = screen
        .getByRole("heading", { level: 2, name: "Base rating" })
        .closest("section");
    expect(card?.className).toContain("n26-form-section-card");
    expect(card?.className).not.toMatch(/rounded-xl|shadow-lg|border-2/);
    const heading = screen.getByRole("heading", {
        level: 1,
        name: "Override base rating",
    });
    expect(card?.contains(heading)).toBe(false);
    const save = screen.getByRole("button", { name: "Save" });
    const remove = screen.getByRole("button", { name: "Remove override" });
    const cancel = screen.getByRole("link", { name: "Cancel" });
    expect(card?.contains(save)).toBe(false);
    expect(card?.contains(remove)).toBe(false);
    expect(card?.contains(cancel)).toBe(false);
    expect(save.getAttribute("type")).toBe("submit");
    expect(save.hasAttribute("name")).toBe(false);
    expect(remove.getAttribute("name")).toBe("act");
    expect(remove.getAttribute("value")).toBe("remove-override");
    expect(cancel.getAttribute("href")).toBe(props.cancelUrl);
    const input = screen.getByRole("spinbutton", { name: "Base rating *" });
    expect((input as HTMLInputElement).value).toBe("100");
    expect(input.getAttribute("name")).toBe("rating");
    expect(screen.getByText("Without an override")).toBeTruthy();
    expect(screen.getByText("100¢")).toBeTruthy();
    expect(screen.getByText("¢")).toBeTruthy();
    expect(
        document
            .querySelector('input[name="csrfmiddlewaretoken"]')
            ?.getAttribute("value"),
    ).toBe("token");
});

test("Remove override stays disabled until an override is saved", async () => {
    const user = userEvent.setup();
    render(<BaseRatingPage {...props} />);
    const remove = screen.getByRole("button", { name: "Remove override" });
    expect(remove.hasAttribute("disabled")).toBe(true);
    const input = screen.getByRole("spinbutton");
    await user.clear(input);
    await user.type(input, "145");
    expect(remove.hasAttribute("disabled")).toBe(true);
    await user.tab();
    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Save" }),
    );
});

test("Enter saves the entered rating and only Remove override clears it", async () => {
    const user = userEvent.setup();
    const submit = vi.fn();
    render(
        <form
            onSubmit={(event) => {
                event.preventDefault();
                const { submitter } = event.nativeEvent as SubmitEvent;
                submit(
                    submitter,
                    Object.fromEntries(new FormData(event.currentTarget)),
                );
            }}
        >
            <BaseRatingPage {...props} rating="145" hasOverride />
        </form>,
    );

    const input = screen.getByRole("spinbutton");
    await user.clear(input);
    await user.type(input, "100{Enter}");
    const save = screen.getByRole("button", { name: "Save" });
    const remove = screen.getByRole("button", { name: "Remove override" });
    const fields = { csrfmiddlewaretoken: "token", rating: "100" };
    expect(submit).toHaveBeenCalledExactlyOnceWith(save, fields);

    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "Cancel" }),
    );
    await user.tab();
    expect(document.activeElement).toBe(remove);
    await user.keyboard("{Enter}");
    expect(submit).toHaveBeenLastCalledWith(remove, fields);
    await user.tab();
    expect(document.activeElement).toBe(save);
});

test("shows a refused rating beside the field", () => {
    render(
        <BaseRatingPage
            {...props}
            rating="1.5"
            errors={["Enter a whole number."]}
            formErrors={["The resulting rating is too large."]}
        />,
    );
    expect(screen.getByText("Enter a whole number.")).toBeTruthy();
    expect(screen.getByText("The resulting rating is too large.")).toBeTruthy();
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe(
        "1.5",
    );
});
