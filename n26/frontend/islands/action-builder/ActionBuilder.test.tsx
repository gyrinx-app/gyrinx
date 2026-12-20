import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { ActionBuilder, type ActionBuilderProps } from "./ActionBuilder";

const props: ActionBuilderProps = {
    draft: "",
    counters: [{ value: "xp", label: "XP" }],
    rankTables: [{ value: "ranks", label: "Standard ranks", counter: "xp" }],
    slotTypes: [{ value: "tier", label: "Augmentation" }],
    slots: [{ value: "slot", label: "Advancement" }],
    outcomes: [],
};

describe("action builder", () => {
    it("keeps allowances with their outcomes and restores a saved mixed-use action", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                outcomes={[
                    {
                        value: "drill",
                        label: "Practice",
                        detail: "Gain XP",
                        choosesFighter: true,
                    },
                    {
                        value: "salvage",
                        label: "Salvage",
                        detail: "Earn credits",
                    },
                ]}
                draft={JSON.stringify({
                    name: "Yard watch",
                    timing: "post_cycle",
                    requiresEndedCycle: true,
                    useMode: "free",
                    allowRepeatInCycle: true,
                    cycleFighterLimit: "1",
                    warnSelectedFighterAction: true,
                    outcomes: [{ existing: "drill" }, { existing: "salvage" }],
                })}
            />,
        );
        const step = (name: string) =>
            user.click(screen.getByRole("button", { name }));
        await step("3. Usage");
        expect(document.activeElement).toBe(
            screen.getByRole("heading", { name: "Usage" }).parentElement,
        );
        expect(
            (
                screen.getByLabelText(
                    "May repeat this action",
                ) as HTMLInputElement
            ).checked,
        ).toBe(true);
        expect(
            (
                screen.getByLabelText(
                    "Selected fighter gives up their action",
                ) as HTMLInputElement
            ).checked,
        ).toBe(true);
        await user.selectOptions(
            screen.getByLabelText("Cycle allowance for Salvage"),
            "additional",
        );
        await step("2. Outcomes");
        await user.click(
            screen.getAllByRole("button", { name: "Move outcome up" })[1],
        );
        await step("3. Usage");
        expect(
            (
                screen.getByLabelText(
                    "Cycle allowance for Salvage",
                ) as HTMLSelectElement
            ).value,
        ).toBe("additional");
        await step("4. Review");
        expect(screen.getByText("1 fighter per cycle")).toBeTruthy();
        expect(screen.getByText("May repeat this action")).toBeTruthy();
        expect(screen.getByText("Gives up their action")).toBeTruthy();
        const saved = JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        );
        expect(saved.allowRepeatInCycle).toBe(true);
        expect(saved.outcomes[0]).toMatchObject({
            existing: "salvage",
            additionalUse: true,
        });
        expect(saved.outcomes[1]).toMatchObject({
            existing: "drill",
            additionalUse: false,
        });

        await step("3. Usage");
        await user.selectOptions(
            screen.getByLabelText("Cycle allowance for Practice"),
            "additional",
        );
        expect(screen.queryByLabelText("May repeat this action")).toBeNull();
        await step("4. Review");
        expect(
            JSON.parse(
                container.querySelector<HTMLInputElement>(
                    'input[name="draft"]',
                )!.value,
            ).allowRepeatInCycle,
        ).toBe(false);
    });

    it("clears hidden cycle rules but keeps repeat use available on fighter edit", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Yard watch",
                    requiresEndedCycle: true,
                    useMode: "free",
                    cycleFighterLimit: "2",
                    warnSelectedFighterAction: true,
                    outcomes: [
                        {
                            name: "Practice",
                            operation: "model_check",
                            eligibilityCounter: "xp",
                        },
                        {
                            name: "Salvage",
                            operation: "record_action",
                            additionalUse: true,
                        },
                    ],
                })}
            />,
        );
        const step = (name: string) =>
            user.click(screen.getByRole("button", { name }));
        const saved = () =>
            JSON.parse(
                container.querySelector<HTMLInputElement>(
                    'input[name="draft"]',
                )!.value,
            );
        await step("3. Usage");
        await user.click(screen.getByLabelText("May repeat this action"));
        await step("1. Action");
        await user.click(
            screen.getByRole("radio", { name: /Fighter edit page/ }),
        );
        await step("3. Usage");
        expect(
            screen.queryByLabelText("Fighters per gang per cycle"),
        ).toBeNull();
        expect(
            screen.queryByLabelText("Selected fighter gives up their action"),
        ).toBeNull();
        expect(
            screen.queryByLabelText("Cycle allowance for Salvage"),
        ).toBeNull();
        await step("4. Review");
        expect(saved()).toMatchObject({
            allowRepeatInCycle: true,
            cycleFighterLimit: "",
            warnSelectedFighterAction: false,
            outcomes: [{ eligibilityCounter: "" }, { additionalUse: false }],
        });
        await step("3. Usage");
        await user.click(
            screen.getByRole("radio", { name: /Earn a use from battle XP/ }),
        );
        expect(screen.queryByLabelText("May repeat this action")).toBeNull();
        await step("4. Review");
        expect(saved().allowRepeatInCycle).toBe(false);
    });

    it("keeps the author's guidance when reviewing a record-only outcome", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Stand watch",
                    useMode: "free",
                    outcomes: [{ name: "Keep watch", operation: "changes" }],
                })}
            />,
        );
        await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
        await user.selectOptions(
            screen.getByRole("combobox", { name: "Outcome 1 operation" }),
            "record_action",
        );
        await user.type(
            screen.getByLabelText("Player guidance"),
            "Check the watch roster.",
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(screen.getByText("Check the watch roster.")).toBeTruthy();
        const draft = JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        );
        expect(draft.outcomes[0]).toMatchObject({
            operation: "record_action",
            guidance: "Check the watch roster.",
        });
    });

    it("retains separate pass and failure results and eligibility when revisiting an outcome", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                profiles={[{ value: "maiden", label: "Death-Maiden" }]}
                statuses={[
                    { value: "active", label: "Active" },
                    { value: "dead", label: "Dead" },
                ]}
                injuryResults={[
                    { value: "critical", label: "Critical Injury" },
                ]}
                postCycleActions={[
                    { value: "escort", label: "Medical Escort" },
                ]}
                draft={JSON.stringify({
                    name: "Death Rites",
                    requiresEndedCycle: true,
                    useMode: "free",
                    outcomes: [{ name: "Convert", operation: "model_check" }],
                })}
            />,
        );
        const step = (name: string) =>
            user.click(screen.getByRole("button", { name }));
        await step("2. Outcomes");
        await user.selectOptions(
            screen.getByLabelText("Check results"),
            "fighter",
        );
        await user.selectOptions(
            screen.getByLabelText("Exclude these profiles"),
            "maiden",
        );
        await user.selectOptions(
            screen.getByLabelText(/Injury results that allow/),
            "critical",
        );
        await user.selectOptions(
            screen.getByLabelText("Warn about other actions on this fighter"),
            "escort",
        );
        const pass = within(screen.getByRole("group", { name: "On a pass" }));
        const fail = within(
            screen.getByRole("group", { name: "On a failure" }),
        );
        await user.selectOptions(
            pass.getByLabelText("Convert to profile"),
            "maiden",
        );
        await user.selectOptions(pass.getByLabelText("Set status"), "active");
        await user.selectOptions(fail.getByLabelText("Set status"), "dead");
        await user.click(
            fail.getByLabelText("Move equipment to the gang stash"),
        );
        await step("3. Usage");
        await user.click(
            screen.getByLabelText("Selected fighter gives up their action"),
        );
        await step("4. Review");
        await step("2. Outcomes");
        expect(
            (
                within(
                    screen.getByRole("group", { name: "On a failure" }),
                ).getByLabelText("Set status") as HTMLSelectElement
            ).value,
        ).toBe("dead");
        await step("4. Review");
        const saved = JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        );
        expect(saved.warnSelectedFighterAction).toBe(true);
        expect(saved.outcomes[0]).toMatchObject({
            checkMode: "fighter",
            excludedProfiles: ["maiden"],
            cycleInjuries: ["critical"],
            conflictingActions: ["escort"],
            onPass: { profile: "maiden", status: "active" },
            onFail: { status: "dead", stashEquipment: true },
        });
    });
    it("offers one rule for reused fighter outcomes and clears the submitted rule when none select a fighter", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                outcomes={[
                    {
                        value: "check",
                        label: "Read fortunes",
                        detail: "Check a fighter",
                        choosesFighter: true,
                    },
                    {
                        value: "credits",
                        label: "Collect income",
                        detail: "Receive credits",
                        choosesFighter: false,
                    },
                ]}
                draft={JSON.stringify({
                    name: "Consult",
                    requiresEndedCycle: true,
                    useMode: "free",
                    outcomes: [{ existing: "check" }],
                })}
            />,
        );
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.click(
            screen.getByLabelText("Selected fighter gives up their action"),
        );
        await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
        await user.selectOptions(
            screen.getByLabelText("Existing outcome"),
            "credits",
        );
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        expect(
            screen.queryByLabelText("Selected fighter gives up their action"),
        ).toBeNull();
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        const saved = JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        );
        expect(saved.warnSelectedFighterAction).toBe(false);
    });

    it("saves fighter details in display order and permits an empty list", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Read fortunes",
                    useMode: "free",
                    outcomes: [
                        {
                            name: "Read",
                            operation: "model_check",
                            fighterDetails: ["condition"],
                        },
                    ],
                })}
            />,
        );
        const step = (name: string) =>
            user.click(screen.getByRole("button", { name }));
        const saved = () =>
            JSON.parse(
                container.querySelector<HTMLInputElement>(
                    'input[name="draft"]',
                )!.value,
            ).outcomes[0].fighterDetails;
        await step("2. Outcomes");
        await step("Add detail");
        await user.selectOptions(
            screen.getByLabelText("Counter", { exact: true }),
            "xp",
        );
        await step("Move detail 2 up");
        await step("4. Review");
        expect(saved()).toEqual(["xp", "condition"]);
        await step("2. Outcomes");
        await step("Remove detail 1");
        await step("Remove detail 1");
        await step("4. Review");
        expect(saved()).toEqual([]);
    });

    it("keeps the price of a paid action when moving it into the sequence", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Dock Shift",
                    useMode: "paid",
                    prices: [
                        { resource: "credits", payer: "gang", amount: "5" },
                    ],
                })}
            />,
        );
        await user.click(
            screen.getByRole("radio", { name: /Post-cycle sequence/ }),
        );
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.type(
            screen.getByLabelText("Fighters per gang per cycle"),
            "2",
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        const draft = JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        );
        expect(draft.requiresEndedCycle).toBe(true);
        expect(draft.cycleFighterLimit).toBe("2");
        expect(draft.useMode).toBe("paid");
        expect(draft.prices[0].amount).toBe("5");
    });

    it("saves a battle XP threshold and requires a positive whole number", async () => {
        const user = userEvent.setup();
        const { container } = render(<ActionBuilder {...props} />);
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.click(
            screen.getByRole("radio", { name: /Earn a use from battle XP/ }),
        );
        const threshold = screen.getByRole("spinbutton", {
            name: "Minimum XP in one battle",
        });
        expect((threshold as HTMLInputElement).value).toBe("5");
        await user.clear(threshold);
        await user.type(threshold, "0");
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(
            screen.getByText("Enter a battle XP threshold of at least 1."),
        ).toBeTruthy();
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.clear(
            screen.getByRole("spinbutton", {
                name: "Minimum XP in one battle",
            }),
        );
        await user.type(
            screen.getByRole("spinbutton", {
                name: "Minimum XP in one battle",
            }),
            "6",
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        const draft = JSON.parse(
            (container.querySelector('input[name="draft"]') as HTMLInputElement)
                .value,
        );
        expect(draft.useMode).toBe("battle");
        expect(draft.minimumXp).toBe("6");
        expect(draft.timing).toBe("post_cycle");
    });

    it("normalises malformed returned drafts instead of crashing", async () => {
        const user = userEvent.setup();
        render(
            <ActionBuilder
                {...props}
                draft='{"name":null,"prices":null,"outcomes":[null,{"name":null,"changes":null}]}'
            />,
        );
        expect(
            (
                screen.getByRole("textbox", {
                    name: "Action name",
                }) as HTMLInputElement
            ).value,
        ).toBe("");
        await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
        expect(
            screen.getByRole("textbox", { name: "Outcome 1 name" }),
        ).toBeTruthy();
    });

    it("blocks an unnamed action and an incomplete review", async () => {
        const user = userEvent.setup();
        render(<ActionBuilder {...props} />);
        await user.click(screen.getByRole("button", { name: "Continue →" }));
        expect(screen.getByRole("alert").textContent).toContain(
            "Name the action",
        );
        await user.type(
            screen.getByRole("textbox", { name: "Action name" }),
            "Suit Evolution",
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(
            (
                screen.getByRole("button", {
                    name: "Create action",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        expect(screen.getByText("Add at least one outcome.")).toBeTruthy();
    });

    it("reorders outcomes and serialises the completed draft", async () => {
        const user = userEvent.setup();
        const { container } = render(<ActionBuilder {...props} />);
        await user.type(
            screen.getByRole("textbox", { name: "Action name" }),
            "Suit Evolution",
        );
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.click(screen.getByRole("radio", { name: /No use price/ }));
        await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
        await user.click(
            screen.getByRole("button", { name: "+ Create outcome" }),
        );
        await user.click(
            screen.getByRole("button", { name: "+ Create outcome" }),
        );
        await user.type(
            screen.getByRole("textbox", { name: "Outcome 1 name" }),
            "First tier",
        );
        await user.type(
            screen.getByRole("textbox", { name: "Outcome 2 name" }),
            "Second tier",
        );
        await user.selectOptions(
            screen.getByRole("combobox", { name: "Outcome 1 tier slot type" }),
            "tier",
        );
        await user.selectOptions(
            screen.getByRole("combobox", { name: "Outcome 2 tier slot type" }),
            "tier",
        );
        await user.click(
            screen.getAllByRole("button", { name: "Move outcome down" })[0],
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(
            (
                screen.getByRole("button", {
                    name: "Create action",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(false);
        const draft = JSON.parse(
            (container.querySelector('input[name="draft"]') as HTMLInputElement)
                .value,
        );
        expect(
            draft.outcomes.map((outcome: { name: string }) => outcome.name),
        ).toEqual(["Second tier", "First tier"]);
        expect(draft.useMode).toBe("free");
    });

    it("blocks incomplete counter and picks changes on review", async () => {
        const user = userEvent.setup();
        render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Repair",
                    useMode: "free",
                    outcomes: [
                        {
                            name: "Clear effects",
                            operation: "changes",
                            changes: [
                                { kind: "counter", counter: "", amount: "" },
                                { kind: "picks", slotType: "" },
                            ],
                        },
                    ],
                })}
            />,
        );
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(
            (
                screen.getByRole("button", {
                    name: "Create action",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        expect(
            screen.getByText(
                "Set the counter and amount for change 1 in outcome 1.",
            ),
        ).toBeTruthy();
        expect(
            screen.getByText("Choose a slot type for change 2 in outcome 1."),
        ).toBeTruthy();
    });

    it("prevents form submission until a valid review step", async () => {
        const user = userEvent.setup();
        const { container } = render(
            <form>
                <ActionBuilder
                    {...props}
                    draft={JSON.stringify({
                        name: "Repair",
                        useMode: "free",
                        outcomes: [
                            {
                                name: "Advance rig",
                                operation: "augment",
                                slotType: "tier",
                            },
                        ],
                    })}
                />
            </form>,
        );
        const form = container.querySelector("form")!;
        const submit = () =>
            form.dispatchEvent(
                new Event("submit", { bubbles: true, cancelable: true }),
            );
        expect(submit()).toBe(false);
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(submit()).toBe(true);
    });

    it("blocks a rank allowance when timing changes back to recruitment", async () => {
        const user = userEvent.setup();
        render(
            <ActionBuilder
                {...props}
                draft={JSON.stringify({
                    name: "Advancement",
                    outcomes: [
                        {
                            name: "Advance fighter",
                            operation: "advancement",
                            slot: "slot",
                        },
                    ],
                })}
            />,
        );
        await user.click(screen.getByRole("button", { name: "3. Usage" }));
        await user.click(
            screen.getByRole("radio", { name: /Earn uses from a rank table/ }),
        );
        await user.selectOptions(
            screen.getByRole("combobox", { name: "Rank table" }),
            "ranks",
        );
        await user.click(screen.getByRole("button", { name: "1. Action" }));
        await user.click(screen.getByRole("radio", { name: /At recruitment/ }));
        await user.click(screen.getByRole("button", { name: "4. Review" }));
        expect(
            (
                screen.getByRole("button", {
                    name: "Create action",
                }) as HTMLButtonElement
            ).disabled,
        ).toBe(true);
        expect(
            screen.getByText(
                "Rank and battle XP uses need after-cycle timing.",
            ),
        ).toBeTruthy();
    });
});

it("retains shared conditions and independent reward dice after review", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <ActionBuilder
            {...props}
            postCycleActions={[{ value: "scout", label: "Scout" }]}
            resultVerdicts={[{ value: "failure", label: "Failure" }]}
            gangPicklists={[{ value: "routes", label: "Routes" }]}
            gangPicks={[{ value: "road", label: "Road crew" }]}
            profiles={[{ value: "recruit", label: "Recruit" }]}
            stats={[{ value: "strength", label: "Strength" }]}
            draft={JSON.stringify({
                name: "Scavenge",
                useMode: "free",
                outcomes: [{ name: "Salvage", operation: "changes" }],
            })}
        />,
    );
    await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Outcome 1 operation" }),
        "roll_for_result",
    );
    await user.click(screen.getByText("Add result"));
    await user.type(screen.getByLabelText("Result 1"), "Empty");
    await user.selectOptions(
        screen.getByLabelText("Result 1 label"),
        "failure",
    );
    await user.selectOptions(screen.getByLabelText("Gang choice"), "routes");
    await user.selectOptions(
        screen.getByLabelText("Match the gang’s slot"),
        "tier",
    );
    await user.selectOptions(
        screen.getByLabelText("Match when the gang has"),
        "road",
    );
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Previous action" }),
        "scout",
    );
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Previous participant" }),
        "recruit",
    );
    await user.click(screen.getByText("Add characteristic"));
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Characteristic 1" }),
        "strength",
    );
    for (let i = 1; i <= 6; i++)
        await user.type(screen.getByLabelText("On " + i), String(i));
    await user.click(screen.getByText("Add another condition"));
    await user.type(screen.getAllByLabelText("Roll total")[1]!, "1");
    await user.click(screen.getByText("Add result"));
    await user.type(screen.getByLabelText("Result 2"), "Scrap");
    await user.click(screen.getAllByText("Add change")[1]!);
    await user.selectOptions(screen.getByLabelText("Reward dice"), "d6");
    await user.click(screen.getByRole("button", { name: "4. Review" }));
    const draft = container.querySelector<HTMLInputElement>(
        'input[name="draft"]',
    )!.value;
    const table = JSON.parse(draft).outcomes[0].table;
    expect(table.matchSlot).toBe("tier");
    expect(table.matchWhen).toBe("road");
    const results = table.results;
    expect(results[0].verdict).toBe("failure");
    expect(screen.getByText(/Empty \(Failure\)/)).toBeTruthy();
    expect(results[0].bands).toHaveLength(2);
    expect(results[0].replacement).toBe("recruit");
    expect(results[0].statRolls).toEqual([
        { stat: "strength", values: ["1", "2", "3", "4", "5", "6"] },
    ]);
    expect(results[1].changes[0].dice).toBe("d6");
});

it("retains the source, type and threshold for an extra boon", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <ActionBuilder
            {...props}
            boonTypes={[{ value: "routes", label: "Routes" }]}
            boonSources={[{ value: "opponent", label: "Draw from a rival" }]}
            draft={JSON.stringify({
                name: "Crossing",
                timing: "post_cycle",
                requiresEndedCycle: true,
                useMode: "free",
                outcomes: [{ name: "Bridge", operation: "changes" }],
            })}
        />,
    );
    await user.click(screen.getByRole("button", { name: "2. Outcomes" }));
    await user.selectOptions(
        screen.getByRole("combobox", { name: "Outcome 1 operation" }),
        "collect_boon",
    );
    await user.selectOptions(screen.getByLabelText("Asset type"), "routes");
    await user.selectOptions(
        screen.getByLabelText("Source"),
        "Draw from a rival",
    );
    await user.selectOptions(screen.getByLabelText("Roll to collect"), "d6");
    await user.type(screen.getByLabelText("Minimum roll"), "4");
    await user.click(screen.getByRole("button", { name: "4. Review" }));
    expect(screen.getByText(/Draw from an opponent: Routes on 4/)).toBeTruthy();
    expect(
        JSON.parse(
            container.querySelector<HTMLInputElement>('input[name="draft"]')!
                .value,
        ).outcomes[0],
    ).toMatchObject({
        boonType: "routes",
        boonSource: "opponent",
        boonDice: "d6",
        threshold: "4",
    });
});
