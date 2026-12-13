import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { CampaignIndex, type CampaignIndexProps } from "./CampaignIndex";

const props: CampaignIndexProps = {
    filters: {
        action: "/n26/campaigns/",
        query: "",
        noun: "campaigns",
        singular: "campaign",
        typeOptions: [],
    },
    rows: [
        {
            id: "dust",
            name: "Dust Falls",
            href: "/n26/campaigns/dust/",
            owner: { name: "kesh", href: "/users/kesh/", badge: null },
            type: "League",
            status: "Pre-campaign",
            gangs: 0,
            battles: 1,
        },
    ],
    invitations: [
        {
            id: "one",
            name: "Sump Wars",
            href: "/n26/campaigns/sump/",
            answerHref: "/n26/campaigns/sump/invitation/",
            owner: null,
            message: "You in?",
        },
    ],
    badges: {},
    csrfToken: "local-token",
    returnHref: "/n26/campaigns/?q=dust",
    total: 1,
    pages: null,
    empty: {
        matched: "No campaigns match that. Try a shorter search.",
        none: "No campaigns yet — ",
        action: "set one up",
        href: "/n26/campaigns/new/",
    },
};

it("names the arbitrator, the type and the counts, and offers no edit action", () => {
    render(<CampaignIndex {...props} />);
    expect(
        screen.getByRole("link", { name: "Dust Falls" }).getAttribute("href"),
    ).toBe("/n26/campaigns/dust/");
    expect(
        screen.getByRole("link", { name: "kesh" }).getAttribute("href"),
    ).toBe("/users/kesh/");
    expect(document.body.textContent).toContain("Pre-campaign");
    expect(document.body.textContent).toContain("League");
    expect(document.body.textContent).toContain("0 gangs");
    expect(document.body.textContent).toContain("1 battle");
    expect(screen.queryByRole("link", { name: "Edit" })).toBeNull();
    expect(screen.queryByText("Arbitrator:")).toBeNull();
    expect(screen.getByText("You in?")).toBeTruthy();
});

it("submits accept and decline with the token and the current return address", async () => {
    const user = userEvent.setup();
    render(<CampaignIndex {...props} />);
    const decline = screen.getByRole("button", { name: "Decline" });
    const form = decline.closest("form")!;
    const submissions: Array<Record<string, string>> = [];
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const submitter = (event as SubmitEvent).submitter;
        if (submitter instanceof HTMLButtonElement) {
            const data = new FormData(form);
            data.set(submitter.name, submitter.value);
            submissions.push(
                Object.fromEntries(data.entries()) as Record<string, string>,
            );
        }
    });
    await user.click(decline);
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(form.getAttribute("action")).toBe("/n26/campaigns/sump/invitation/");
    expect(submissions).toEqual([
        {
            answer: "decline",
            csrfmiddlewaretoken: "local-token",
            next: "/n26/campaigns/?q=dust",
        },
        {
            answer: "accept",
            csrfmiddlewaretoken: "local-token",
            next: "/n26/campaigns/?q=dust",
        },
    ]);
});

it("hides a campaign that the typed search does not match", async () => {
    const user = userEvent.setup();
    render(<CampaignIndex {...props} />);
    await user.type(
        screen.getByRole("searchbox", { name: "Search campaigns" }),
        "missing",
    );
    expect(screen.queryByRole("link", { name: "Dust Falls" })).toBeNull();
    expect(
        screen.getByText("No campaigns match that. Try a shorter search."),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Sump Wars" })).toBeTruthy();
});

it("offers setup when there are no campaigns and no search", () => {
    render(
        <CampaignIndex
            {...props}
            rows={[]}
            invitations={[]}
            total={0}
            filters={{ ...props.filters, query: "" }}
        />,
    );
    expect(
        screen.getByRole("link", { name: "set one up" }).getAttribute("href"),
    ).toBe("/n26/campaigns/new/");
    expect(document.body.textContent).toContain("0 campaigns");
});
