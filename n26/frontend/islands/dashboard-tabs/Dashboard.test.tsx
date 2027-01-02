import { render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Dashboard, type DashboardProps } from "./Dashboard";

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
const props: DashboardProps = {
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
    gangs: [gang],
    campaigns: [],
    invitations: [],
    badges: {},
    csrfToken: "",
    returnHref: "/n26/",
    person: { name: "patron", href: "/n26/users/@patron/", badge: null },
    patreonHref: "https://www.patreon.com/c/Gyrinx",
    discordHref: "https://discord.gg/WnJFKfyEuj",
    patreonIcon: {
        tag: "svg",
        props: { viewBox: "0 0 1080 1080", fill: "currentColor" },
        children: [{ tag: "path", props: { d: "M0 0" } }],
    },
    discordIcon: {
        tag: "svg",
        props: { viewBox: "0 0 24 24", fill: "currentColor" },
        children: [{ tag: "path", props: { d: "M1 1" } }],
    },
    changelog: {
        heading: "Latest updates",
        href: "/changelog/?tag=N26",
        empty: "Nothing new yet.",
        preview: 5,
        entries: [
            {
                id: "one",
                title: "Trading post",
                date: "7 Aug",
                href: "/changelog/one/?tag=N26",
                flairs: [],
                body: [
                    {
                        tag: "p",
                        attributes: {},
                        children: ["Everything with a price."],
                    },
                ],
            },
        ],
    },
};

afterEach(() => {
    vi.unstubAllGlobals();
});

it("greets the signed-in reader and keeps founding as the primary action", () => {
    render(<Dashboard {...props} />);
    expect(screen.getByRole("heading", { level: 1 }).textContent).toContain(
        "Hello, patron",
    );
    expect(
        screen.getByRole("link", { name: "patron" }).getAttribute("href"),
    ).toBe(props.person.href);
    expect(
        screen.getByRole("link", { name: "Create gang" }).getAttribute("href"),
    ).toBe(props.newGangHref);
    expect(
        screen
            .getByRole("link", { name: "Set up campaign" })
            .getAttribute("href"),
    ).toBe(props.newCampaignHref);
});

it("opens Patreon and Discord in a new tab from the greeting actions", () => {
    render(<Dashboard {...props} />);
    const patreon = screen.getByRole("link", { name: "Gyrinx on Patreon" });
    const discord = screen.getByRole("link", { name: "Gyrinx on Discord" });
    expect(patreon.getAttribute("href")).toBe(props.patreonHref);
    expect(discord.getAttribute("href")).toBe(props.discordHref);
    expect(patreon.getAttribute("target")).toBe("_blank");
    expect(discord.getAttribute("rel")).toBe("noopener");
    expect(patreon.querySelector("svg")?.getAttribute("viewBox")).toBe(
        "0 0 1080 1080",
    );
    expect(patreon.querySelector(".n26-icon-inline")).toBeTruthy();
});

it("lists the latest updates beside the home panels", () => {
    render(<Dashboard {...props} />);
    expect(
        screen.getByRole("heading", { name: "Latest updates" }),
    ).toBeTruthy();
    const viewAll = screen.getByRole("link", { name: "View all" });
    expect(viewAll.getAttribute("href")).toBe(props.changelog.href);
    expect(viewAll.className).toContain("text-sm");
    const updates = screen.getByRole("heading", { name: "Latest updates" });
    expect(updates.className).toContain("text-sm");
    expect(updates.className).toContain("font-medium");
    const section = updates.closest("[data-home-changelog]");
    expect(section?.className).toContain("flex-col");
    expect(section?.className).not.toContain("gap-2");
    const list = screen
        .getByRole("link", { name: "Trading post" })
        .closest("[data-home-changelog-entry]")?.parentElement;
    expect(list?.className).toContain("border-b");
    expect(list?.className).not.toContain("border-y");
    expect(
        screen.getByRole("link", { name: "Trading post" }).getAttribute("href"),
    ).toBe(props.changelog.entries[0].href);
    expect(screen.getByText("7 Aug")).toBeTruthy();
    expect(screen.getByText("Everything with a price.")).toBeTruthy();
});

it("shows changelog flairs beside the update title", () => {
    render(
        <Dashboard
            {...props}
            changelog={{
                ...props.changelog,
                entries: [
                    {
                        ...props.changelog.entries[0],
                        flairs: [
                            { text: "<b>New</b>", colour: "teal", pulse: true },
                            { text: "Updated", colour: "violet", pulse: false },
                        ],
                    },
                ],
            }}
        />,
    );
    const title = screen.getByRole("heading", { name: /Trading post/ });
    expect(title.textContent).toContain("<b>New</b>");
    expect(title.textContent).toContain("Updated");
    expect(screen.getByText("<b>New</b>").parentElement?.className).toContain(
        "n26-changelog-flair-pulse",
    );
    expect(screen.getByText("Updated").parentElement?.className).not.toContain(
        "n26-changelog-flair-pulse",
    );
});

it("says there is nothing new when the edition has no updates", () => {
    render(
        <Dashboard
            {...props}
            changelog={{ ...props.changelog, entries: [] }}
        />,
    );
    expect(screen.getByText("Nothing new yet.")).toBeTruthy();
});

it("keeps the compact changelog preview on a stacked layout", () => {
    vi.stubGlobal(
        "matchMedia",
        vi.fn().mockReturnValue({
            matches: false,
            addEventListener: vi.fn(),
            removeEventListener: vi.fn(),
        }),
    );
    const entries = Array.from({ length: 8 }, (_, index) => ({
        id: String(index),
        title: `Home update ${index}`,
        date: "1 Aug",
        href: `/changelog/${index}/`,
        flairs: [],
        body: [],
    }));
    render(
        <Dashboard {...props} changelog={{ ...props.changelog, entries }} />,
    );
    expect(screen.getByRole("link", { name: "Home update 4" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Home update 5" })).toBeNull();
    expect(
        screen
            .getByText("Home update 5")
            .closest("[data-home-changelog-entry]"),
    ).toHaveProperty("hidden", true);
});
