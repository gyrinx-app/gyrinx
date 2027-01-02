import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
    CampaignRecentBattles,
    type CampaignRecentBattlesProps,
} from "./CampaignRecentBattles";

const populated: CampaignRecentBattlesProps = {
    empty: "No battles yet.",
    noGangs: "No gangs named",
    showAll: "Show all 3 battles",
    showAllHref: "/n26/campaigns/dust/battles/",
    lines: [
        {
            href: "/n26/campaigns/dust/battles/unnamed/",
            title: "Battle on 17 Aug 2026",
            date: "17 Aug 2026",
            dateIso: "2026-08-17",
            result: "No outcome yet",
            gangs: [],
        },
        {
            href: "/n26/campaigns/dust/battles/ambush/",
            title: "Ambush",
            date: "10 Aug 2026",
            dateIso: "2026-08-10",
            result: "Won by The Ashen Choir",
            gangs: [
                { name: "Pit of Teeth", colour: "red", won: false },
                { name: "The Ashen Choir", colour: "blue", won: true },
            ],
        },
        {
            href: "/n26/campaigns/dust/battles/stand-off/",
            title: "Stand-off",
            date: "3 Aug 2026",
            dateIso: "2026-08-03",
            result: "No outcome yet",
            gangs: [
                { name: "Pit of Teeth", colour: "red", won: false },
                { name: "The Ashen Choir", colour: "blue", won: false },
            ],
        },
    ],
};

test("draws recent battles, winners and the full listing link", () => {
    render(<CampaignRecentBattles {...populated} />);
    expect(
        screen.getByRole("link", { name: "Ambush" }).getAttribute("href"),
    ).toBe("/n26/campaigns/dust/battles/ambush/");
    expect(screen.getByText("Won by The Ashen Choir")).toBeTruthy();
    expect(screen.getByLabelText("Winner")).toBeTruthy();
    expect(screen.getByText("No gangs named")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "Show all 3 battles" })
            .getAttribute("href"),
    ).toBe("/n26/campaigns/dust/battles/");
    expect(screen.queryByText("No battles yet.")).toBeNull();
});

test("says when the campaign has no battles", () => {
    render(<CampaignRecentBattles {...populated} lines={[]} showAll="" />);
    expect(screen.getByText("No battles yet.")).toBeTruthy();
    expect(screen.queryByRole("link", { name: /Show all/ })).toBeNull();
});

test("links a single battle without a count", () => {
    render(
        <CampaignRecentBattles
            {...populated}
            lines={[populated.lines[2]]}
            showAll="Show all battles"
        />,
    );
    expect(screen.getByRole("link", { name: "Show all battles" })).toBeTruthy();
    expect(screen.queryByText("Show all 1 battles")).toBeNull();
});
