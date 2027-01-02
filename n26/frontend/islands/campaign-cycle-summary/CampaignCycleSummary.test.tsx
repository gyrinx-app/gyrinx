import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test } from "vitest";
import {
    CampaignCycleSummary,
    type CampaignCycleSummaryProps,
} from "./CampaignCycleSummary";

const summary: CampaignCycleSummaryProps = {
    phase: "Occupation",
    phaseCaption: "Current phase",
    cycleCaption: "Current cycle",
    name: "Cycle 2",
    order: 2,
    dates: {
        kind: "range",
        start: "8",
        startIso: "2026-11-08",
        end: "14 Nov 2026",
        endIso: "2026-11-14",
    },
    until: "2 cycles until Downtime",
    actionHref: "/n26/campaigns/dust/cycles/end/",
    actionLabel: "End cycle",
    scheduleHref: "/n26/campaigns/dust/schedule/",
    editHref: "/n26/campaigns/dust/cycles/plan/",
    phaseDescription: "",
    cycleDescription: "",
    phaseEffects: null,
    cycleEffects: null,
    postCycle: {
        cycle: "Cycle 1",
        expanded: false,
        show: "Show 2 gangs",
        hide: "Hide 2 gangs",
        helpLabel: "About the post-cycle sequence",
        help: "Open a gang’s sequence to collect income and resolve fighter actions for the cycle that just ended. Phase entry credits are a separate payment when a gang enters a new phase.",
        headings: [
            "Gang",
            "Cycle income",
            "Fighter actions",
            "Phase entry credits",
        ],
        caption: "Post-cycle sequence for Cycle 1",
        gangs: [
            {
                name: "Ash Lanterns",
                href: "/n26/campaigns/dust/gangs/ash/post-cycle/",
                sequence: "View sequence",
                sequenceFor: "View sequence for Ash Lanterns",
                income: "Ready to collect",
                actions: ["Check sequence"],
                credits: { kind: "text", text: "No automatic payment" },
            },
            {
                name: "Iron Choir",
                href: "/n26/campaigns/dust/gangs/iron/post-cycle/",
                sequence: "View sequence",
                sequenceFor: "View sequence for Iron Choir",
                income: "Ready to collect",
                actions: ["Check sequence"],
                credits: { kind: "text", text: "No automatic payment" },
            },
        ],
    },
};

test("draws the current cycle, dates and owner actions", () => {
    render(<CampaignCycleSummary {...summary} />);
    expect(screen.getByRole("heading", { name: /Occupation/ })).toBeTruthy();
    expect(screen.getByText("2 cycles until Downtime")).toBeTruthy();
    expect(
        screen.getByRole("link", { name: "End cycle" }).getAttribute("href"),
    ).toBe(summary.actionHref);
    expect(
        screen
            .getByRole("link", { name: "Edit campaign schedule" })
            .getAttribute("href"),
    ).toBe(summary.editHref);
});

test("keeps a multi-gang post-cycle table behind its disclosure", async () => {
    const user = userEvent.setup();
    render(<CampaignCycleSummary {...summary} />);
    const disclosure = screen.getByText("Show 2 gangs").closest("details");
    expect(disclosure?.open).toBe(false);
    await user.click(screen.getByText("Show 2 gangs"));
    expect(disclosure?.open).toBe(true);
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByText("Ash Lanterns")).toBeTruthy();
    expect(
        screen
            .getByRole("link", { name: "View sequence for Ash Lanterns" })
            .getAttribute("href"),
    ).toBe("/n26/campaigns/dust/gangs/ash/post-cycle/");
});

test("keeps a restored post-cycle disclosure open", () => {
    render(
        <CampaignCycleSummary
            {...summary}
            postCycle={{ ...summary.postCycle!, expanded: true }}
        />,
    );
    expect(screen.getByText("Hide 2 gangs").closest("details")?.open).toBe(
        true,
    );
});

test("shows a single gang sequence without a disclosure", () => {
    render(
        <CampaignCycleSummary
            {...summary}
            postCycle={{
                ...summary.postCycle!,
                gangs: [summary.postCycle!.gangs[0]],
            }}
        />,
    );
    expect(screen.queryByText("Show 2 gangs")).toBeNull();
    expect(screen.getByRole("table")).toBeTruthy();
    expect(screen.getByText("Ash Lanterns")).toBeTruthy();
});
