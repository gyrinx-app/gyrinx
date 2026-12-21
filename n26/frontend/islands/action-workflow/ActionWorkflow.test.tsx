import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, test, vi } from "vitest";
import {
    ActionWorkflow,
    type ActionWorkflowProps,
} from "../../action-workflow/ActionWorkflow";

const props: ActionWorkflowProps = {
    title: "Advancement",
    modelName: "Mara",
    gangName: "Test gang",
    gangHref: "/gang/",
    modelHref: "/model/",
    facts: {
        stage: "roll",
        submit_label: "Continue",
        submit_variant: "primary",
        outcome: "Gain advancement",
        steps: [{ label: "Roll", current: true }],
        prices: [],
        payments: [],
        receipt: [],
        outcomes: [],
        items: [],
        advancements: [],
        skillGroups: [],
        attempts: [],
        reviewChoice: null,
        changes: [],
        skillRoll: null,
        roll: {
            dice: "2D6",
            minimum: 2,
            maximum: 12,
            totalLabel: "Your 2D6 total",
            totalHelp: "Enter their total.",
            mode: "roll",
            rolled: "",
            modeErrors: [],
            rolledErrors: [],
            previousRoll: null,
            choices: null,
        },
    },
    values: {
        draft_key: "draft:record:roll",
        gang_id: "gang",
        command_key: "command-one",
        revision: "1",
        target_kind: "flow",
        target_id: "record",
        target_step: "roll",
        target_allowance: "",
        target_allowance_present: "0",
        target_pick_present: "0",
        target_pick: "",
        submitted_summary: "",
        request_key: "roll-one",
        previous_roll: "",
        roll_mode: "roll",
        rolled: "",
        skill_set_id: "",
    },
    errors: {},
    initialConflict: false,
    fields: ["request_key", "roll_mode", "rolled", "previous_roll"],
    hiddenFields: ["request_key", "previous_roll"],
    action: "/flow/roll/",
    commandHref: "/command/",
    displayHref: "/display/",
    csrfToken: "fresh",
    recoveryKey: "actor:gang:model",
    draftKey: "draft:record:roll",
    draftScope: "draft:",
    recoveryHref: "/flow/roll/?recover=1&gang_id=gang",
    signInHref: "/login/?next=flow",
};
const saved = {
    action: "Advancement",
    record: "record",
    revision: 2,
    state: "started",
    outcome: "Gain advancement",
    selection: "Dodge",
    rolls: [{ roll: 11, dice: "2d6" }],
    attempts: [{ result_name: "Dodge" }],
};
const json = (data: unknown, status = 200) => ({
    status,
    headers: new Headers({ "content-type": "application/json" }),
    json: async () => data,
});
afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    sessionStorage.clear();
    window.history.replaceState(null, "", "/");
});

test("the completed tactic links to the awarded card", () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "done",
                tactics_href: "/gang/tactics/?card=held",
                done_href: "/cycle/",
                submit_label: undefined,
            }}
        />,
    );
    const receipt = screen
        .getByRole("heading", { name: "Completed" })
        .closest("section");
    const link = screen.getByRole("link", { name: "View gang tactics" });
    expect(receipt?.contains(link)).toBe(true);
    expect(link.getAttribute("href")).toBe("/gang/tactics/?card=held");
});

test("the completed receipt takes the player to their open gang visit", () => {
    const onNavigate = vi.fn();
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "done",
                done_href: "/sequence/",
                visit_href: "/gang/visit/",
                submit_label: undefined,
            }}
            onNavigate={onNavigate}
        />,
    );
    const receipt = screen
        .getByRole("heading", { name: "Completed" })
        .closest("section");
    const visit = screen.getByRole("link", { name: "View gang visit" });
    expect(receipt?.contains(visit)).toBe(true);
    expect(receipt?.contains(screen.getByRole("link", { name: "Done" }))).toBe(
        false,
    );
    fireEvent.click(visit);
    expect(onNavigate).toHaveBeenCalledWith("/gang/visit/");
});

test("a post-cycle rule warning leaves the action available to confirm", () => {
    render(
        <ActionWorkflow
            {...props}
            title="Train"
            facts={{
                ...props.facts,
                stage: "review",
                submit_label: "Continue anyway",
                post_cycle_warning:
                    "Mara has already taken a post-cycle action in Cycle 2.",
                changes: [
                    {
                        kind: "counter",
                        name: "XP",
                        before: 3,
                        after: 5,
                        removed_count: 0,
                        slot_type: "",
                    },
                ],
            }}
            onNavigate={vi.fn()}
        />,
    );
    expect(
        screen.getByText(
            "Mara has already taken a post-cycle action in Cycle 2.",
        ),
    ).toBeTruthy();
    expect(screen.getByText("XP")).toBeTruthy();
    expect(screen.getByText("3 → 5")).toBeTruthy();
    expect(
        (
            screen.getByRole("button", {
                name: "Continue anyway",
            }) as HTMLButtonElement
        ).disabled,
    ).toBe(false);
});

test("the default rolled radio is selected and the disabled entered total is omitted", async () => {
    const navigate = vi.fn();
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ saved: true, facts: saved, nextUrl: "/choose/" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<ActionWorkflow {...props} onNavigate={navigate} />);
    expect(
        (
            screen.getByRole("radio", {
                name: "Roll in Gyrinx",
            }) as HTMLInputElement
        ).checked,
    ).toBe(true);
    expect((screen.getByRole("spinbutton") as HTMLInputElement).disabled).toBe(
        true,
    );
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("roll_mode")).toBe("roll");
    expect(body.has("rolled")).toBe(false);
    expect(body.get("command_key")).toBe("command-one");
    expect(navigate).toHaveBeenCalledWith("/choose/");
    expect(document.querySelector("form form")).toBeNull();
});

test("a skipped step explains why when opened from the progress indicator", async () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                steps: [
                    { label: "Roll", complete: true },
                    {
                        label: "Skill or power",
                        skipped: true,
                        skip_reason:
                            "This result does not grant a skill or power.",
                    },
                    { label: "Review", current: true },
                ],
            }}
        />,
    );
    const trigger = screen.getByRole("button", {
        name: "Skill or power: not required",
    });
    expect(trigger.querySelector(".line-through")).toBeTruthy();
    trigger.focus();
    await userEvent.keyboard("{Enter}");
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(screen.getByText("Not required", { exact: true })).toBeTruthy();
    expect(
        screen.getByText("This result does not grant a skill or power."),
    ).toBeTruthy();
    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
});

test("the advancement roll result shows the recorded total without individual dice", () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "advancement",
                roll_value: 7,
                roll_explanation: "Choose any result at or below your roll.",
            }}
        />,
    );
    expect(screen.getByText("Rolled 7")).toBeTruthy();
    expect(screen.getByText("on 2D6")).toBeTruthy();
    expect(screen.getByText("7").getAttribute("aria-hidden")).toBe("true");
    expect(
        screen.getByText("Choose any result at or below your roll."),
    ).toBeTruthy();
    expect(screen.queryByRole("img", { name: /A die showing/ })).toBeNull();
    expect(screen.queryByRole("button", { name: "Roll again" })).toBeNull();
});

