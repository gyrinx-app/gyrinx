import { fireEvent, render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { InviteUser, type InviteUserProps } from "./InviteUser";

const field = { description: "", errors: [], value: "" };

function page(overrides: Partial<InviteUserProps> = {}): InviteUserProps {
    return {
        action: "/n26/users/@vex/invite/",
        cancelUrl: "/user/@vex/",
        csrfToken: "csrf",
        submitLabel: "Invite",
        errors: [],
        username: "vex",
        campaign: {
            ...field,
            label: "Campaign",
            value: "",
            options: [
                { value: "1", label: "Dust Falls" },
                { value: "2", label: "Sump league" },
            ],
        },
        message: {
            ...field,
            label: "Message",
            description: "Optional. Sent with the invitation.",
            value: "",
        },
        existing: [],
        emptyTitle: "",
        emptyBody: "",
        ...overrides,
    };
}

function submitted() {
    const form = screen.getByRole<HTMLButtonElement>("button", {
        name: "Invite",
    }).form!;
    return { form, data: new FormData(form) };
}

it("posts the chosen campaign and the message", () => {
    render(<InviteUser {...page()} />);
    fireEvent.change(screen.getByRole("combobox", { name: "Campaign *" }), {
        target: { value: "2" },
    });
    fireEvent.change(screen.getByRole("textbox", { name: "Message" }), {
        target: { value: "Join the league." },
    });
    const { form, data } = submitted();
    expect(form.method).toBe("post");
    expect(form.getAttribute("action")).toBe("/n26/users/@vex/invite/");
    expect(data.get("campaign")).toBe("2");
    expect(data.get("message")).toBe("Join the league.");
    expect(data.get("csrfmiddlewaretoken")).toBe("csrf");
    expect(
        screen.getByRole("link", { name: "Cancel" }).getAttribute("href"),
    ).toBe("/user/@vex/");
});

it("keeps a refused message and shows where to correct it", () => {
    render(
        <InviteUser
            {...page({
                errors: ["Select one of your available campaigns."],
                message: {
                    ...page().message,
                    value: "Bring your gang.",
                    errors: [],
                },
            })}
        />,
    );
    expect(
        screen.getByText("Select one of your available campaigns."),
    ).toBeTruthy();
    expect(
        screen.getByRole<HTMLTextAreaElement>("textbox", { name: "Message" })
            .value,
    ).toBe("Bring your gang.");
});

it("offers no invite when there is no campaign to choose", () => {
    render(
        <InviteUser
            {...page({
                submitLabel: "",
                campaign: { ...page().campaign, options: [] },
                emptyTitle: "No campaigns available",
                emptyBody:
                    "You have no active campaigns available to invite vex to.",
                existing: [
                    {
                        name: "Dust Falls",
                        href: "/n26/campaigns/1/",
                        status: "Already playing",
                    },
                ],
            })}
        />,
    );
    expect(screen.queryByRole("button", { name: "Invite" })).toBeNull();
    expect(screen.getByRole("alert").textContent).toContain(
        "No campaigns available",
    );
    expect(
        screen.getByRole("link", { name: "Dust Falls" }).getAttribute("href"),
    ).toBe("/n26/campaigns/1/");
    expect(screen.getByText("Already playing")).toBeTruthy();
});

it("ignores a second submit while the first is still leaving the page", () => {
    render(<InviteUser {...page()} />);
    const { form } = submitted();
    const first = new Event("submit", { bubbles: true, cancelable: true });
    const second = new Event("submit", { bubbles: true, cancelable: true });
    form.dispatchEvent(first);
    form.dispatchEvent(second);
    expect(first.defaultPrevented).toBe(false);
    expect(second.defaultPrevented).toBe(true);
});
