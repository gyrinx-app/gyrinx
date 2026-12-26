import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { card } from "../test/modelCard";
import { ModelPreview, type ModelPreviewProps } from "./ModelPreview";

const stat = {
    shortName: "T",
    fullName: "Toughness",
    value: "4",
    highlighted: false,
    firstOfGroup: false,
    explanation: "T changed by Armour. Cannot get any better.",
};
const line = { text: "Mesh armour", explanation: "From Harness", choices: [] };
const sample: ModelPreviewProps = {
    name: "Agent <One>",
    rating: 125,
    profileName: "Gang leader",
    ownerLine: "",
    typeLine: "Fighter (Leader)",
    xp: 0,
    xpTarget: "–",
    typeSpan: 1,
    statGroups: [[stat]],
    details: [
        {
            label: "Skills",
            parts: [
                { kind: "names", lines: [] },
                { kind: "choice", chosen: null, prompt: "Choose skills" },
            ],
        },
        { label: "Tally", parts: [{ kind: "counter", value: 0 }] },
        { label: "Gear", parts: [{ kind: "gear", lines: [line] }] },
        {
            label: "Allegiance",
            parts: [
                { kind: "choice", chosen: "Alpha", prompt: "Add" },
                { kind: "choice", chosen: null, prompt: "Choose" },
            ],
        },
    ],
    weaponColumns: [{ ...stat, explanation: "" }],
    weapons: [
        {
            name: "Launcher* (Fang)",
            stats: [],
            traits: [],
            profiles: [
                {
                    name: "Focused",
                    stats: [{ ...stat, value: "6", explanation: "" }],
                    traits: [
                        { text: "Accurate", explanation: "", choices: [] },
                    ],
                },
            ],
            accessories: [{ text: "Sight", explanation: "", choices: [] }],
            choices: [{ label: "Channel", values: ["Blue", "—"] }],
        },
    ],
};

