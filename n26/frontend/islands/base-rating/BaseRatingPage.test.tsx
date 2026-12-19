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
    const remove = screen.getByRole("button", { name: "Remove Override" });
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

test("Enter saves the entered rating and only Remove Override clears it", async () => {
    const user = userEvent.setup();
    const submit = vi.fn();
    render(
        <form
            onSubmit={(event) => {
                event.preventDefault();
                const { submitter } = event.nativeEvent as SubmitEvent;
                submit(
                    Object.fromEntries(
                        new FormData(event.currentTarget, submitter),
                    ),
                );
            }}
        >
            <BaseRatingPage {...props} />
        </form>,
    );

    const input = screen.getByRole("spinbutton");
    await user.clear(input);
    await user.type(input, "150{Enter}");
    expect(submit).toHaveBeenCalledExactlyOnceWith({
        csrfmiddlewaretoken: "token",
        rating: "150",
    });

    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("link", { name: "Cancel" }),
    );
    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Remove Override" }),
    );
    await user.keyboard("{Enter}");
    expect(submit).toHaveBeenLastCalledWith(
        expect.objectContaining({ act: "remove-override" }),
    );
    await user.tab();
    expect(document.activeElement).toBe(
        screen.getByRole("button", { name: "Save" }),
    );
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