test("a post-cycle draft cancels without submitting choices and retries only that cancellation", async () => {
    const navigate = vi.fn();
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(
            json({
                saved: true,
                facts: { ...saved, state: "cancelled" },
                nextUrl: "/cycle/",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const draft = {
        ...props,
        title: "Field work",
        postCycleHref: "/cycle/",
        facts: { ...props.facts, cancel_href: "/cancel/" },
        onNavigate: navigate,
    };
    const view = render(<ActionWorkflow {...draft} />);
    const cancel = screen.getByRole("button", { name: "Cancel" });
    expect(cancel.getAttribute("type")).toBe("button");
    await userEvent.click(cancel);
    expect(screen.getByText("Cancel Field work for Mara")).toBeTruthy();
    const command = new URLSearchParams(fetch.mock.calls[0][1].body);
    expect(command.get("target_step")).toBe("cancel");
    expect(command.get("target_id")).toBe("record");
    expect(command.get("revision")).toBe("1");
    expect(command.has("roll_mode")).toBe(false);
    view.unmount();
    render(<ActionWorkflow {...draft} />);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    expect(new URLSearchParams(fetch.mock.calls[1][1].body).toString()).toBe(
        command.toString(),
    );
    expect(navigate).toHaveBeenCalledWith("/cycle/");
});

test("lost responses retain readable entered rolls immediately and exact retry values", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(
            json({ saved: true, facts: saved, nextUrl: "/choose/" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<ActionWorkflow {...props} onNavigate={vi.fn()} />);
    await userEvent.click(
        screen.getByRole("radio", { name: "Record my roll" }),
    );
    expect(
        screen
            .getByRole("radio", { name: "Record my roll" })
            .closest("label")
            ?.parentElement?.contains(screen.getByRole("spinbutton")),
    ).toBe(true);
    expect((screen.getByRole("spinbutton") as HTMLInputElement).disabled).toBe(
        false,
    );
    await userEvent.type(screen.getByRole("spinbutton"), "10");
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(
        screen.getByRole("heading", { name: "Save unconfirmed" }),
    ).toBeTruthy();
    expect(screen.getByText("Record 10 on 2D6")).toBeTruthy();
    expect(screen.queryByRole("spinbutton")).toBeNull();
    const stored = new URLSearchParams(
        sessionStorage.getItem(props.recoveryKey)!,
    );
    expect(stored.get("rolled")).toBe("10");
    expect(stored.has("csrfmiddlewaretoken")).toBe(false);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    expect(fetch.mock.calls[0][1].body.toString()).toBe(
        fetch.mock.calls[1][1].body.toString(),
    );
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("reload at a different stage retries the earlier command with fresh CSRF", async () => {
    sessionStorage.setItem(
        props.recoveryKey,
        new URLSearchParams({
            ...props.values,
            rolled: "11",
            roll_mode: "record",
            submitted_summary: "Mara: Record 11 on 2D6",
        }).toString(),
    );
    const fetch = vi.fn().mockResolvedValue(
        json({
            saved: true,
            replayed: true,
            nextUrl: "/current/",
            facts: saved,
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(
        <ActionWorkflow
            {...props}
            values={{ ...props.values, target_step: "review", revision: "9" }}
            csrfToken="rotated"
            fields={["review"]}
            facts={{ ...props.facts, stage: "review", roll: null }}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getByText("Mara: Record 11 on 2D6")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("target_step")).toBe("roll");
    expect(body.get("revision")).toBe("1");
    expect(body.get("rolled")).toBe("11");
    expect(body.get("csrfmiddlewaretoken")).toBe("rotated");
    expect(screen.getByText("Save confirmed")).toBeTruthy();
    expect(screen.getByText("Recorded 2D6: 11")).toBeTruthy();
    expect(screen.queryByText(/Saved revision/)).toBeNull();
    expect(
        screen
            .getByRole("link", { name: "Open current action" })
            .getAttribute("href"),
    ).toBe("/current/");
});

test("a carried roll posts the selected family without a mode or total", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ saved: true, facts: saved, nextUrl: "/skill/" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(
        <ActionWorkflow
            {...props}
            values={{ ...props.values, skill_set_id: "power" }}
            facts={{
                ...props.facts,
                stage: "skill",
                skill_random: true,
                skillRoll: {
                    ...props.facts.roll!,
                    choices: {
                        legend: "Select a power family",
                        name: "skill_set_id",
                        value: "power",
                        errors: [],
                        options: [
                            {
                                value: "power",
                                label: "Biomancy",
                                carried:
                                    "Your D6 roll of 2 carries over to this power family.",
                            },
                        ],
                    },
                },
            }}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.queryByRole("spinbutton")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("skill_set_id")).toBe("power");
    expect(body.has("rolled")).toBe(false);
    expect(body.has("roll_mode")).toBe(false);
});

test("decline promotion captures only the initiating busy control and exact intent", async () => {
    let finish!: (value: unknown) => void;
    const fetch = vi
        .fn()
        .mockReturnValue(new Promise((resolve) => (finish = resolve)));
    vi.stubGlobal("fetch", fetch);
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "advancement",
                decline_promotion: true,
                roll: null,
                advancements: [
                    {
                        key: "promote",
                        name: "Specialist",
                        minimum: null,
                        rating: 10,
                        forcedRandom: false,
                    },
                ],
            }}
            onNavigate={vi.fn()}
        />,
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Keep current rank and roll 2D6" }),
    );
    expect(
        screen
            .getByRole("button", { name: "Keep current rank and roll 2D6" })
            .getAttribute("data-busy"),
    ).toBe("on");
    expect(
        screen
            .getByRole("button", { name: "Continue" })
            .hasAttribute("data-busy"),
    ).toBe(false);
    expect(
        (fetch.mock.calls[0][1].body as URLSearchParams).get(
            "decline_promotion",
        ),
    ).toBe("1");
    finish(json({ saved: true, facts: saved, nextUrl: "/choose/" }));
});

test("passive drafts remain scoped to the exact stage and correction pick", async () => {
    const view = render(<ActionWorkflow {...props} />);
    await userEvent.click(
        screen.getByRole("radio", { name: "Record my roll" }),
    );
    fireEvent.change(screen.getByRole("spinbutton"), {
        target: { value: "8" },
    });
    view.unmount();
    const other = render(
        <ActionWorkflow {...props} draftKey="draft:other:skill:pick-a" />,
    );
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe("");
    other.unmount();
    render(<ActionWorkflow {...props} />);
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe(
        "8",
    );
});

test("the advancement header shows the fighter and earned threshold together", () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{ ...props.facts, earned_threshold: "4 XP" }}
        />,
    );
    const title = screen.getByRole("heading", {
        name: "Advancement",
        level: 1,
    });
    const lead = screen.getByText("Mara · Earned at 4 XP");
    expect(lead.parentElement?.contains(title)).toBe(true);
    expect(screen.queryByText("Earned at 4 XP.")).toBeNull();
});

test("authored review lines retain their line breaks", () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    label: "Selection",
                    title: "Tier 2",
                    description: "First effect.\nSecond effect.",
                    meta: "Rating +20¢",
                },
            }}
        />,
    );
    expect(screen.getByText(/First effect/).textContent).toBe(
        "First effect.\nSecond effect.",
    );
    expect(screen.getByText(/First effect/).className).toContain(
        "whitespace-pre-line",
    );
});

test("known rejected drafts from another stage do not replace the current stage", () => {
    sessionStorage.setItem(
        props.recoveryKey,
        new URLSearchParams({
            ...props.values,
            target_step: "skill",
            draft_key: "draft:other:skill",
            rolled: "4",
            __workflow_rejected: "1",
        }).toString(),
    );
    render(<ActionWorkflow {...props} />);
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    expect((screen.getByRole("spinbutton") as HTMLInputElement).value).toBe("");
    expect(sessionStorage.getItem("draft:other:skill")).toContain("4");
});

test("an older passive draft requires explicit review before another write", async () => {
    sessionStorage.setItem(
        props.draftKey,
        JSON.stringify({
            revision: "0",
            values: { roll_mode: "record", rolled: "8" },
            summary: "Advancement\nMara\nWillpower\nContinue",
        }),
    );
    const navigate = vi.fn();
    render(
        <ActionWorkflow
            {...props}
            facts={{ ...props.facts, resume_href: "/flow/resume/" }}
            onNavigate={navigate}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "This action has changed" }),
    ).toBeTruthy();
    expect(screen.getByText("Willpower")).toBeTruthy();
    expect(screen.queryByText("Earlier save")).toBeNull();
    expect(screen.queryByRole("spinbutton")).toBeNull();
    await userEvent.click(
        screen.getByRole("button", { name: "Open current action" }),
    );
    expect(navigate).toHaveBeenCalledWith("/flow/resume/");
    expect(sessionStorage.getItem(props.draftKey)).toBeNull();
});