describe("model preview", () => {
    it("shows a numeric zero XP target", () => {
        render(<ModelPreview {...sample} xp={3} xpTarget={0} />);
        const stats = screen.getByRole("table", { name: "Characteristics" });
        const xp = within(stats).getByText("3").closest("td")!;
        expect(within(xp).getByText("0")).toBeTruthy();
        expect(xp.textContent).toContain("/");
    });

    it("keeps both XP controls on one baseline with separate keyboard help", async () => {
        const user = userEvent.setup();
        render(<ModelPreview {...sample} xp={123} xpTarget={199} />);
        const stats = screen.getByRole("table", { name: "Characteristics" });
        const current = within(stats).getByRole("button", { name: "123" });
        const target = within(stats).getByRole("button", { name: "199" });
        const pair = current.closest(".inline-flex.items-baseline");
        expect(pair?.contains(target)).toBe(true);

        current.focus();
        expect((await screen.findByRole("tooltip")).textContent).toBe(
            "Current",
        );
        await user.tab();
        expect(document.activeElement).toBe(target);
        expect(screen.getByRole("tooltip").textContent).toBe("Target");
        await user.keyboard("{Escape}");
        expect(screen.queryByRole("tooltip")).toBeNull();
        expect(document.activeElement).toBe(target);
    });

    it("omits the separator and target when there is no XP target", () => {
        render(<ModelPreview {...sample} xp={0} xpTarget="" />);
        const stats = screen.getByRole("table", { name: "Characteristics" });
        const xp = within(stats).getByText("0").closest("td")!;
        expect(xp.textContent).toBe("0");
        expect(within(xp).queryByRole("button")).toBeNull();
    });

    it("separates skills but omits the comma before a final choice button", () => {
        const skills = card.details.find((row) => row.label === "Skills")!;
        const lines = ["Backstab", "Inspiring"].map((text) => ({
            ...line,
            text,
        }));
        render(
            <ModelPreview
                {...sample}
                details={[
                    {
                        ...skills,
                        parts: [{ kind: "names", lines }, ...skills.parts],
                    },
                ]}
            />,
        );
        const row = screen
            .getByRole("link", { name: "Choose skills" })
            .closest("dd")!;
        expect(row.textContent?.match(/,/g)).toHaveLength(1);
        expect(screen.getByText("Inspiring").textContent).toBe("Inspiring");
    });

    it.each(["", "Granted by a rank"])(
        "keeps a comma with the last skill before a plain text prompt (provenance: %s)",
        async (explanation) => {
            const lines = [
                { ...line, text: "Overseer" },
                { ...line, text: "Spring Up", explanation },
            ];
            const details: ModelPreviewProps["details"] = [
                {
                    label: "Skills",
                    parts: [
                        { kind: "names", lines },
                        {
                            kind: "choice",
                            chosen: null,
                            prompt: "Choose primary skill",
                        },
                    ],
                },
            ];
            render(<ModelPreview {...sample} details={details} />);
            const skill = screen.getByText("Spring Up");
            expect(skill.textContent).toBe("Spring Up,");
            if (explanation) {
                const user = userEvent.setup();
                const button = screen.getByRole("button", {
                    name: "Spring Up",
                });
                button.focus();
                expect((await screen.findByRole("tooltip")).textContent).toBe(
                    explanation,
                );
                await user.keyboard("{Escape}");
                expect(document.activeElement).toBe(button);
            }
            expect(screen.getByText("Choose primary skill")).toBeTruthy();
        },
    );

    it("keeps several gear names in one shrinking child of the flex box", () => {
        const details = sample.details.map((row) =>
            row.label === "Gear"
                ? {
                      ...row,
                      parts: [
                          {
                              kind: "gear" as const,
                              lines: [
                                  line,
                                  {
                                      text: "Archaic displacer",
                                      explanation: "",
                                      choices: [],
                                  },
                              ],
                          },
                      ],
                  }
                : row,
        );
        render(<ModelPreview {...sample} details={details} />);
        const mesh = screen.getByText(/Mesh armour/);
        const displacer = screen.getByText("Archaic displacer");
        const shrink = mesh.closest(".min-w-0");
        expect(shrink).toBe(displacer.closest(".min-w-0"));
        expect(shrink?.parentElement?.className).toContain("inline-flex");
        expect(shrink?.parentElement?.className).toContain("items-baseline");
        expect(shrink?.parentElement?.contains(mesh)).toBe(true);
        expect(shrink?.parentElement?.contains(displacer)).toBe(true);
    });

    it("preserves formatted stats, weapons, choices and zero values", () => {
        render(<ModelPreview {...sample} />);
        const stats = screen.getByRole("table", { name: "Characteristics" });
        expect(
            within(stats).getByRole("columnheader", { name: "T" }).title,
        ).toBe("Toughness");
        expect(within(stats).getByText("Fighter (Leader)")).toBeTruthy();
        expect(screen.getByText("Choose skills")).toBeTruthy();
        expect(screen.getByText("Alpha").parentElement?.textContent).toBe(
            "Alpha Add",
        );
        expect(screen.getByText("Tally").nextElementSibling?.textContent).toBe(
            "0",
        );
        const weapons = screen.getByRole("table", { name: "Weapons" });
        expect(
            within(weapons)
                .getByText("Launcher* (Fang)")
                .closest("td")
                ?.getAttribute("colspan"),
        ).toBe("99");
        expect(within(weapons).getByText("Focused")).toBeTruthy();
        expect(within(weapons).getByText("6")).toBeTruthy();
        expect(within(weapons).getByText("Accurate")).toBeTruthy();
        expect(within(weapons).getByText("Sight")).toBeTruthy();
        expect(
            within(weapons).getByText("Channel:").closest("li")?.textContent,
        ).toBe("Channel: Blue, —");
    });

    it("makes modifier and provenance explanations available from the keyboard", async () => {
        const user = userEvent.setup();
        render(<ModelPreview {...sample} />);
        const trigger = screen.getByRole("button", {
            name: "4",
        });
        trigger.focus();
        await user.keyboard("{Enter}");
        const panel = screen.getByRole("tooltip");
        expect(within(panel).getByText(stat.explanation)).toBeTruthy();
        await user.keyboard("{Escape}");
        expect(document.activeElement).toBe(trigger);
        await user.click(screen.getByRole("button", { name: "Mesh armour" }));
        expect(screen.getByRole("tooltip").textContent).toBe("From Harness");
    });

    it("renders all supplied content as text and exposes no editing controls", () => {
        const text = '<img src=x onerror="window.bad=true">';
        const { container } = render(
            <ModelPreview
                {...sample}
                name={text}
                weapons={[]}
                details={[
                    {
                        label: "Rules",
                        parts: [{ kind: "names", lines: [{ ...line, text }] }],
                    },
                ]}
            />,
        );
        expect(screen.getAllByText(text)).toHaveLength(2);
        expect(container.querySelector("img, script, input, form")).toBeNull();
        expect(screen.queryByRole("table", { name: "Weapons" })).toBeNull();
        expect(
            screen.queryByRole("button", { name: /Save|Hire|Change/ }),
        ).toBeNull();
    });
});
