import { waitFor, fireEvent, render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { InviteUser, type InviteUserProps } from "./InviteUser";

const field = { description: "", errors: [], value: "" };

function page(overrides: Partial<InviteUserProps> = {}): InviteUserProps {
    return {
        action: "/n26/users/@vex/invite/",
        cancelUrl: "/user/@vex/",
        csrfToken: "csrf",
        user: "9",
        viewer: "3",
        homeUrl: "/n26/",
        requestKey: "first",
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
                        value: "1",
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

it("keeps the message through validation and navigates after confirmation", async () => {
    const fetchMock = vi
        .fn()
        .mockResolvedValueOnce(
            Response.json(
                { errors: { campaign: ["Choose a campaign."] } },
                { status: 422 },
            ),
        )
        .mockResolvedValueOnce(
            Response.json({
                requestKey: "first",
                nextUrl: "/n26/campaigns/2/",
            }),
        );
    vi.stubGlobal("fetch", fetchMock);
    const onNavigate = vi.fn();
    try {
        render(<InviteUser {...page()} onNavigate={onNavigate} />);
        const message = screen.getByRole("textbox");
        fireEvent.change(message, { target: { value: "Bring a gang." } });
        const { form } = submitted();
        fireEvent.submit(form);
        fireEvent.submit(form);
        expect(await screen.findByText("Choose a campaign.")).toBeTruthy();
        expect(
            screen.getByText("Please fix 1 issue in the form."),
        ).toBeTruthy();
        expect(screen.getByRole("combobox").getAttribute("aria-invalid")).toBe(
            "true",
        );
        expect(message).toHaveProperty("value", "Bring a gang.");
        expect(fetchMock).toHaveBeenCalledTimes(1);
        fireEvent.change(screen.getByRole("combobox"), {
            target: { value: "2" },
        });
        expect(
            screen.queryByText("Please fix 1 issue in the form."),
        ).toBeNull();
        fireEvent.submit(form);
        await waitFor(() =>
            expect(onNavigate).toHaveBeenCalledWith("/n26/campaigns/2/"),
        );
        expect(
            Object.fromEntries(fetchMock.mock.calls[1]![1].body),
        ).toMatchObject({
            user: "9",
            campaign: "2",
            message: "Bring a gang.",
            request_key: "first",
        });
    } finally {
        vi.unstubAllGlobals();
        sessionStorage.clear();
    }
});