test("malformed success facts retain the original command for retry", async () => {
    const fetch = vi.fn().mockResolvedValue(
        json({
            saved: true,
            replayed: true,
            nextUrl: "/current/",
            facts: null,
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(<ActionWorkflow {...props} onNavigate={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
    expect(sessionStorage.getItem(props.recoveryKey)).toBeTruthy();
});

test.each(["tactic", "profile", "whole weapon"])(
    "a lost %s choice keeps its name and retry payload through reload",
    async (kind) => {
        const wholeWeapon = kind === "whole weapon";
        const isProfile = kind !== "tactic";
        const summary = isProfile
            ? "Mara · Carbine (2) · Focused"
            : "Orlock (D6)";
        const fetch = vi
            .fn()
            .mockRejectedValueOnce(new Error("lost"))
            .mockResolvedValueOnce(
                json({ saved: true, facts: saved, nextUrl: "/review/" }),
            );
        vi.stubGlobal("fetch", fetch);
        const first = render(
            <ActionWorkflow
                {...props}
                fields={["selection"]}
                hiddenFields={isProfile ? [] : ["selection"]}
                values={{
                    ...props.values,
                    target_step: "choose",
                    selection: "",
                }}
                facts={{
                    ...props.facts,
                    stage: "choose",
                    roll: null,
                    wholeWeapons: wholeWeapon,
                    weaponProfiles: isProfile
                        ? (wholeWeapon
                              ? ["Carbine (1)", "Carbine (2)"]
                              : ["Carbine (2)"]
                          ).flatMap((weapon) =>
                              (wholeWeapon
                                  ? ["Focused", "Heavy"]
                                  : ["Focused"]
                              ).map((profile) => ({
                                  value: wholeWeapon
                                      ? weapon + ":" + profile
                                      : "owned-profile",
                                  fighter: "Mara",
                                  fighterKey: "m",
                                  weapon,
                                  weaponKey: weapon,
                                  profile,
                                  traits: "",
                                  reason: "",
                                  trait_changes: [],
                                  stat_changes: [],
                              })),
                          )
                        : undefined,
                    tacticTables: isProfile
                        ? undefined
                        : [
                              {
                                  value: "orlock-table",
                                  label: "Orlock (D6)",
                                  description: "6 tactics.",
                                  full: false,
                              },
                          ],
                }}
                onNavigate={vi.fn()}
            />,
        );
        if (wholeWeapon) {
            await userEvent.click(
                screen.getByRole("radio", { name: /Carbine \(1\)/ }),
            );
            await userEvent.click(screen.getByRole("radio", { name: "Heavy" }));
            await userEvent.click(
                screen.getByRole("radio", { name: /Carbine \(2\)/ }),
            );
            expect(screen.getByRole("radio", { name: "Heavy" })).toHaveProperty(
                "checked",
                false,
            );
            expect(
                screen.getByRole("button", { name: "Continue" }),
            ).toHaveProperty("disabled", true);
        }
        await userEvent.click(
            screen.getByRole("radio", {
                name: isProfile ? /Focused/ : /Orlock/,
            }),
        );
        await userEvent.click(screen.getByRole("button", { name: "Continue" }));
        expect(screen.getByText(summary)).toBeTruthy();
        expect(screen.queryByRole("radio")).toBeNull();
        first.unmount();
        render(
            <ActionWorkflow
                {...props}
                facts={{
                    ...props.facts,
                    stage: "unavailable",
                    recovery_only: true,
                    roll: null,
                }}
                onNavigate={vi.fn()}
            />,
        );
        expect(screen.getByText(summary)).toBeTruthy();
        await userEvent.click(
            screen.getByRole("button", { name: "Retry save" }),
        );
        const original = fetch.mock.calls[0][1].body as URLSearchParams;
        expect(original.get("selection")).toBe(
            wholeWeapon
                ? "Carbine (2):Focused"
                : isProfile
                  ? "owned-profile"
                  : "orlock-table",
        );
        expect(fetch.mock.calls[1][1].body.toString()).toBe(
            original.toString(),
        );
    },
);

test("ordinary refresh uses the owned recovery URL after a lost response", async () => {
    const fetch = vi.fn().mockImplementation(() => {
        expect(window.location.pathname + window.location.search).toBe(
            props.recoveryHref,
        );
        return Promise.reject(new Error("lost"));
    });
    vi.stubGlobal("fetch", fetch);
    const first = render(<ActionWorkflow {...props} onNavigate={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    first.unmount();
    render(
        <ActionWorkflow
            {...props}
            fields={[]}
            hiddenFields={[]}
            facts={{
                ...props.facts,
                stage: "unavailable",
                recovery_only: true,
                roll: null,
            }}
            onNavigate={vi.fn()}
        />,
    );
    expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
    expect(sessionStorage.getItem(props.recoveryKey)).toBeTruthy();
});

test("a key refusal cannot discard an earlier uncertain command", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost"))
        .mockResolvedValueOnce(
            json(
                {
                    code: "key_conflict",
                    errors: { __all__: ["Different submitted values."] },
                },
                409,
            ),
        );
    vi.stubGlobal("fetch", fetch);
    render(<ActionWorkflow {...props} onNavigate={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    const retained = sessionStorage.getItem(props.recoveryKey);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    expect(
        screen.queryByRole("button", { name: "Open current action" }),
    ).toBeNull();
    expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(retained);
    expect(screen.queryByRole("radio", { name: "Roll in Gyrinx" })).toBeNull();
});

test("confirming another stage's command preserves the current passive draft", async () => {
    sessionStorage.setItem(
        props.recoveryKey,
        new URLSearchParams({
            ...props.values,
            submitted_summary: "Earlier roll",
        }).toString(),
    );
    const currentKey = "draft:other:skill";
    const currentDraft = JSON.stringify({
        revision: "1",
        values: { skill_id: "Dodge" },
    });
    sessionStorage.setItem(currentKey, currentDraft);
    const fetch = vi.fn().mockResolvedValue(
        json({
            saved: true,
            replayed: true,
            facts: saved,
            nextUrl: "/earlier/",
        }),
    );
    vi.stubGlobal("fetch", fetch);
    render(
        <ActionWorkflow
            {...props}
            draftKey={currentKey}
            values={{
                ...props.values,
                draft_key: currentKey,
                target_step: "skill",
            }}
            onNavigate={vi.fn()}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    expect(sessionStorage.getItem(currentKey)).toBe(currentDraft);
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
});

test("review of an earlier stage conflict preserves the current passive draft", async () => {
    sessionStorage.setItem(
        props.recoveryKey,
        new URLSearchParams({
            ...props.values,
            submitted_summary: "Earlier roll",
        }).toString(),
    );
    const currentKey = "draft:other:skill";
    const currentDraft = JSON.stringify({
        revision: "1",
        values: { skill_id: "Dodge" },
    });
    sessionStorage.setItem(currentKey, currentDraft);
    const fetch = vi.fn().mockResolvedValue(
        json(
            {
                code: "revision_conflict",
                errors: { __all__: ["The earlier flow changed."] },
                reviewUrl: "/earlier/current/",
            },
            409,
        ),
    );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(
        <ActionWorkflow
            {...props}
            draftKey={currentKey}
            values={{
                ...props.values,
                draft_key: currentKey,
                target_step: "skill",
            }}
            onNavigate={navigate}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    await userEvent.click(
        screen.getByRole("button", { name: "Open current action" }),
    );
    expect(navigate).toHaveBeenCalledWith("/earlier/current/");
    expect(sessionStorage.getItem(currentKey)).toBe(currentDraft);
});

test("drops unavailable draft effects and submits the displayed selection price", async () => {
    sessionStorage.setItem(
        props.draftKey,
        JSON.stringify({
            revision: props.values.revision,
            values: { selection: "stale" },
        }),
    );
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={["selection"]}
            values={{ ...props.values, selection: "" }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                effectSelection: {
                    unitPrice: 50,
                    guidance: "After income.",
                    type: "Lasting Damage",
                    choices: [
                        { key: "first", label: "First result" },
                        { key: "second", label: "Second result" },
                    ],
                },
            }}
        />,
    );
    for (const name of ["First result", "Second result"])
        await userEvent.click(screen.getByRole("checkbox", { name }));
    expect(
        screen.getByText("Selection price").closest("dl")?.textContent,
    ).toContain("100¢");
    const form = container.querySelector("form")!;
    expect(new FormData(form).get("selection")).toBe("first,second");
    await userEvent.click(
        screen.getByRole("checkbox", { name: "First result" }),
    );
    expect(new FormData(form).get("selection")).toBe("second");
});

test("tier details remain inside the radio label and empty errors do not change spacing", async () => {
    render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                back_href: "/back/",
                back_label: "← Back",
                cancel_href: "/cancel/",
                items: [
                    {
                        key: "rig|tier",
                        name: "Hunting rig",
                        current: "None",
                        tier: "Tier1",
                        effect: "Improve S by1",
                        before: 0,
                        after: 20,
                    },
                ],
            }}
        />,
    );
    const detail = screen.getByText("Model rating 0¢ → 20¢");
    expect(detail.closest("label")).toBeTruthy();
    expect(detail.parentElement?.className).toContain("border-t");
    await userEvent.click(detail);
    expect(
        (screen.getByRole("radio", { name: /Tier1/ }) as HTMLInputElement)
            .checked,
    ).toBe(true);
    const section = screen
        .getByRole("heading", { name: "Choose tier" })
        .closest("section")!;
    expect(section.lastElementChild?.firstElementChild?.tagName).toBe(
        "FIELDSET",
    );
    expect(screen.getByRole("link", { name: "← Back" }).className).toContain(
        "mr-auto",
    );
    expect(screen.getByRole("link", { name: "Cancel" }).className).toContain(
        "text-red-600!",
    );
});

const gapFacts = {
    ...saved,
    selection: "Random skill or power",
    rolls: [3, 6, 1].map((roll) => ({ roll, dice: "d6" })),
    skill_attempt: {
        roll: 1,
        result_name: "QA First whisper",
        is_available: true,
    },
    attempts: [
        { roll: 3, result_name: null },
        { roll: 6, result_name: null },
        { roll: 1, result_name: "QA First whisper" },
    ],
};
const randomSkillProps: ActionWorkflowProps = {
    ...props,
    facts: {
        ...props.facts,
        stage: "skill",
        roll: null,
        skill_random: true,
        skillRoll: {
            ...props.facts.roll!,
            dice: "D6",
            minimum: 1,
            maximum: 6,
            choices: {
                legend: "Select a power family",
                name: "skill_set_id",
                value: "whispers",
                errors: [],
                options: [
                    { value: "whispers", label: "QA Whispers", carried: "" },
                ],
            },
        },
    },
    values: {
        ...props.values,
        draft_key: "draft:record:skill",
        target_step: "skill",
        skill_set_id: "whispers",
    },
    fields: ["request_key", "roll_mode", "rolled", "skill_set_id"],
    hiddenFields: ["request_key"],
    action: "/flow/skill/",
    draftKey: "draft:record:skill",
    recoveryHref: "/flow/skill/?recover=1&gang_id=gang",
};

test("a successful random power draw accepts empty faces before its named result", async () => {
    const fetch = vi.fn().mockResolvedValue(
        json({
            saved: true,
            replayed: false,
            facts: gapFacts,
            nextUrl: "/flow/skill/",
        }),
    );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(<ActionWorkflow {...randomSkillProps} onNavigate={navigate} />);
    await userEvent.click(screen.getByRole("button", { name: "Continue" }));
    expect(navigate).toHaveBeenCalledWith("/flow/skill/");
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
});

test("an uncertain random power draw recalls its saved result even when another choice rolled later", async () => {
    const retained = new URLSearchParams({
        ...randomSkillProps.values,
        submitted_summary: "Roll D6 for QA Whispers",
    });
    retained.delete("rolled");
    sessionStorage.setItem(props.recoveryKey, retained.toString());
    const fetch = vi.fn().mockResolvedValue(
        json({
            saved: true,
            replayed: true,
            facts: {
                ...gapFacts,
                rolls: [...gapFacts.rolls, { roll: 5, dice: "d6" }],
                attempts: [
                    ...gapFacts.attempts,
                    { roll: 5, result_name: "QA Later whisper" },
                ],
            },
            nextUrl: "/flow/skill/",
        }),
    );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(
        <ActionWorkflow
            {...randomSkillProps}
            csrfToken="rotated-token"
            onNavigate={navigate}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const expected = new URLSearchParams(retained);
    expected.set("csrfmiddlewaretoken", "rotated-token");
    expect((fetch.mock.calls[0][1].body as URLSearchParams).toString()).toBe(
        expected.toString(),
    );
    expect(screen.getByText("Save confirmed")).toBeTruthy();
    expect(screen.getByText("Recorded result: QA First whisper")).toBeTruthy();
    expect(screen.getByText("Recorded D6: 1")).toBeTruthy();
    expect(screen.queryByText("Recorded D6: 5")).toBeNull();
    expect(screen.getAllByText(/^Recorded result:/)).toHaveLength(1);
    expect(
        screen
            .getByRole("link", { name: "Open current action" })
            .getAttribute("href"),
    ).toBe("/flow/skill/");
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    expect(sessionStorage.getItem(props.recoveryKey)).toBeNull();
    expect(navigate).not.toHaveBeenCalled();
});

test.each([17, false, { name: "QA First whisper" }, ["QA First whisper"]])(
    "a malformed attempt name %j keeps the command available for retry",
    async (result_name) => {
        vi.stubGlobal(
            "fetch",
            vi.fn().mockResolvedValue(
                json({
                    saved: true,
                    replayed: true,
                    facts: {
                        ...gapFacts,
                        skill_attempt: {
                            ...gapFacts.skill_attempt,
                            result_name,
                        },
                    },
                    nextUrl: "/flow/skill/",
                }),
            ),
        );
        const navigate = vi.fn();
        render(<ActionWorkflow {...randomSkillProps} onNavigate={navigate} />);
        await userEvent.click(screen.getByRole("button", { name: "Continue" }));
        expect(screen.getByRole("button", { name: "Retry save" })).toBeTruthy();
        expect(sessionStorage.getItem(props.recoveryKey)).toBeTruthy();
        expect(navigate).not.toHaveBeenCalled();
    },
);

const reviewProps: ActionWorkflowProps = {
    ...props,
    facts: {
        ...props.facts,
        stage: "review",
        roll: null,
        submit_label: "Confirm",
    },
    values: {
        ...props.values,
        draft_key: "draft:record:review",
        target_step: "review",
        review: "review-before-payment-change",
    },
    fields: ["review"],
    hiddenFields: ["review"],
    action: "/flow/review/",
    draftKey: "draft:record:review",
    recoveryHref: "/flow/review/?recover=1&gang_id=gang",
};
test("retains the selected effects and price after a lost confirmation", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("lost")));
    const view = render(
        <ActionWorkflow
            {...reviewProps}
            facts={{
                ...reviewProps.facts,
                reviewChoice: {
                    title: "Effects to remove",
                    label: "",
                    description: "",
                    meta: "",
                    details: ["Critical Damage (1 of 2)", "Buckled Frame"],
                },
                payments: [
                    [
                        {
                            label: "This action",
                            value: "100¢",
                            sub: "2 × 50¢",
                            strong: false,
                            ruled: false,
                        },
                    ],
                ],
            }}
        />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    const summary = new URLSearchParams(
        sessionStorage.getItem(reviewProps.recoveryKey)!,
    ).get("submitted_summary");
    expect(summary).toContain("Critical Damage (1 of 2)");
    expect(summary).toContain("Buckled Frame");
    expect(summary).toContain("100¢ (2 × 50¢)");
    view.unmount();
    render(<ActionWorkflow {...reviewProps} />);
    expect(screen.getByText(/Buckled Frame/)).toBeTruthy();
});
const refreshedReview: ActionWorkflowProps = {
    ...reviewProps,
    values: {
        ...reviewProps.values,
        command_key: "command-after-payment-change",
        review: "review-after-payment-change",
    },
    csrfToken: "rotated-review-csrf",
};

test("a rejected review reload confirms fresh payment facts with a fresh command identity", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValueOnce(
            json({ errors: { review: ["Review the changed payment."] } }, 422),
        )
        .mockResolvedValueOnce(
            json({ saved: true, facts: saved, nextUrl: "/done/" }),
        );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    const view = render(
        <ActionWorkflow {...reviewProps} onNavigate={navigate} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    await userEvent.click(screen.getByRole("button", { name: "Reload" }));
    expect(navigate).toHaveBeenCalledWith(reviewProps.recoveryHref);
    const retained = new URLSearchParams(
        sessionStorage.getItem(props.recoveryKey)!,
    );
    expect(retained.get("__workflow_rejected")).toBe("1");
    view.unmount();
    render(<ActionWorkflow {...refreshedReview} onNavigate={navigate} />);
    expect(screen.queryByRole("button", { name: "Retry save" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    const body = fetch.mock.calls[1][1].body as URLSearchParams;
    expect(body.get("review")).toBe(refreshedReview.values.review);
    expect(body.get("command_key")).toBe(refreshedReview.values.command_key);
    expect(body.get("revision")).toBe(reviewProps.values.revision);
    expect(body.get("csrfmiddlewaretoken")).toBe(refreshedReview.csrfToken);
    expect(navigate).toHaveBeenLastCalledWith("/done/");
});

test("a passive same-revision review draft uses the current signed review", async () => {
    sessionStorage.setItem(
        reviewProps.draftKey,
        JSON.stringify({
            revision: reviewProps.values.revision,
            values: { review: reviewProps.values.review },
        }),
    );
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ saved: true, facts: saved, nextUrl: "/done/" }),
        );
    vi.stubGlobal("fetch", fetch);
    render(<ActionWorkflow {...refreshedReview} onNavigate={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    const body = fetch.mock.calls[0][1].body as URLSearchParams;
    expect(body.get("review")).toBe(refreshedReview.values.review);
    expect(body.get("command_key")).toBe(refreshedReview.values.command_key);
});

test("an unknown review reload preserves the exact original token and command identity", async () => {
    const fetch = vi
        .fn()
        .mockRejectedValueOnce(new Error("lost after send"))
        .mockResolvedValueOnce(
            json({
                saved: true,
                replayed: true,
                facts: saved,
                nextUrl: "/done/",
            }),
        );
    vi.stubGlobal("fetch", fetch);
    const view = render(
        <ActionWorkflow {...reviewProps} onNavigate={vi.fn()} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
    const original = new URLSearchParams(fetch.mock.calls[0][1].body);
    original.delete("csrfmiddlewaretoken");
    const retained = sessionStorage.getItem(props.recoveryKey);
    view.unmount();
    render(<ActionWorkflow {...refreshedReview} onNavigate={vi.fn()} />);
    expect(sessionStorage.getItem(props.recoveryKey)).toBe(retained);
    await userEvent.click(screen.getByRole("button", { name: "Retry save" }));
    const retry = new URLSearchParams(fetch.mock.calls[1][1].body);
    expect(retry.get("csrfmiddlewaretoken")).toBe(refreshedReview.csrfToken);
    retry.delete("csrfmiddlewaretoken");
    expect(retry.toString()).toBe(original.toString());
    expect(retry.get("review")).toBe(reviewProps.values.review);
    expect(retry.get("command_key")).toBe(reviewProps.values.command_key);
    expect(screen.getByText("Save confirmed")).toBeTruthy();
});

test("a resolved random skill shows one result to review before its collapsed roll history", async () => {
    render(
        <ActionWorkflow
            {...randomSkillProps}
            facts={{
                ...randomSkillProps.facts,
                skill_title: "Random skill result",
                skill_description:
                    "The recorded D6 rolls determined this result.",
                skill_confirmation:
                    "Review this selection, then confirm it to add it to Mara.",
                skill_selected_group: "Agility",
                skill_resolved: true,
                skill_selected: "Dodge",
                skillResultRoll: {
                    total: 2,
                    resultName: "Dodge",
                    unavailableReason: null,
                },
                submit_label: "Review result",
                skillRoll: null,
                attempts: [
                    {
                        roll: 1,
                        result_name: "Catfall",
                        is_available: false,
                        unavailable_reason: "No available skill was rolled.",
                    },
                    {
                        roll: 2,
                        result_name: "Dodge",
                        is_available: true,
                        unavailable_reason: null,
                    },
                ],
            }}
        />,
    );
    expect(
        screen.getByRole("heading", { name: "Random skill result" }),
    ).toBeTruthy();
    expect(screen.getByRole("img", { name: "A die showing 2" })).toBeTruthy();
    expect(screen.getByText("Dodge")).toBeTruthy();
    expect(screen.getByText(/Agility/)).toBeTruthy();
    expect(screen.getByText(/confirm it to add it to Mara/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Review result" })).toBeTruthy();
    const summary = screen.getByText("Roll history");
    const history = summary.closest("details")!;
    expect(history.open).toBe(false);
    await userEvent.click(summary);
    expect(history.open).toBe(true);
    expect(screen.getByText("Catfall", { exact: false })).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();
});

test("a manual power choice explains confirmation and submits only the selected result", async () => {
    const fetch = vi
        .fn()
        .mockResolvedValue(
            json({ saved: true, facts: saved, nextUrl: "/review/" }),
        );
    vi.stubGlobal("fetch", fetch);
    const navigate = vi.fn();
    render(
        <ActionWorkflow
            {...props}
            onNavigate={navigate}
            facts={{
                ...props.facts,
                stage: "skill",
                roll: null,
                skill_title: "Select a skill or power",
                skill_description: "Select one result across all groups.",
                skill_confirmation:
                    "Review this selection, then confirm it to add it to Mara.",
                submit_label: "Review selection",
                skillGroups: [
                    {
                        key: "agility",
                        name: "Skills: Agility",
                        skills: [{ key: "dodge", name: "Dodge" }],
                    },
                    {
                        key: "whispers",
                        name: "Powers: Whispers",
                        skills: [{ key: "whisper", name: "Second whisper" }],
                    },
                ],
            }}
            values={{ ...props.values, skill_id: "", target_step: "skill" }}
            fields={["skill_id"]}
            hiddenFields={[]}
        />,
    );
    expect(
        screen.getByText("Select one result across all groups."),
    ).toBeTruthy();
    expect(screen.getByText(/confirm it to add it to Mara/)).toBeTruthy();
    expect(screen.getByRole("group", { name: "Skills: Agility" })).toBeTruthy();
    expect(
        screen.getByRole("group", { name: "Powers: Whispers" }),
    ).toBeTruthy();
    await userEvent.click(
        screen.getByRole("radio", { name: "Second whisper" }),
    );
    await userEvent.click(
        screen.getByRole("button", { name: "Review selection" }),
    );
    expect(fetch.mock.calls[0][1].body.get("skill_id")).toBe("whisper");
    expect(navigate).toHaveBeenCalledWith("/review/");
});

test.each([
    [null, "No power has D6 result 3 in Whispers."],
    ["Catfall", "No available skill was rolled."],
])(
    "an unresolved random result keeps its reroll explanation visible: %s",
    async (result, reason) => {
        render(
            <ActionWorkflow
                {...randomSkillProps}
                facts={{
                    ...randomSkillProps.facts,
                    skillResultRoll: {
                        total: 3,
                        resultName: result,
                        unavailableReason: reason,
                    },
                    attempts: [
                        {
                            roll: 3,
                            result_name: result,
                            is_available: false,
                            unavailable_reason: reason,
                        },
                    ],
                }}
            />,
        );
        expect(screen.getByRole("button", { name: "Continue" })).toBeTruthy();
        expect(
            screen.getByRole("img", { name: "A die showing 3" }),
        ).toBeTruthy();
        const summary = screen.getByText("Roll history");
        expect(summary.closest("details")!.open).toBe(false);
        const panel = screen.getByText("Rolled 3").closest("section")!;
        expect(panel.textContent).toContain(reason);
        await userEvent.click(summary);
        expect(summary.closest("details")!.open).toBe(true);
    },
);

test("roll history retains carried-roll evaluations without counting them as new dice", async () => {
    const attempts = [
        {
            event_id: "same-die",
            roll: 1,
            result_name: "Catfall",
            is_available: false,
            unavailable_reason: "No available skill was rolled.",
        },
        {
            event_id: "same-die",
            roll: 1,
            result_name: "Bull Charge",
            is_available: true,
            unavailable_reason: null,
        },
    ];
    render(
        <ActionWorkflow
            {...randomSkillProps}
            facts={{
                ...randomSkillProps.facts,
                skill_resolved: true,
                skill_selected: "Bull Charge",
                skillResultRoll: {
                    total: 1,
                    resultName: "Bull Charge",
                    unavailableReason: null,
                },
                skillRoll: null,
                attempts,
            }}
        />,
    );
    const summary = screen.getByText("Roll history");
    expect(summary.textContent).toBe("Roll history");
    await userEvent.click(summary);
    expect(screen.getAllByText("D6: 1")).toHaveLength(2);
    expect(screen.getByText(/Catfall/)).toBeTruthy();
    expect(screen.getByRole("img", { name: "A die showing 1" })).toBeTruthy();
    expect(screen.getByText("Bull Charge")).toBeTruthy();
});

test("changing patient clears the old selections and quotes the new treatment", async () => {
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={["selection"]}
            values={{ ...props.values, selection: "c" }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                effectSelection: {
                    type: "Lasting Injury",
                    guidance: "",
                    unitPrice: 50,
                    anotherModel: true,
                    patients: [
                        {
                            value: "m",
                            label: "Mara",
                            profile: "Champion",
                            details: ["Hand Injury ×2 · Critical Injury"],
                        },
                        {
                            value: "v",
                            label: "Vex",
                            profile: "Ganger",
                            details: ["Eye Injury"],
                        },
                    ],
                    discount: 50,
                    discountSource: "Rogue Doc",
                    choices: [
                        {
                            key: "a",
                            label: "Hand Injury (1 of 2)",
                            patient: "m",
                            patientName: "Mara",
                        },
                        {
                            key: "b",
                            label: "Hand Injury (2 of 2)",
                            patient: "m",
                            patientName: "Mara",
                        },
                        {
                            key: "c",
                            label: "Critical Injury",
                            patient: "m",
                            patientName: "Mara",
                            disabled: true,
                        },
                        {
                            key: "v",
                            label: "Eye Injury",
                            patient: "v",
                            patientName: "Vex",
                        },
                    ],
                },
            }}
        />,
    );

    const protectedInjury = screen.getByRole("checkbox", {
        name: /Critical Injury/,
    });
    expect(protectedInjury).toHaveProperty("checked", true);
    await userEvent.click(protectedInjury);

    await userEvent.click(
        screen.getByRole("checkbox", { name: "Hand Injury (1 of 2)" }),
    );
    await userEvent.click(
        screen.getByRole("checkbox", { name: "Hand Injury (2 of 2)" }),
    );
    expect(
        screen.getByRole("checkbox", { name: /Critical Injury/ }),
    ).toHaveProperty("disabled", true);
    expect(
        screen.getByText("Selection price").closest("dl")?.textContent,
    ).toContain("50¢");
    await userEvent.click(
        screen.getByRole("radio", { name: /Vex.*Ganger.*Eye Injury/ }),
    );
    expect(screen.queryByText("Hand Injury (1 of 2)")).toBeNull();
    expect(screen.getByText("0¢")).toBeTruthy();
    expect(
        new FormData(container.querySelector("form")!).get("selection"),
    ).toBe("v");
});

test("groups traits and improvement changes by the owned weapon profile", () => {
    render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={[]}
            facts={{
                ...props.facts,
                stage: "choose",
                wholeWeapons: true,
                weaponProfiles: [
                    {
                        value: "hammer:rank",
                        fighter: "Gang stash",
                        fighterKey: "stash",
                        weapon: "Rivet hammer",
                        weaponKey: "hammer",
                        profile: "Concussive",
                        weaponRating: 25,
                        stat_changes: [],
                        trait_changes: [],
                        reason: "",
                        profileDetails: [
                            {
                                name: "Swing",
                                traits: ["Concussive (5+)", "Melee"],
                                reason: "",
                                changes: [
                                    { label: "Concussive", value: "5+ → 4+" },
                                ],
                            },
                            {
                                name: "Strike",
                                traits: ["Concussive (6+)", "Melee"],
                                reason: "",
                                changes: [
                                    { label: "Concussive", value: "6+ → 5+" },
                                ],
                            },
                        ],
                    },
                ],
            }}
        />,
    );
    const [weapons, improvements] = screen.getAllByRole("table");
    expect(within(weapons).getByText("Swing:").parentElement?.textContent).toBe(
        "Swing: Concussive (5+) · Melee",
    );
    expect(
        within(weapons).getByText("Strike:").parentElement?.textContent,
    ).toBe("Strike: Concussive (6+) · Melee");
    for (const [name, value] of [
        ["Swing", "5+ → 4+"],
        ["Strike", "6+ → 5+"],
    ]) {
        const group = within(improvements).getByText(name).parentElement!;
        expect(within(group).getByRole("listitem").textContent).toBe(
            "Concussive: " + value,
        );
    }
});

test("selects a specific owned profile in a long table and clears a filtered-out choice", async () => {
    const user = userEvent.setup();
    const weapons = Array.from({ length: 14 }, (_, i) => ({
        fighter: "Mara",
        fighterKey: "mara",
        weapon: "Relay carbine " + (i + 1),
        weaponKey: "gun-" + i,
        profile: "Focused",
        value: "profile-" + i,
        traits: "Rapid Fire",
        stat_changes: [{ label: "Strength", value: "3 → 4" }],
        trait_changes: ["Unstable"],
        reason: "",
    }));
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={[]}
            values={{ ...props.values, selection: "" }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                submit_label: "Review",
                weaponProfiles: [
                    ...weapons,
                    {
                        ...weapons[0],
                        value: "blocked",
                        weaponKey: "pistol",
                        weapon: "Arc pistol",
                        reason: "Already has Unstable",
                    },
                ],
            }}
        />,
    );
    expect(screen.getByRole("table", { name: "Weapon profiles" })).toBeTruthy();
    expect(screen.getAllByRole("radio")).toHaveLength(14);
    const radio = screen.getByRole("radio", {
        name: /Focused\s*· Mara · Relay carbine 12$/,
    });
    const selection = () =>
        new FormData(container.querySelector("form")!).get("selection");
    const review = screen.getByRole("button", { name: "Review" });
    await user.click(radio);
    expect(selection()).toBe("profile-11");
    const filter = screen.getByRole("searchbox", { name: "Filter weapons" });
    await user.type(filter, "carbine 12");
    expect(selection()).toBe("profile-11");
    expect(screen.getAllByRole("radio")).toHaveLength(1);
    await user.clear(filter);
    await user.type(filter, "arc pistol");
    expect(selection()).toBeNull();
    expect(review).toHaveProperty("disabled", true);
    await user.click(screen.getByText("Unavailable weapons (1)"));
    expect(screen.getByText(/Already has Unstable/)).toBeTruthy();
    expect(screen.queryByRole("radio")).toBeNull();
    await user.clear(filter);
    expect(selection()).toBeNull();
});

test("submits the fighter selected for a model check as a visible form field", () => {
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={[]}
            values={{ ...props.values, selection: "" }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                modelChoices: [
                    {
                        value: "rook",
                        label: "Rook",
                        profile: "Leader",
                        details: ["No lasting injuries"],
                    },
                    {
                        value: "mara",
                        label: "Mara",
                        profile: "Champion",
                        details: ["Hand Injury"],
                    },
                ],
            }}
        />,
    );
    fireEvent.click(
        screen.getByRole("radio", { name: /Mara.*Champion.*Hand Injury/ }),
    );
    expect(
        new FormData(container.querySelector("form")!).get("selection"),
    ).toBe("mara");
});

test("a check can require explicit confirmation of the only eligible fighter", () => {
    render(
        <ActionWorkflow
            {...props}
            fields={["selection"]}
            hiddenFields={[]}
            values={{ ...props.values, selection: "" }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                requireTargetSelection: true,
                modelChoices: [
                    {
                        value: "rook",
                        label: "Rook",
                        profile: "Leader",
                        details: [],
                    },
                ],
            }}
        />,
    );
    const radio = screen.getByRole("radio", { name: /Rook/ });
    expect((radio as HTMLInputElement).checked).toBe(false);
    fireEvent.click(radio);
    expect((radio as HTMLInputElement).checked).toBe(true);
});

test("medical decisions update the receipt before choosing what happens to equipment", async () => {
    render(
        <ActionWorkflow
            {...props}
            fields={["selection", "plan", "units", "kit", "suppliers"]}
            values={{
                ...props.values,
                selection: "rook",
                units: "0",
                plan: "treat",
            }}
            facts={{
                ...props.facts,
                stage: "choose",
                roll: null,
                modelChoices: [
                    {
                        value: "rook",
                        label: "Rook",
                        profile: "Leader",
                        details: ["Critical Injury"],
                    },
                ],
                medicalOptions: {
                    basePrice: 30,
                    supplyPrice: 50,
                    discount: 0,
                    discountSource: "",
                    supplyDiscount: 30,
                    suppliers: [{ key: "dealer", label: "Nyx" }],
                    balance: 60,
                },
            }}
        />,
    );
    const due = () =>
        screen.getByText("Total due").nextElementSibling?.textContent;
    const radio = screen.getByRole<HTMLInputElement>("radio", {
        name: /Rook.*Leader.*Critical Injury/,
    });
    expect(radio.checked).toBe(true);
    expect(new FormData(radio.form!).getAll("selection")).toEqual(["rook"]);
    expect(due()).toBe("30¢");
    expect(screen.getAllByText("30¢")).toHaveLength(1);
    const more = screen.getByRole("button", {
        name: "Spend 50¢ more on supplies",
    });
    const less = screen.getByRole<HTMLButtonElement>("button", {
        name: "Spend 50¢ less on supplies",
    });
    expect(less.disabled).toBe(true);
    await userEvent.click(more);
    await userEvent.click(more);
    expect(due()).toBe("130¢");
    expect(new FormData(radio.form!).get("units")).toBe("2");
    await userEvent.click(less);
    expect(due()).toBe("80¢");
    expect(new FormData(radio.form!).get("units")).toBe("1");
    expect(screen.getByText(/stash holds 60¢/)).toBeTruthy();
    await userEvent.click(screen.getByRole("checkbox", { name: "Nyx" }));
    expect(due()).toBe("50¢");
    expect(screen.getByText("−30¢")).toBeTruthy();
    expect(screen.queryByText(/stash holds 60¢/)).toBeNull();
    await userEvent.selectOptions(
        screen.getByLabelText("Treatment decision"),
        "decline",
    );
    expect(due()).toBe("0¢");
    expect(screen.getByLabelText("Equipment")).toBeTruthy();
    expect(
        screen.queryByRole("button", { name: /more on supplies/ }),
    ).toBeNull();
    expect(new FormData(radio.form!).has("units")).toBe(false);
    await userEvent.selectOptions(
        screen.getByLabelText("Equipment"),
        "Lose eligible items permanently",
    );
    expect(new FormData(radio.form!).get("kit")).toBe("lost");
});

test.each([
    "",
    JSON.stringify({
        host: "old mount",
        remove: "old rack",
        fit: "old kit",
        override: true,
    }),
    JSON.stringify({ host: "mount", fit: "old kit", override: true }),
])(
    "recovers fitting selection %s and submits a swap at the final limit",
    async (selection) => {
        const user = userEvent.setup();
        const part = {
            key: "rack",
            name: "Cargo rack",
            source: "Fitted",
            value: 12,
            notes: [],
        };
        const { container } = render(
            <ActionWorkflow
                {...props}
                values={{ ...props.values, selection }}
                fields={["selection"]}
                hiddenFields={["selection"]}
                facts={{
                    ...props.facts,
                    stage: "choose",
                    submit_label: "Review",
                    fittings: {
                        credits: 50,
                        maximum: 1,
                        hosts: [
                            {
                                key: "mount",
                                name: "Ridge runner",
                                parts: [part],
                                options: [
                                    {
                                        ...part,
                                        key: "stash:lamp",
                                        source: "Gang stash",
                                        name: "Trail lamp",
                                    },
                                    {
                                        ...part,
                                        key: "buy:kit",
                                        source: "Purchase",
                                        name: "Workshop kit",
                                        value: 75,
                                    },
                                ],
                            },
                        ],
                    },
                }}
            />,
        );
        const review = screen.getByRole("button", { name: "Review" });
        expect(review).toHaveProperty("disabled", true);
        await user.click(screen.getByRole("radio", { name: "Trail lamp" }));
        expect(review).toHaveProperty("disabled", true);
        await user.click(
            screen.getByRole("checkbox", { name: /Continue above/ }),
        );
        expect(review).toHaveProperty("disabled", false);
        await user.click(screen.getByRole("radio", { name: "Cargo rack" }));
        expect(screen.queryByRole("checkbox")).toBeNull();
        const fields = new FormData(container.querySelector("form")!);
        expect(JSON.parse(String(fields.get("selection")))).toEqual({
            host: "mount",
            remove: "rack",
            fit: "stash:lamp",
            override: false,
        });
        await user.click(screen.getByRole("radio", { name: "Workshop kit" }));
        expect(review).toHaveProperty("disabled", true);
    },
);

test.each(["choose", "review"])(
    "retains the fitting and price after a lost %s response and reload",
    async (stage) => {
        vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("lost")));
        const choose = stage === "choose";
        const flow = {
            ...reviewProps,
            fields: choose ? ["selection"] : reviewProps.fields,
            hiddenFields: choose ? ["selection"] : reviewProps.hiddenFields,
            values: {
                ...reviewProps.values,
                target_step: stage,
                selection: JSON.stringify({ host: "bike", fit: "buy:kit" }),
            },
            facts: {
                ...reviewProps.facts,
                stage,
                submit_label: choose ? "Review" : "Confirm",
                receipt: choose
                    ? []
                    : [
                          { label: "Equipment", value: "Bike" },
                          { label: "Buy and fit", value: "Harness" },
                          { label: "Purchase price", value: "30¢" },
                      ],
                fittings: choose
                    ? {
                          credits: 50,
                          maximum: 2,
                          hosts: [
                              {
                                  key: "bike",
                                  name: "Bike",
                                  parts: [],
                                  options: [
                                      {
                                          key: "buy:kit",
                                          name: "Harness",
                                          value: 30,
                                          source: "Purchase",
                                          notes: [],
                                      },
                                  ],
                              },
                          ],
                      }
                    : undefined,
            },
        };
        const page = render(<ActionWorkflow {...flow} />);
        await userEvent.click(
            screen.getByRole("button", { name: flow.facts.submit_label }),
        );
        page.unmount();
        render(<ActionWorkflow {...flow} />);
        expect(screen.getByText(/Buy and fit: Harness/).textContent).toMatch(
            /30¢/,
        );
        expect(screen.getByText(/Buy and fit: Harness/).textContent).toMatch(
            /Bike/,
        );
    },
);

