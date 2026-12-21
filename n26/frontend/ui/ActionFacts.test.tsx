import { render, screen } from "@testing-library/react";
import { expect, test, vi } from "vitest";
import { ActionFacts } from "./ActionFacts";

const base = {
    stage: "review",
    outcome: "Augment a carried rig",
    selection_summary: "Hunting rig: Tier1",
    show_outcome: true,
    outcome_description: "Raise one tier.",
    reviewChoice: {
        label: "Selection",
        title: "Hunting rig: Tier1",
        description: "Improve S by1.\nImprove T by1.",
        meta: "Model rating0¢ →20¢",
    },
    changes: [],
    receipt: [{ label: "Rating", value: "+20¢" }],
};
test.each([true, false])(
    "a check receipt labels the actual verdict, passed=%s",
    (passed) => {
        render(
            <ActionFacts
                facts={{
                    ...base,
                    stage: "done",
                    show_outcome: false,
                    reviewChoice: {
                        ...base.reviewChoice,
                        passed,
                        title: "Mara’s Willpower check",
                    },
                }}
                modelName="Mara"
                frozen={false}
                onNavigate={vi.fn()}
            />,
        );
        const verdict = passed ? "Passed" : "Failed";
        expect(
            screen.getByRole("heading", {
                name: `${verdict} Mara’s Willpower check`,
            }),
        ).toBeTruthy();
    },
);

test.each([
    ["failure", "Failed Unworthy"],
    ["success", "Succeeded Heeded"],
    [undefined, "No answer"],
] as const)(
    "a rolled result leads with its authored verdict (%s)",
    (verdict, heading) => {
        const title = verdict ? heading.split(" ")[1] : heading;
        render(
            <ActionFacts
                facts={{
                    ...base,
                    stage: "done",
                    show_outcome: false,
                    receipt: [],
                    reviewChoice: {
                        ...base.reviewChoice,
                        title,
                        rolled: true,
                        verdict,
                        description: "Recruit replaced Rune.",
                        rollContext: [{ label: "Travel pass", value: "North" }],
                        rolls: [
                            {
                                dice: "D6",
                                faces: [2],
                                total: 2,
                                description: "",
                            },
                        ],
                    },
                }}
                modelName="Mara"
                frozen={false}
                onNavigate={vi.fn()}
            />,
        );
        expect(screen.getByRole("heading", { name: heading })).toBeTruthy();
        expect(screen.getAllByText(title)).toHaveLength(1);
        expect(screen.queryByText("Completed")).toBeNull();
        expect(
            screen.getByText("Recruit replaced Rune.").closest("details"),
        ).toBeNull();
        expect(screen.getByText("North").closest("details")?.open).toBe(false);
    },
);

test("a single tally can name an outcome without repeating the heading", () => {
    render(
        <ActionFacts
            facts={{
                ...base,
                outcome: "Add trade points",
                outcome_description: "",
                reviewChoice: null,
                receipt: [{ label: "Add trade points", value: "+3 TP" }],
            }}
            modelName="Mara"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getAllByText("Add trade points")).toHaveLength(1);
    expect(screen.getByText("+3 TP")).toBeTruthy();
});

