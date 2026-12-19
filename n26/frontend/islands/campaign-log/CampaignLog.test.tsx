import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { CampaignLog, type CampaignLogProps } from "./CampaignLog";

const page: CampaignLogProps = {
    title: "Log",
    lead: "Everything done in Dust Falls, newest first.",
    owner: { name: "arb", href: "/u/arb/", badge: null },
    campaignsHref: "/n26/campaigns/",
    campaignName: "Dust Falls",
    campaignHref: "/n26/campaigns/dust/",
    action: "/n26/campaigns/dust/log/",
    clearHref: "/n26/campaigns/dust/log/",
    narrowed: false,
    summary: "2 of 2 entries",
    recordHref: "/n26/campaigns/dust/rolls/new/",
    recordLabel: "Log a dice roll",
    filters: {
        player: {
            id: "log-player",
            name: "player",
            label: "Player or arbitrator",
            value: "",
            errors: [],
            options: [
                { value: "", label: "Everyone" },
                { value: "7", label: "player" },
            ],
        },
        gang: {
            id: "log-gang",
            name: "gang",
            label: "Gang",
            value: "",
            errors: [],
            options: [{ value: "", label: "All gangs" }],
        },
        kind: {
            id: "log-kind",
            name: "kind",
            label: "Action type",
            value: "",
            errors: [],
            options: [{ value: "", label: "All action types" }],
        },
        fromDate: {
            id: "log-from-date",
            name: "from_date",
            label: "From date",
            value: "",
            errors: [],
        },
        toDate: {
            id: "log-to-date",
            name: "to_date",
            label: "To date",
            value: "",
            errors: ["Choose an end date on or after the start date."],
        },
    },
    days: [
        {
            label: "1 October 2026",
            acts: [
                {
                    time: "12:00",
                    datetime: "2026-10-01T12:00:00+00:00",
                    whenTitle: "1 Oct 2026, noon",
                    gangName: "Rust Kings",
                    actor: "",
                    actorUser: {
                        name: "player",
                        href: "/u/player/",
                        badge: null,
                    },
                    spans: [{ text: "added 7 to Meat", href: "" }],
                    note: "A note",
                    subs: [{ name: "Meat", detail: "Counter" }],
                },
            ],
        },
    ],
    empty: "",
    pages: null,
};

it("filters through a GET form and links the dice roll", () => {
    render(<CampaignLog {...page} />);
    const form = document.querySelector("form");
    expect(form?.getAttribute("method")).toBe("get");
    expect(form?.getAttribute("action")).toBe(page.action);
    expect(screen.getByLabelText("Player or arbitrator")).toBeTruthy();
    expect(screen.getByLabelText("From date")).toBeTruthy();
    expect(
        screen.getByText("Choose an end date on or after the start date."),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: "Apply filters" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Clear filters" })).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Log a dice roll" })
            .getAttribute("href"),
    ).toBe(page.recordHref);
    for (const name of ["arb", "player"]) {
        const link = screen.getByRole("link", { name });
        expect(link.classList.contains("wrap-anywhere")).toBe(true);
    }
    expect(screen.getByText("added 7 to Meat")).toBeTruthy();
    expect(screen.getByText("Rust Kings")).toBeTruthy();
});

it("underlines the roll and battle without joining their links or underlining the actor", () => {
    const day = page.days[0];
    const act = {
        ...day.acts[0],
        spans: [
            { text: "recorded a roll", href: "/n26/campaigns/dust/rolls/1/" },
            { text: " in ", href: "" },
            { text: "Stand-off", href: "/n26/campaigns/dust/battles/2/" },
        ],
    };
    render(<CampaignLog {...page} days={[{ ...day, acts: [act] }]} />);
    for (const { text, href } of act.spans.filter((span) => span.href)) {
        const link = screen.getByRole("link", { name: text });
        expect(link.getAttribute("href")).toBe(href);
        expect(link.firstElementChild?.classList.contains("underline")).toBe(
            true,
        );
    }
    const actor = screen.getByRole("link", { name: "player" });
    expect(actor.closest("p")?.textContent).toBe(
        "player recorded a roll in Stand-off",
    );
    expect(actor.querySelector(".underline")).toBeNull();
});

it("submits the selected player with both date bounds and blank options", () => {
    const { filters } = page;
    render(
        <CampaignLog
            {...page}
            narrowed
            filters={{
                ...filters,
                player: { ...filters.player, value: "7" },
                fromDate: { ...filters.fromDate, value: "2026-12-16" },
                toDate: { ...filters.toDate, value: "2026-12-18", errors: [] },
            }}
        />,
    );
    const form = screen
        .getByRole("button", { name: "Apply filters" })
        .closest("form")!;
    expect(Array.from(new FormData(form))).toEqual([
        ["player", "7"],
        ["gang", ""],
        ["kind", ""],
        ["from_date", "2026-12-16"],
        ["to_date", "2026-12-18"],
    ]);
});

it("offers clear filters only when the log is narrowed", () => {
    render(
        <CampaignLog
            {...page}
            narrowed
            days={[]}
            empty="No activity matches these filters."
        />,
    );
    expect(screen.getByRole("link", { name: "Clear filters" })).toBeTruthy();
    expect(screen.getByText("No activity matches these filters.")).toBeTruthy();
});
