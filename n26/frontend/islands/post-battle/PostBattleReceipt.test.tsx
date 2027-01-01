import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import {
    PostBattleReceipt,
    type PostBattleReceiptProps,
} from "./PostBattleReceipt";

const props: PostBattleReceiptProps = {
    reportId: "report-1",
    pageTitle: "Recorded results · Ashen Choir",
    receiptHref: "/receipt/",
    recoveryKey: "post-battle:user:report-1",
    editorHref: "/editor/",
    csrfToken: "token",
    sequence: 1,
    latestSequence: 2,
    title: "Recorded results",
    lead: "Stand-off · 20 Sep 2026",
    gangHref: "/n26/gangs/ash/",
    recorded:
        "Recorded by player on 20 September 2026, 18:00. This receipt keeps the values recorded at that time.",
    breadcrumbs: [
        { label: "Ashen Choir", href: "/n26/gangs/ash/" },
        { label: "Post-battle", href: "/n26/gangs/ash/post-battle/" },
        { label: "Stand-off" },
    ],
    mission: {
        totalText: "+20¢",
        changeText: "",
        balanceText: "1020¢",
        reason: "",
        creditLines: [{ reason: "Scenario reward", amountText: "+20¢" }],
        gangCounters: [{ name: "Reputation", before: 5, after: 7 }],
    },
    stake: null,
    models: [
        {
            name: "Cinder",
            participated: true,
            awards: ["Last fighter standing"],
            xpChanged: true,
            xpChange: 2,
            xpBefore: 0,
            xpAfter: 2,
            counters: [
                {
                    name: "Kill Count",
                    before: 2,
                    after: 3,
                    parts: "+1 entered",
                },
            ],
            effects: ["Bloodied"],
            statusChanged: true,
            statusBefore: "Active",
            statusBeforeColour: "ink",
            statusAfter: "Recovery",
            statusAfterColour: "amber",
            equipmentChanged: true,
            equipmentDisposition: "stash",
            equipmentNames: ["Stub gun"],
            equipmentExclusions: ["Knife"],
            note: "Held the bridge.",
        },
    ],
    revisions: [
        { sequence: 2, href: "/receipt/2/", current: false },
        { sequence: 1, href: "", current: true },
    ],
    correction: null,
};

test("shows the original figures and identifies earlier revisions", () => {
    const { container } = render(<PostBattleReceipt {...props} />);
    expect(container.firstElementChild?.className).toBe("flex flex-col gap-6");
    expect(
        screen.getByRole("heading", { level: 1, name: "Recorded results" }),
    ).toBeTruthy();
    const notice = screen.getByRole("alert");
    expect(notice.textContent).toContain("Recorded by player");
    expect(notice.textContent).not.toContain("Recorded results");
    expect(notice.className).toContain("rounded-box");
    expect(notice.textContent).toContain("Viewing revision 1 of 2.");
    expect(notice.className).not.toContain("rounded-xl");
    expect(notice.className).not.toContain("emerald");
    expect(notice.querySelector(".font-medium")).toBeNull();
    expect(notice.parentElement?.className).not.toContain("max-w-4xl");
    const text = document.body.textContent ?? "";
    expect(text).toContain("Credits from this battle");
    expect(text).toContain("+20¢");
    expect(text).not.toContain("Change from the last version");
    expect(text).toContain("Scenario reward");
    expect(text).toContain("Reputation");
    expect(text).toContain("5 → 7");
    expect(text).toContain("Kill Count: 2 → 3 (+1 entered)");
    expect(text).toContain("+2 XP · 0 → 2 XP");
    expect(text.indexOf("+2 XP")).toBeLessThan(text.indexOf("Bloodied"));
    expect(text.indexOf("Bloodied")).toBeLessThan(text.indexOf("Status:"));
    expect(text).toContain("Moved to the stash: Stub gun.");
    expect(text).toContain("Held the bridge.");
    expect(screen.getByText("Revision 1").closest("a")).toBeNull();
    expect(screen.getByRole("link", { name: "Revision 2" })).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: "Correct results" }),
    ).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "View latest results" })
            .getAttribute("href"),
    ).toBe("/receipt/");
});

test("a draft offers continue, and a closed report has no correction control", () => {
    const { rerender } = render(
        <PostBattleReceipt
            {...props}
            latestSequence={1}
            correction={{
                kind: "continue",
                href: "/editor/",
                generation: "draft",
            }}
            models={[]}
            mission={{ ...props.mission, creditLines: [], gangCounters: [] }}
        />,
    );
    expect(
        screen
            .getByRole("link", { name: "Continue correction" })
            .getAttribute("href"),
    ).toBe("/editor/");
    expect(screen.getByText("No model updates.")).toBeTruthy();
    rerender(
        <PostBattleReceipt {...props} latestSequence={1} correction={null} />,
    );
    expect(
        screen.queryByRole("button", { name: "Correct results" }),
    ).toBeNull();
    expect(
        screen.queryByRole("link", { name: "Continue correction" }),
    ).toBeNull();
});

test("receipt shows the frozen gross earnings, capped payment and recorded ruling", () => {
    render(
        <PostBattleReceipt
            {...props}
            mission={{
                ...props.mission,
                actions: [
                    { id: "gross", label: "Battle earnings", value: "+8¢" },
                    {
                        id: "levy",
                        label: "Harbour levy",
                        value: "Gyrinx · 3 · −8¢ paid of 15¢ due",
                    },
                    {
                        id: "other",
                        label: "Flooded vault",
                        value: "Recorded · 7 + 4 · Take the highest.",
                    },
                ],
            }}
        />,
    );
    expect(screen.getByText("Battle earnings")).toBeTruthy();
    expect(screen.getByText(/−8¢ paid of 15¢ due/)).toBeTruthy();
    expect(screen.getByText(/Take the highest/)).toBeTruthy();
});
