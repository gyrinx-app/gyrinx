import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { CampaignPlayers, type CampaignPlayersProps } from "./CampaignPlayers";

const populated: CampaignPlayersProps = {
    counts: "2 accepted players · 1 pending invitation",
    empty: "No players yet.",
    playerHeading: "Player",
    statusHeading: "Status",
    badges: {},
    players: [
        {
            person: {
                name: "ash-player",
                href: "/n26/users/ash-player/",
                badge: null,
            },
            gangs: [
                { name: "The Ashen Choir", href: "/n26/gangs/choir/" },
                { name: "Pit of Teeth", href: "/n26/gangs/pit/" },
            ],
            status: "Accepted",
            colour: "green",
            participation: "Playing",
        },
        {
            person: {
                name: "pending-player",
                href: "/n26/users/pending-player/",
                badge: null,
            },
            gangs: [],
            status: "Invited",
            colour: "orange",
            participation: "",
        },
        {
            person: {
                name: "declined-player",
                href: "/n26/users/declined-player/",
                badge: null,
            },
            gangs: [],
            status: "Declined",
            colour: "ink",
            participation: "",
        },
        {
            person: {
                name: "no-gang-player",
                href: "/n26/users/no-gang-player/",
                badge: null,
            },
            gangs: [],
            status: "Accepted",
            colour: "green",
            participation: "No gang yet",
        },
    ],
};

test("draws invitation counts, gang links and each invitation state", () => {
    render(<CampaignPlayers {...populated} />);
    expect(
        screen.getByText("2 accepted players · 1 pending invitation"),
    ).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "ash-player" }).getAttribute("href"),
    ).toBe("/n26/users/ash-player/");
    expect(
        screen
            .getByRole("link", { name: "The Ashen Choir" })
            .getAttribute("href"),
    ).toBe("/n26/gangs/choir/");
    expect(screen.getByText("Playing")).toBeTruthy();
    expect(screen.getByText("No gang yet")).toBeTruthy();
    expect(screen.getByText("Invited")).toBeTruthy();
    expect(screen.getByText("Declined")).toBeTruthy();
    expect(screen.queryByText("No players yet.")).toBeNull();
});

test("says when the campaign has no players", () => {
    render(
        <CampaignPlayers
            {...populated}
            counts="0 accepted players · 0 pending invitations"
            players={[]}
        />,
    );
    expect(screen.getByText("No players yet.")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
});
