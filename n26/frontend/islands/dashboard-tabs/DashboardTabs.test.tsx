import { captureSuccessToasts } from "../../test/toasts";
import { act, render, screen, within, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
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
            revision: "r1",
            requestKey: "first",
        },
    ],
    badges: {},
    csrfToken: "local-token",
    returnHref: "/n26/?from=local",
};

afterEach(() => {
    window.history.replaceState(null, "", "/");
    vi.unstubAllGlobals();
    sessionStorage.clear();
});

it("keeps the gang actions on Home tied to the chosen gang", async () => {
    const user = userEvent.setup();
    render(<DashboardTabs {...props} />);
    const trigger = screen.getByRole("button", {
        name: "Actions for Vex's Crew",
    });
    await user.click(trigger);
    for (const [name, href] of [
        ["View gang", gang.href],
        ["Edit gang settings", gang.editHref],
        ["Print", gang.printHref],
    ]) {
        expect(screen.getByText(name).closest("a")?.getAttribute("href")).toBe(
            href,
        );
    }
    await user.keyboard("{Escape}");
    expect(document.activeElement).toBe(trigger);
});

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

it("resets a gang query on Home and still submits to Gangs", async () => {
    const user = userEvent.setup();
    render(
        <DashboardTabs
            {...props}
            query="Vex"
            gangFilters={{ ...props.gangFilters, query: "Vex" }}
        />,
    );
    const search = screen.getByRole("searchbox", { name: "Search gangs" });
    await user.clear(search);
    expect(
        screen.getByRole("link", { name: "Reset search" }).getAttribute("href"),
    ).toBe("?tab=Gangs");
    expect(search.closest("form")?.getAttribute("action")).toBe("/gangs/");
});

it("preserves the search when changing panels and restores URL-selected panels", async () => {
    window.history.replaceState(null, "", props.returnHref);
    const user = userEvent.setup();
    render(<DashboardTabs {...props} />);
    const tabs = within(screen.getByRole("tablist", { name: "Home sections" }));
    const search = screen.getByRole("searchbox", { name: "Search gangs" });
    await user.type(search, "Rust");
    expect(screen.getByRole("status").textContent).toBe("1 of 2 gangs");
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
    expect(screen.getByRole("status").textContent).toBe("1 of 2 gangs");
    expect(screen.getByRole("link", { name: "Rust Choir" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Vex's Crew" })).toBeNull();
});

it("keeps invitations and setup visible when there are no campaigns", () => {
    render(<DashboardTabs {...props} selected="Campaigns" />);
    expect(screen.getByRole("status").textContent).toBe("0 campaigns");
    expect(
        screen.getByRole("link", { name: "set one up" }).getAttribute("href"),
    ).toBe(props.newCampaignHref);
    expect(screen.getByRole("button", { name: "Accept" })).toBeTruthy();
});

it("declines an invitation on Home without losing the selected tab", async () => {
    const toasts = captureSuccessToasts();
    history.replaceState(null, "", props.returnHref);
    const fetchMock = vi.fn().mockResolvedValueOnce(
        Response.json({
            answer: "decline",
            requestKey: "first",
            notice: "You declined Home league.",
        }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const user = userEvent.setup();
    render(<DashboardTabs {...props} />);
    const tab = screen.getByRole("tab", { name: "Campaigns" });
    await user.click(tab);
    await user.click(screen.getByRole("button", { name: "Decline" }));
    await waitFor(() => expect(toasts).toEqual(["You declined Home league."]));
    expect(screen.queryByRole("button", { name: "Accept" })).toBeNull();
    expect(tab.getAttribute("aria-selected")).toBe("true");
    const [url, request] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/campaigns/one/answer/");
    expect(Object.fromEntries(request.body)).toMatchObject({
        request_key: "first",
        revision: "r1",
        answer: "decline",
        csrfmiddlewaretoken: "local-token",
        next: "/n26/?from=local&tab=Campaigns",
    });
    await user.click(screen.getByRole("tab", { name: "Gangs" }));
    await user.click(tab);
    expect(screen.queryByRole("link", { name: "Home league" })).toBeNull();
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