test("confirmed modifier choices are submitted with the roll", async () => {
    const flow = (
        <ActionWorkflow
            {...props}
            fields={["roll_modifiers"]}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    label: "",
                    title: "Roll D6",
                    description: "",
                    meta: "",
                    modifiers: [{ label: "Carrying tools", amount: 2 }],
                },
            }}
        />
    );
    const first = render(flow);
    await userEvent.click(screen.getByText("Carrying tools"));
    first.unmount();
    const { container } = render(flow);
    expect(
        new FormData(container.querySelector("form")!).get("roll_modifiers"),
    ).toBe("0");
});

test("the current gang pick determines the adjustment without a checkbox", async () => {
    const { container } = render(
        <ActionWorkflow
            {...props}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    title: "Roll D6",
                    dice: "D6",
                    label: "",
                    description: "",
                    meta: "",
                    choice: {
                        label: "Route",
                        current: "a",
                        options: [
                            { label: "North", value: "a" },
                            { label: "South", value: "b" },
                        ],
                    },
                    previous: {
                        label: "Scout",
                        options: [{ label: "Rune", value: "r" }],
                    },
                    groups: [
                        {
                            result: "0",
                            label: "4+",
                            items: ["gain D3+3 Points"],
                            participantItems: [0],
                            gangEffect: "set",
                        },
                    ],
                    modifiers: [
                        { label: "Known", source: "same", amount: 2 },
                        { label: "Unknown", source: "different", amount: -2 },
                    ],
                },
            }}
        />,
    );
    const north = screen.getByRole("radio", { name: /North.*Current/ });
    expect(screen.getByText(/completed Scout this cycle/)).toBeTruthy();
    await userEvent.click(north);
    expect(screen.getByText("D6 + 2")).toBeTruthy();
    expect(screen.getByText("Keep Route (North)")).toBeTruthy();
    await userEvent.click(screen.getByRole("radio", { name: /South/ }));
    expect(screen.getByText("D6 − 2")).toBeTruthy();
    expect(screen.getByText("Route: North → South")).toBeTruthy();
    expect(screen.getByText("Rune will gain D3+3 Points")).toBeTruthy();
    expect(
        new FormData(container.querySelector("form")!).get("roll_choice"),
    ).toBe("b");
});

