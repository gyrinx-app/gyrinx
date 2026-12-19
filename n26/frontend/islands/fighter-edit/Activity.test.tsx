import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it, vi } from "vitest";
import {
    FighterActivity,
    FighterHistory,
    type FighterActivityData,
} from "./Activity";

const controls = {
    blocked: false,
    pending: "",
    recent: "",
    problem: () => "",
    hire: vi.fn(),
    undo: vi.fn(),
    review: vi.fn(),
};
const activity: FighterActivityData = {
    commandHref: "/n26/actions/command/",
    marks: [],
    gangId: "gang",
    hireTime: null,
    panels: [],
    missingCounters: [{ id: "rank-xp", name: "XP" }],
    rankSummaries: [
        {
            id: "rank",
            table: "Ranks",
            title: "Recruit",
            counter: "XP",
            value: 0,
            nextThreshold: 3,
            nextTitle: "Veteran",
            remaining: 3,
        },
    ],
    rankHistory: [],
    actionHistory: [
        {
            id: "advance",
            name: "Advance",
            results: [
                {
                    id: "completed",
                    label: "Applied by hand",
                    href: "",
                    detail: "",
                    time: null,
                    threshold: "3 XP",
                    reportHref: "/n26/report/",
                    appliedByHand: true,
                    reopenHref: "/n26/actions/reopen/",
                    commandKey: "undo-key",
                    revision: 2,
                    undoHref: "",
                },
            ],
        },
    ],
    results: [],
};

it("shows zero progression and keeps tracking attached to its clicked counter", async () => {
    const onTrackProgression = vi.fn();
    const { rerender } = render(
        <FighterActivity
            {...{ activity, onTrackProgression, controls }}
            csrfToken="csrf"
            actionUrl="/edit/"
        />,
    );
    expect(screen.getByText("0 XP")).toBeTruthy();
    expect(screen.getByText("Next rank at 3 XP (3 to go).")).toBeTruthy();
    const button = screen.getByRole("button", { name: "Track XP" });
    await userEvent.click(button);
    expect(onTrackProgression).toHaveBeenCalledTimes(1);
    expect(onTrackProgression).toHaveBeenCalledWith("rank-xp");

    rerender(
        <FighterActivity
            {...{ activity, onTrackProgression }}
            csrfToken="csrf"
            actionUrl="/edit/"
            controls={controls}
            pendingCounter="rank-xp"
        />,
    );
    expect(button.getAttribute("data-busy")).toBe("on");
    expect((button as HTMLButtonElement).disabled).toBe(true);
});

it("sends the reviewed use to Undo and keeps its report link", async () => {
    render(<FighterHistory activity={activity} controls={controls} />);
    const button = screen.getByRole("button", {
        name: "Undo marking Advance as applied by hand",
    });
    await userEvent.click(button);
    expect(controls.undo).toHaveBeenCalledWith(
        expect.objectContaining({ commandKey: "undo-key", revision: 2 }),
        "Advance",
    );
    expect(
        screen
            .getByRole("link", { name: "Originating battle report" })
            .getAttribute("href"),
    ).toBe("/n26/report/");
});

it("shows a result with no timestamp", () => {
    const { container } = render(
        <FighterHistory
            activity={{
                ...activity,
                results: [
                    {
                        name: "Old injury",
                        kind: "Injury",
                        removed: true,
                        time: null,
                    },
                ],
            }}
            controls={controls}
        />,
    );
    expect(screen.getByText("Old injury")).toBeTruthy();
    expect(screen.getByText("Injury · Removed")).toBeTruthy();
    expect(container.querySelector("#n26-result-history time")).toBeNull();
});
