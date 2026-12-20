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
    badges: {},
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
});

it("hides a campaign that the typed search does not match", async () => {
    const user = userEvent.setup();
    render(<CampaignIndex {...props} />);
    const count = screen.getByRole("status");
    expect(count.textContent).toBe("1 campaign");
    await user.type(
        screen.getByRole("searchbox", { name: "Search campaigns" }),
        "missing",
    );
    expect(count.textContent).toBe("0 of 1 campaign");
    expect(screen.queryByRole("link", { name: "Dust Falls" })).toBeNull();
    expect(
        screen.getByText("No campaigns match that. Try a shorter search."),
    ).toBeTruthy();
});

it("shows the submitted search while previewing a different name", async () => {
    const user = userEvent.setup();
    render(
        <CampaignIndex
            {...props}
            filters={{ ...props.filters, query: "Dust" }}
        />,
    );
    const input = screen.getByRole("searchbox", { name: "Search campaigns" });
    const count = screen.getByRole("status");
    expect(count.textContent).toBe("1 campaign");
    expect(screen.queryByRole("link", { name: "Reset search" })).toBeNull();

    await user.clear(input);
    await user.type(input, "Cold");
    expect(count.textContent).toBe("0 of 1 campaign for “Dust”");
    expect(
        screen.getByText("Select Search to update the results."),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Reset search" }).getAttribute("href"),
    ).toBe("/n26/campaigns/");

    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(document.activeElement).toBe(input);
    expect(count.textContent).toBe("1 campaign for “Dust”");
    expect(screen.getByRole("link", { name: "Dust Falls" })).toBeTruthy();
    await user.type(input, "dust ");
    expect(count.textContent).toBe("1 campaign");
    expect(screen.queryByRole("link", { name: "Reset search" })).toBeNull();
});

it("offers setup when there are no campaigns and no search", () => {
    render(
        <CampaignIndex
            {...props}
            rows={[]}
            total={0}
            filters={{ ...props.filters, query: "" }}
        />,
    );
    expect(
        screen.getByRole("link", { name: "set one up" }).getAttribute("href"),
    ).toBe("/n26/campaigns/new/");
    expect(document.body.textContent).toContain("0 campaigns");
});