test("D66 distinguishes tens from units and requires a fresh roll for a duplicate", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["table_dice"]}
            hiddenFields={[]}
            values={{ ...props.values, table_dice: "[[4,5]]" }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                submit_label: "Roll D66",
                diceEntry: {
                    dice: "D66",
                    submit: "Apply result",
                    reroll: { "45": "Already held." },
                    limit: 100,
                    results: { "54": "Crossfire" },
                },
            }}
        />,
    );
    const button = screen.getByRole("button", {
        name: "Apply result",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    await user.selectOptions(screen.getAllByLabelText("Tens")[1], "5");
    await user.selectOptions(screen.getAllByLabelText("Units")[1], "4");
    expect(screen.getByText("Crossfire")).toBeTruthy();
    expect(button.disabled).toBe(false);
    expect(
        new FormData(container.querySelector("form")!).get("table_dice"),
    ).toBe("[[4,5],[5,4]]");
    await user.selectOptions(screen.getAllByLabelText("Tens")[0], "1");
    expect(screen.getAllByLabelText("Tens")).toHaveLength(1);
});

test("a natural roll takes priority, and changing the main dice clears conditional rolls", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["table_dice"]}
            hiddenFields={[]}
            values={{ ...props.values, table_dice: "[[1,1]]" }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                submit_label: "Roll 2D6",
                diceEntry: {
                    dice: "2D6",
                    submit: "Apply result",
                    options: [
                        {
                            bands: [{ low: 2, high: 12 }],
                            label: "Paid",
                            prompts: [],
                        },
                        {
                            bands: [{ natural: 2 }],
                            label: "Bonus",
                            prompts: [
                                { label: "Credits", dice: "D3", modifier: 3 },
                            ],
                        },
                    ],
                },
            }}
        />,
    );
    const button = screen.getByRole("button", {
        name: "Apply result",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    await user.selectOptions(screen.getByLabelText("Credits (D3)"), "3");
    expect(button.disabled).toBe(false);
    await user.selectOptions(screen.getByLabelText("Die 1"), "6");
    expect(screen.queryByLabelText("Credits (D3)")).toBeNull();
    expect(
        new FormData(container.querySelector("form")!).get("table_dice"),
    ).toBe("[[6,1]]");
});

