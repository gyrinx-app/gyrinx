import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it } from "vitest";
import { DashboardTabs, type DashboardTabsProps } from "./DashboardTabs";

const filters = { typeOptions: [], query: "" };
const gang = {
    id: "vex",
    name: "Vex's Crew",
    type: "Prospectors",
    href: "/gangs/vex/",
    editHref: "/gangs/vex/edit/",
    printHref: "/gangs/vex/print/",
    artwork: null,
    colour: "",
    campaignName: "",
    campaignHref: "",
    models: 2,
    rating: 60,
    credits: 40,
    equipment: 5,
    wealth: 105,
};
const props: DashboardTabsProps = {
    selected: "Gangs",
    tabs: ["Gangs", "Campaigns", "Content Packs"],
    query: "",
    gangFilters: {
        ...filters,
        action: "/gangs/",
        noun: "gangs",
        singular: "gang",
    },
    campaignFilters: {
        ...filters,
        action: "/campaigns/",
        noun: "campaigns",
        singular: "campaign",
    },
    newGangHref: "/gangs/new/",
    newCampaignHref: "/campaigns/new/",
    gangs: [
        gang,
        { ...gang, id: "rust", name: "Rust Choir", href: "/gangs/rust/" },
    ],
    campaigns: [],
    invitations: [
        {
            id: "one",
            name: "Home league",
            href: "/campaigns/one/",
            answerHref: "/campaigns/one/answer/",
            owner: null,
            message: "Start on Friday.",
        },
    ],
    badges: {},
    csrfToken: "local-token",
    returnHref: "/n26/?from=local",
};

afterEach(() => window.history.replaceState(null, "", "/"));

it("links the campaign beside the gang type only for a gang in a campaign", () => {
    const member = {
        ...gang,
        campaignName: "Flaying",
        campaignHref: "/campaigns/flaying/",
    };
    render(<DashboardTabs {...props} gangs={[member, props.gangs[1]]} />);
    const link = screen.getByRole("link", { name: "Flaying" });
    expect(link.getAttribute("href")).toBe(member.campaignHref);
    expect(link.parentElement?.textContent).toBe("Prospectors · Flaying");
    expect(screen.getByText("Prospectors").textContent).toBe("Prospectors");
});

it("preserves the search when changing panels and restores URL-selected panels", async () => {
    window.history.replaceState(null, "", props.returnHref);
    const user = userEvent.setup();
    render(<DashboardTabs {...props} />);
    const tabs = within(screen.getByRole("tablist", { name: "Home sections" }));
    const search = screen.getByRole("searchbox", { name: "Search gangs" });
    await user.type(search, "Rust");
    expect(screen.queryByRole("link", { name: "Vex's Crew" })).toBeNull();
    await user.click(tabs.getByRole("tab", { name: "Content packs" }));
    expect(new URLSearchParams(window.location.search).get("tab")).toBe(
        "Content Packs",
    );
    expect(screen.getByText("Coming soon")).toBeTruthy();

    act(() => {
        window.history.replaceState(null, "", "/n26/?tab=Gangs");
        window.dispatchEvent(new PopStateEvent("popstate"));
    });
    expect(search).toHaveProperty("value", "Rust");
    expect(screen.getByRole("link", { name: "Rust Choir" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Vex's Crew" })).toBeNull();
});

it("submits the selected invitation action with the CSRF token and current return URL", async () => {
    window.history.replaceState(null, "", props.returnHref);
    const user = userEvent.setup();
    render(<DashboardTabs {...props} />);
    await user.click(screen.getByRole("tab", { name: "Campaigns" }));
    expect(
        screen.getByRole("heading", { name: "Invitations", level: 2 }),
    ).toBeTruthy();
    const decline = screen.getByRole("button", { name: "Decline" });
    const form = decline.closest("form")!;
    const submissions: Array<Record<string, unknown>> = [];
    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const submitter = (event as SubmitEvent).submitter;
        if (submitter instanceof HTMLButtonElement) {
            const data = new FormData(form);
            data.set(submitter.name, submitter.value);
            submissions.push(Object.fromEntries(data.entries()));
        }
    });
    await user.click(decline);
    await user.click(screen.getByRole("button", { name: "Accept" }));
    expect(form.getAttribute("action")).toBe("/campaigns/one/answer/");
    expect(submissions).toEqual(
        ["decline", "accept"].map((answer) => ({
            answer,
            csrfmiddlewaretoken: "local-token",
            next: "/n26/?from=local&tab=Campaigns",
        })),
    );
});

it("gives keyboard users the credit label and the unlimited credit explanation", async () => {
    const user = userEvent.setup();
    render(<DashboardTabs {...props} gangs={[{ ...gang, credits: null }]} />);
    const credits = screen.getByText("Cr");
    expect(credits.tabIndex).toBe(0);
    act(() => credits.focus());
    expect(screen.getByRole("tooltip").textContent).toBe("Credits");
    await user.tab();
    expect(document.activeElement).toBe(screen.getByText("—"));
    expect(screen.getByRole("tooltip").textContent).toBe("Unlimited credits");
});
