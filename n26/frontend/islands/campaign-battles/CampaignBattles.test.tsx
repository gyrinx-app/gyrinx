import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CampaignBattles, type CampaignBattlesProps } from "./CampaignBattles";

const active: CampaignBattlesProps = {
    listing: "active",
    title: "Battles",
    lead: "Every battle recorded in Dust Falls, except archived ones.",
    breadcrumbs: [
        { label: "Campaigns", href: "/n26/campaigns/" },
        { label: "Dust Falls", href: "/n26/campaigns/dust/" },
        { label: "Battles" },
    ],
    action: "/n26/campaigns/dust/battles/",
    clearHref: "/n26/campaigns/dust/battles/",
    narrowed: false,
    summary: "1 of 1 battle",
    sort: {
        id: "battles-sort",
        name: "sort",
        label: "Sort by",
        value: "-date",
        errors: [],
        options: [
            { value: "-date", label: "Date, newest first" },
            { value: "date", label: "Date, oldest first" },
        ],
    },
    gang: {
        id: "battles-gang",
        name: "gang",
        label: "Gang",
        value: "",
        errors: ["Select a valid choice."],
        options: [
            { value: "", label: "All gangs" },
            { value: "gang-1", label: "Ashen Choir" },
        ],
    },
    headings: [
        { label: "Battle", href: "?sort=scenario", state: "" },
        { label: "Date", href: "?sort=date", state: "descending" },
    ],
    lines: [
        {
            href: "/n26/campaigns/dust/battles/battle-1/",
            title: "Stand-off",
            result: "Won by Ashen Choir",
            date: "3 Aug 2026",
            dateIso: "2026-08-03",
            gangs: [
                {
                    id: "gang-1",
                    name: "Ashen Choir",
                    colour: "var(--color-amber-500)",
                    typeName: "Outcasts",
                    starting: 2,
                    won: true,
                    owner: {
                        name: "player",
                        href: "/u/player/",
                        badge: {
                            label: "Supporter",
                            svg: {
                                tag: "svg",
                                props: { viewBox: "0 0 24 24" },
                                children: [
                                    {
                                        tag: "rect",
                                        props: {
                                            x: "1",
                                            y: "2",
                                            width: "3",
                                            height: "4",
                                        },
                                    },
                                ],
                            },
                        },
                    },
                },
            ],
            stake: {
                name: "The Sump",
                kind: "Territory",
                awardedTo: "Ashen Choir",
            },
        },
    ],
    empty: "",
};

it("lists a battle with its winner, stake and sort", () => {
    const { container } = render(<CampaignBattles {...active} />);
    expect(container.firstElementChild?.className).toBe("flex flex-col gap-6");
    const form = document.querySelector("form");
    expect(form?.getAttribute("method")).toBe("get");
    expect(form?.getAttribute("action")).toBe(active.action);
    expect(screen.getByLabelText("Sort by")).toBeTruthy();
    const gang = screen.getByRole("combobox", {
        name: "Gang",
        description: "Select a valid choice.",
    });
    expect(gang.getAttribute("aria-invalid")).toBe("true");
    expect(screen.getByRole("button", { name: "Apply filters" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Clear filters" })).toBeNull();
    expect(screen.getByText("1 of 1 battle")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Stand-off" }).getAttribute("href"),
    ).toBe("/n26/campaigns/dust/battles/battle-1/");
    expect(screen.getByText(/2 starting/)).toBeTruthy();
    expect(screen.getByRole("img", { name: "Winner" })).toBeTruthy();
    expect(screen.getByText("The Sump")).toBeTruthy();
    expect(screen.getByText("Territory · to Ashen Choir")).toBeTruthy();
    const players = screen.getAllByRole("link", { name: /player/ });
    expect(players).toHaveLength(2);
    const accent = players.find((link) =>
        link.className.includes("text-accent-text"),
    );
    expect(accent?.className).toContain("whitespace-nowrap");
    expect(accent?.querySelector('[role="img"]')).toBeTruthy();
    expect(
        screen.getByRole("link", { name: /Date/ }).getAttribute("aria-current"),
    ).toBe("true");
    expect(screen.getByLabelText("sorted descending")).toBeTruthy();
});

it("restores a sort without a gang and can clear it", () => {
    render(
        <CampaignBattles
            {...active}
            narrowed
            sort={{ ...active.sort, value: "date" }}
            gang={{ ...active.gang, errors: [] }}
        />,
    );
    const form = screen
        .getByRole("button", { name: "Apply filters" })
        .closest("form")!;
    expect(Array.from(new FormData(form))).toEqual([
        ["sort", "date"],
        ["gang", ""],
    ]);
    expect(
        screen
            .getByRole("link", { name: "Clear filters" })
            .getAttribute("href"),
    ).toBe(active.clearHref);
});

it("offers clear when the list is narrowed and names an empty filter", () => {
    render(
        <CampaignBattles
            {...active}
            narrowed
            lines={[]}
            empty="No battles match."
            summary="0 of 1 battle"
        />,
    );
    expect(screen.getByRole("link", { name: "Clear filters" })).toBeTruthy();
    expect(screen.getByText("No battles match.")).toBeTruthy();
});

it("pages archived battles without a filter", () => {
    render(
        <CampaignBattles
            listing="archived"
            title="Archived battles"
            lead="Dust Falls"
            intro="Open a battle to view its saved records or restore it."
            breadcrumbs={[{ label: "Archived battles" }]}
            lines={[
                {
                    href: "/n26/campaigns/dust/battles/old/",
                    title: "Cancelled",
                    result: "Not recorded",
                    date: "1 Aug 2026",
                    dateIso: "2026-08-01",
                    gangs: "Ashen Choir, Rust Kings",
                },
            ]}
            empty=""
            pages={{
                previous: "",
                next: "?page=2",
                label: "Page 1 of 2",
                numbers: [],
            }}
        />,
    );
    expect(
        screen.getByText(
            "Open a battle to view its saved records or restore it.",
        ),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Apply filters" })).toBeNull();
    expect(screen.getByRole("link", { name: "Cancelled" })).toBeTruthy();
    expect(screen.getByText("Ashen Choir, Rust Kings")).toBeTruthy();
    expect(screen.getByText("Page 1 of 2")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "Next page" }).getAttribute("href"),
    ).toBe("?page=2");
});