test("manual rolls separate the dice from the combined modifiers as conditions change", async () => {
    const user = userEvent.setup();
    render(
        <ActionWorkflow
            {...props}
            fields={["table_dice", "roll_modifiers"]}
            hiddenFields={[]}
            values={{
                ...props.values,
                table_dice: "[[2,4]]",
                roll_modifiers: "0,1,2,3",
            }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    title: "Roll 2D6",
                    dice: "2D6",
                    label: "",
                    description: "",
                    meta: "",
                    modifiers: [
                        { label: "Has Chaos favour", amount: 2 },
                        { label: "Won a battle", amount: 1 },
                        { label: "Gained Reputation", amount: 1 },
                        { label: "Lost Reputation", amount: -1 },
                    ],
                },
                diceEntry: {
                    dice: "2D6",
                    submit: "Apply result",
                    options: [
                        { bands: [{ low: 9 }], label: "Heeded", prompts: [] },
                    ],
                },
            }}
        />,
    );
    const result = screen
        .getByRole("img", { name: "A die showing 2" })
        .closest("section")!;
    expect(result.textContent).toContain("Rolled 6 on 2D6");
    expect(within(result).getByText("Modifiers +3")).toBeTruthy();
    expect(within(result).getByText("Total 9")).toBeTruthy();
    expect(within(result).getByText("Heeded")).toBeTruthy();
    await user.click(screen.getByRole("checkbox", { name: /Lost Reputation/ }));
    expect(result.textContent).toContain("Rolled 6 on 2D6");
    expect(within(result).getByText("Modifiers +4")).toBeTruthy();
    expect(within(result).getByText("Total 10")).toBeTruthy();
});