test("review shows the outcome, selection and a small change control", () => {
    render(
        <ActionFacts
            facts={{ ...base, change_href: "/change/" }}
            modelName="Mara"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Augment a carried rig" }),
    ).toBeTruthy();
    expect(
        screen.getByRole("heading", { name: "Hunting rig: Tier1" }),
    ).toBeTruthy();
    expect(screen.getByText(/Improve S/).className).toContain(
        "whitespace-pre-line",
    );
    expect(
        screen.getByRole("link", { name: "Change selection" }).className,
    ).toContain("py-1");
});
test("the review keeps a distinct change link without repeating Back", () => {
    const props = {
        facts: { ...base, change_href: "/change/" },
        modelName: "Mara",
        frozen: false,
        onNavigate: vi.fn(),
    };
    const view = render(<ActionFacts {...props} backHref="/change/" />);
    expect(screen.queryByRole("link", { name: "Change selection" })).toBeNull();
    view.rerender(<ActionFacts {...props} backHref="/skills/" />);
    expect(screen.getByRole("link", { name: "Change selection" })).toBeTruthy();
});
test("advancement review leads with the skill and rating before the source", () => {
    render(
        <ActionFacts
            facts={{
                ...base,
                show_outcome: false,
                reviewChoice: {
                    label: "",
                    title: "Sharpshooter",
                    description: "",
                    meta: "Rating +15¢",
                    source: "From Select Secondary skill",
                },
            }}
            modelName="Mara"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getByRole("heading", { name: "Sharpshooter" })).toBeTruthy();
    expect(
        screen.getByText("Rating +15¢").nextElementSibling?.textContent,
    ).toBe("From Select Secondary skill");
    expect(screen.queryByText("Advancement")).toBeNull();
});
test("random advancement review shows the actual D6 alongside the result", () => {
    render(
        <ActionFacts
            facts={{
                ...base,
                show_outcome: false,
                change_href: "/choose/",
                reviewChoice: {
                    label: "",
                    title: "Clamber",
                    description: "",
                    meta: "Rating +5¢",
                    source: "From Random Primary skill",
                    roll: 2,
                },
            }}
            modelName="Fen"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    const die = screen.getByRole("img", { name: "A die showing 2" });
    const panel = die.closest("section")!;
    expect(panel.textContent).toContain("Rolled 2 on a D6");
    expect(panel.textContent).toContain("Clamber");
    expect(panel.textContent).toContain("Rating +5¢");
    expect(panel.textContent).toContain("From Random Primary skill");
    expect(screen.getByRole("link", { name: "Change selection" })).toBeTruthy();
});
test("review and completion share the same selection and counter layout", () => {
    const props = { modelName: "Mara", frozen: false, onNavigate: vi.fn() };
    const review = {
        ...base,
        receipt: [],
        changes: [
            {
                kind: "counter",
                name: "XP",
                before: 4,
                after: 6,
                removed_count: 0,
                slot_type: "",
            },
        ],
    };
    const { rerender } = render(<ActionFacts facts={review} {...props} />);
    expect(
        screen.getByRole("heading", { name: "Review" }).querySelector("svg"),
    ).toBeNull();
    const proposal = screen.getByRole("heading", { name: "Hunting rig: Tier1" })
        .parentElement?.outerHTML;
    const proposedChanges = screen.getByRole("heading", { name: "Changes" })
        .parentElement?.outerHTML;
    rerender(
        <ActionFacts
            facts={{
                ...base,
                stage: "done",
                receipt: [
                    { label: "XP", value: "4 → 6" },
                    { label: "Rating", value: "+20¢", kind: "rating" },
                ],
            }}
            {...props}
        />,
    );
    const completed = screen.getByRole("heading", { name: "Completed" });
    expect(completed.querySelector('svg[aria-hidden="true"]')).toBeTruthy();
    expect(
        completed
            .closest("section")
            ?.classList.contains("n26-form-section-card"),
    ).toBe(true);
    expect(
        screen.getByRole("heading", { name: "Hunting rig: Tier1" })
            .parentElement?.outerHTML,
    ).toBe(proposal);
    expect(
        screen.getByRole("heading", { name: "Changes" }).parentElement
            ?.outerHTML,
    ).toBe(proposedChanges);
});
test("undo shows the applied roll, rating and consequences", () => {
    render(
        <ActionFacts
            facts={{
                ...base,
                stage: "undo",
                show_outcome: false,
                keeps_stashed_weapons: true,
                reviewChoice: {
                    ...base.reviewChoice,
                    title: "Clamber",
                    roll: 2,
                },
            }}
            modelName="Mara"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getByRole("img", { name: "A die showing 2" })).toBeTruthy();
    expect(screen.getByText("Clamber")).toBeTruthy();
    const consequences = screen.getByRole("note");
    expect(consequences.textContent).toContain("earned use will be available");
    expect(consequences.textContent).toContain(
        "Weapons moved to the stash stay there.",
    );
});

test("counter undo shows the award reversal in the shared card", () => {
    const detail = "Recorded actions will show this action as undone.";
    render(
        <ActionFacts
            facts={{
                ...base,
                stage: "undo",
                show_outcome: false,
                reviewChoice: null,
                receipt: [],
                undo_label: "Undo Intensive Training",
                undo_detail: detail,
                changes: [
                    {
                        kind: "counter",
                        name: "Marks",
                        before: 7,
                        after: 4,
                        removed_count: 0,
                        slot_type: "",
                    },
                ],
            }}
            modelName="Mara"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    const card = screen
        .getByRole("heading", { name: "Undo Intensive Training" })
        .closest("section");
    expect(card?.classList.contains("n26-form-section-card")).toBe(true);
    expect(card?.textContent).toContain("7 → 4");
    expect(screen.getByRole("note").textContent).toContain(detail);
});

test.each([
    [-2, "Total 5", "Modifiers −2"],
    [2, "Total 9", "Modifiers +2"],
    [0, "Rolled 7", ""],
] as const)(
    "shows the adjusted total first with modifier %i",
    (modifier, title, adjustment) => {
        render(
            <ActionFacts
                facts={{
                    ...base,
                    stage: "done",
                    reviewChoice: {
                        ...base.reviewChoice,
                        rolls: [
                            {
                                dice: "2D6",
                                total: 7,
                                modifier,
                                faces: [2, 5],
                                description: "",
                            },
                        ],
                    },
                }}
                modelName="Fen"
                frozen={false}
                onNavigate={vi.fn()}
            />,
        );
        const panel = screen
            .getByRole("img", { name: "A die showing 2" })
            .closest("section")!;
        expect(panel.textContent).toContain("Rolled 7 on 2D6");
        expect(panel.textContent?.startsWith(title)).toBe(true);
        if (modifier) expect(panel.textContent).toContain(adjustment);
        else expect(panel.textContent).not.toContain("Modifiers");
    },
);

test("repeated single dice keep their faces and effects in the same row", () => {
    render(
        <ActionFacts
            facts={{
                ...base,
                stage: "done",
                reviewChoice: {
                    ...base.reviewChoice,
                    rolls: [
                        {
                            dice: "2D6",
                            faces: [1, 1],
                            total: 2,
                            description: "Natural 2 takes priority.",
                        },
                        {
                            dice: "D6",
                            faces: [3],
                            total: 3,
                            description: "Strength 4",
                        },
                        {
                            dice: "D6",
                            faces: [5],
                            total: 5,
                            description: "Wounds 3",
                        },
                    ],
                },
            }}
            modelName="Rune"
            frozen={false}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getByText("Natural 2 takes priority.")).toBeTruthy();
    expect(
        screen.getByRole("img", { name: "A die showing 3" }).closest("tr")
            ?.textContent,
    ).toContain("Strength 4");
    expect(
        screen.getByRole("img", { name: "A die showing 5" }).closest("tr")
            ?.textContent,
    ).toContain("Wounds 3");
});