test("manual dice require both faces and show the result before payment", async () => {
    const user = userEvent.setup();
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["table_dice"]}
            hiddenFields={[]}
            values={{ ...props.values, table_dice: "" }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                submit_label: "Pay 60¢ and roll 2D6",
                diceEntry: {
                    dice: "2D6",
                    submit: "Pay 60¢ and apply result",
                    results: { "5": "Pass" },
                },
            }}
        />,
    );
    await user.click(screen.getByRole("radio", { name: "Record my roll" }));
    const button = screen.getByRole("button", {
        name: "Pay 60¢ and apply result",
    }) as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    await user.selectOptions(screen.getByLabelText("Die 1"), "3");
    await user.selectOptions(screen.getByLabelText("Die 2"), "2");
    expect(button.disabled).toBe(false);
    expect(screen.getByText("Pass")).toBeTruthy();
    const data = () =>
        new FormData(container.querySelector("form")!).get("table_dice");
    expect(data()).toBe("[[3,2]]");
    await user.click(screen.getByRole("radio", { name: "Roll in Gyrinx" }));
    expect(data()).toBe("");
});

test("a fixed match lets the player correct the comparison for one roll", async () => {
    const { container } = render(
        <ActionWorkflow
            {...props}
            fields={["roll_choice", "roll_status"]}
            values={{
                ...props.values,
                roll_choice: "north",
                roll_status: "yes",
            }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    label: "",
                    title: "Roll D6",
                    description: "",
                    meta: "",
                    dice: "D6",
                    choice: {
                        fixed: true,
                        matched: { value: "north", label: "North" },
                        label: "Travel pass",
                        current: "north",
                        options: [
                            { value: "north", label: "North" },
                            { value: "south", label: "South" },
                        ],
                    },
                    modifiers: [
                        { label: "Known", source: "same", amount: 3 },
                        { label: "Unknown", source: "different", amount: -1 },
                    ],
                    groups: [
                        {
                            result: "1",
                            label: "3+",
                            summary: "Crossed",
                            gangEffect: "set",
                        },
                    ],
                },
            }}
        />,
    );
    expect(screen.queryByText("Change for this roll")).toBeNull();
    expect(screen.getByText("D6 + 3")).toBeTruthy();
    await userEvent.click(
        screen.getByRole("checkbox", { name: /Has Travel pass/ }),
    );
    const data = new FormData(container.querySelector("form")!);
    expect(data.get("roll_status")).toBe("no");
    expect(data.get("roll_choice")).toBe("north");
    expect(screen.queryByText("D6 + 3")).toBeNull();
    expect(screen.queryByText("D6 − 1")).toBeNull();
    expect(screen.getByText("Keep Travel pass (North)")).toBeTruthy();
});

test("a matched slot suggests a roll without changing the current gang pick", async () => {
    const user = userEvent.setup();
    const flow = (
        <ActionWorkflow
            {...props}
            fields={["roll_choice"]}
            values={{ ...props.values, roll_choice: "north" }}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    label: "",
                    title: "Roll D6",
                    description: "",
                    meta: "",
                    dice: "D6",
                    choice: {
                        slotLabel: "Route",
                        matched: { value: "north", label: "North" },
                        label: "Travel pass",
                        current: "south",
                        options: [
                            { label: "North", value: "north" },
                            { label: "South", value: "south" },
                        ],
                    },
                    modifiers: [
                        { label: "Known", source: "same", amount: 3 },
                        { label: "Unknown", source: "different", amount: -1 },
                    ],
                    groups: [
                        {
                            result: "0",
                            label: "1–2",
                            summary: "Lost",
                            gangEffect: "clear",
                            replacement: "Recruit",
                        },
                        {
                            result: "1",
                            label: "3+",
                            summary: "Crossed",
                            gangEffect: "set",
                            items: ["gain D3+1 Points"],
                            participantItems: [0],
                        },
                    ],
                    previous: {
                        label: "Scout",
                        options: [{ value: "r", label: "Rune" }],
                    },
                },
            }}
        />
    );
    const first = render(flow);
    const submitted = () =>
        new FormData(document.querySelector("form")!).getAll("roll_choice");
    expect(screen.queryByRole("radio")).toBeNull();
    expect(screen.getByText("North")).toBeTruthy();
    expect(screen.getByText("Current Travel pass")).toBeTruthy();
    expect(screen.getByText("D6 − 1")).toBeTruthy();
    expect(screen.getByText("Travel pass: South → North")).toBeTruthy();
    expect(screen.getByText("Lose Travel pass (South)")).toBeTruthy();
    expect(
        screen.getByText(
            /Rune could gain D3\+1 Points or be replaced by Recruit/,
        ),
    ).toBeTruthy();
    expect(screen.queryByText(/Paid equipment/)).toBeNull();
    await user.click(
        screen.getByRole("button", {
            name: "What happens to equipment and XP?",
        }),
    );
    expect(screen.getByText(/Paid equipment moves to the stash/)).toBeTruthy();
    expect(submitted()).toEqual(["north"]);
    await user.click(
        screen.getByRole("button", { name: "Change for this roll" }),
    );
    expect(submitted()).toEqual(["north"]);
    await user.click(screen.getByRole("radio", { name: /South/ }));
    expect(submitted()).toEqual(["south"]);
    first.unmount();
    render(flow);
    expect(
        screen.getByText("South differs from your gang’s Route (North)."),
    ).toBeTruthy();
    expect(screen.getByText("D6 + 3")).toBeTruthy();
    expect(submitted()).toEqual(["south"]);
    await user.click(screen.getByRole("button", { name: "Use North" }));
    expect(screen.queryByRole("radio")).toBeNull();
    expect(submitted()).toEqual(["north"]);
    // Let a fresh suggestion win when the gang changes before the draft resumes.
    expect(
        JSON.parse(sessionStorage.getItem(props.draftKey)!).values,
    ).not.toHaveProperty("roll_choice");
});

test("a standing credit reward keeps the selected boon visible", async () => {
    const message =
        "Resolve one recruitment discount manually after the cycle.";
    render(
        <ActionWorkflow
            {...props}
            fields={["roll_boon"]}
            facts={{
                ...props.facts,
                stage: "review",
                roll: null,
                reviewChoice: {
                    title: "Extra boon",
                    label: "",
                    description: "",
                    meta: "",
                    modifiers: [],
                    boon: {
                        source: "own",
                        label: "Outpost",
                        guidance: "",
                        options: ["Market", "Old Foundry"].map((name, i) => ({
                            value: name,
                            label: name,
                            assets: [
                                {
                                    id: name,
                                    name,
                                    catalogue: "Workshop",
                                    credits: i ? 11 : 32,
                                    manual: i ? [message] : [],
                                },
                            ],
                        })),
                    },
                },
            }}
        />,
    );
    expect(screen.getByText("Choose your outpost")).toBeTruthy();
    expect(screen.getAllByText(message)).toHaveLength(1);
    await userEvent.click(screen.getByText("Old Foundry"));
    expect(screen.getAllByText(message)).toHaveLength(2);
    expect(screen.getByText("+11¢")).toBeTruthy();
    await userEvent.click(screen.getByText("Market"));
    expect(screen.getAllByText(message)).toHaveLength(1);
    expect(screen.getByText("+32¢")).toBeTruthy();
});

test.each([true, false])(
    "unrecorded opponents need confirmation with recorded opponents present (%s)",
    async (hasBattle) => {
        const { container } = render(
            <ActionWorkflow
                {...props}
                fields={["roll_boon", "roll_override"]}
                facts={{
                    ...props.facts,
                    stage: "review",
                    roll: null,
                    reviewChoice: {
                        title: "Roll D6",
                        label: "",
                        description: "",
                        meta: "",
                        dice: "d6",
                        modifiers: [],
                        boon: {
                            source: "opponent",
                            label: "Territory",
                            guidance: "",
                            options: (hasBattle
                                ? ["West", "North", "South"]
                                : ["North", "South"]
                            ).map((value) => ({
                                value,
                                label: value,
                                unrecorded: value !== "West",
                                assets: [
                                    {
                                        id: value,
                                        name: "Bridge",
                                        catalogue: "Bridge",
                                        credits: 10,
                                        manual: [],
                                    },
                                ],
                            })),
                        },
                    },
                }}
            />,
        );
        const payload = () => new FormData(container.querySelector("form")!);
        if (hasBattle) {
            expect(screen.queryByText("North")).toBeNull();
            expect(screen.getByText("West")).toBeTruthy();
            expect(payload().get("roll_boon")).toBeNull();
            await userEvent.click(
                screen.getByText("Show other campaign gangs (2)"),
            );
        } else {
            expect(
                screen.getByText(/No battles with these gangs/),
            ).toBeTruthy();
        }
        await userEvent.click(screen.getByText("North"));
        await userEvent.click(screen.getByText("Continue anyway"));
        expect(payload().get("roll_override")).toBe("North");
        await userEvent.click(screen.getByText("South"));
        expect(payload().get("roll_boon")).toBe("South");
        expect(
            screen.getByRole("checkbox").getAttribute("aria-checked"),
        ).not.toBe("true");
        await userEvent.click(screen.getByText("Continue anyway"));
        expect(payload().get("roll_override")).toBe("South");
    },
);
