import { useState } from "react";
import {
    Card,
    CheckboxCard,
    Field,
    FormActions,
    Input,
    NativeSelect,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

type Choice = { value: string; label: string };
type RoleField = "participantRole" | "targetRole";
type Draft = {
    subject: "gang";
    name: string;
    timing: string;
    condition: string;
    participantRole: string;
    target: string;
    targetRole: string;
    optional: boolean;
    dice: string;
    minimum: string | number;
    change: string;
    amount: string | number;
};

export type GangActionProps = {
    subject: "gang";
    draft: Partial<Draft>;
    version: string;
    roles: (Choice & { onlyFor?: RoleField })[];
    conditions: Choice[];
    timings: Choice[];
    targets: Choice[];
    changes: Choice[];
    rolls: (Choice & { low: number; high: number })[];
    cancelUrl: string;
};

const initial: Draft = {
    subject: "gang",
    name: "",
    timing: "rewards",
    condition: "always",
    participantRole: "",
    target: "gang",
    targetRole: "",
    optional: false,
    dice: "",
    minimum: 1,
    change: "credits",
    amount: 1,
};

function ChoiceField({
    label,
    id,
    value,
    options,
    onChange,
}: {
    label: string;
    id: string;
    value: string;
    options: Choice[];
    onChange: (next: string) => void;
}) {
    return (
        <Field label={label} htmlFor={id}>
            <NativeSelect
                id={id}
                value={value}
                onChange={(event) => onChange(event.target.value)}
            >
                {options.map((item) => (
                    <option key={item.value} value={item.value}>
                        {item.label}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}

function monetary(change: string) {
    return change === "pay" || change === "credits";
}

export function GangActionFields(props: GangActionProps) {
    const [draft, setDraft] = useState<Draft>({ ...initial, ...props.draft });
    const rolesFor = (field: RoleField) =>
        props.roles.filter((role) => !role.onlyFor || role.onlyFor === field);
    const cycle = draft.timing === "before_post_cycle_actions";
    const roll = props.rolls.find((row) => row.value === draft.dice);
    const update = (value: Partial<Draft>) =>
        setDraft((current) => ({ ...current, ...value }));
    const changes = props.changes.filter(({ value }) => {
        if (value === "pay") return draft.timing === "rewards";
        if (value === "recover") return cycle;
        if (value === "recovery") return draft.target === "participant";
        if (value === "reminder") return draft.timing === "wrap_up";
        return value === "credits";
    });
    const lower = Number(draft.minimum);
    const effect = changes.find((item) => item.value === draft.change)?.label;
    const amount = monetary(draft.change)
        ? roll
            ? ` · roll × ${draft.amount}¢`
            : ` · ${draft.amount}¢`
        : "";

    return (
        <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_20rem]">
            <Stack spacing="roomy">
                <input
                    type="hidden"
                    name="draft"
                    value={JSON.stringify(draft)}
                />
                <input type="hidden" name="version" value={props.version} />
                <Card>
                    <Stack spacing="roomy">
                        <SectionHeading level={2} variant="prominent">
                            Name and timing
                        </SectionHeading>
                        <Field label="Action name" htmlFor="action-name">
                            <Input
                                required
                                maxLength={200}
                                value={draft.name}
                                onChange={(event) =>
                                    update({ name: event.target.value })
                                }
                            />
                        </Field>
                        <ChoiceField
                            label="When to resolve the action"
                            id="gang-timing"
                            value={draft.timing}
                            options={props.timings}
                            onChange={(timing) => {
                                const before =
                                    timing === "before_post_cycle_actions";
                                update({
                                    timing,
                                    condition: before
                                        ? "always"
                                        : draft.condition,
                                    participantRole: before
                                        ? ""
                                        : draft.participantRole,
                                    target: before ? "recovering" : "gang",
                                    targetRole: "",
                                    change: before ? "recover" : "credits",
                                    amount: before ? 0 : draft.amount || 1,
                                });
                            }}
                        />
                        {!cycle && (
                            <>
                                <ChoiceField
                                    label="Battle condition"
                                    id="gang-condition"
                                    value={draft.condition}
                                    options={props.conditions}
                                    onChange={(condition) =>
                                        update({ condition })
                                    }
                                />
                                <ChoiceField
                                    label="Required participant role"
                                    id="participant-role"
                                    value={draft.participantRole}
                                    options={[
                                        { value: "", label: "No requirement" },
                                        ...rolesFor("participantRole"),
                                    ]}
                                    onChange={(participantRole) =>
                                        update({ participantRole })
                                    }
                                />
                            </>
                        )}
                        <ChoiceField
                            label="Who is affected?"
                            id="gang-target"
                            value={draft.target}
                            options={props.targets.filter(
                                (target) =>
                                    cycle === (target.value === "recovering"),
                            )}
                            onChange={(target) =>
                                update({
                                    target,
                                    targetRole: "",
                                    ...(draft.change === "recovery" && {
                                        change: "credits",
                                        amount: 1,
                                    }),
                                })
                            }
                        />
                        {draft.target !== "gang" && (
                            <ChoiceField
                                label="Restrict targets by role"
                                id="target-role"
                                value={draft.targetRole}
                                options={[
                                    { value: "", label: "Any role" },
                                    ...rolesFor("targetRole"),
                                ]}
                                onChange={(targetRole) =>
                                    update({ targetRole })
                                }
                            />
                        )}
                        <CheckboxCard
                            label="Allow the player to skip"
                            checked={draft.optional}
                            onCheckedChange={(optional) => update({ optional })}
                        />
                    </Stack>
                </Card>
                <Card>
                    <Stack spacing="roomy">
                        <SectionHeading level={2} variant="prominent">
                            Outcome
                        </SectionHeading>
                        <ChoiceField
                            label="Result"
                            id="gang-roll"
                            value={draft.dice}
                            options={[
                                { value: "", label: "Fixed result" },
                                ...props.rolls,
                            ]}
                            onChange={(dice) =>
                                update({
                                    dice,
                                    minimum:
                                        props.rolls.find(
                                            (row) => row.value === dice,
                                        )?.low ?? 1,
                                })
                            }
                        />
                        {roll && (
                            <ChoiceField
                                label="Minimum roll"
                                id="gang-minimum"
                                value={String(draft.minimum)}
                                options={Array.from(
                                    { length: roll.high - roll.low + 1 },
                                    (_, i) => ({
                                        value: String(roll.low + i),
                                        label:
                                            i === 0
                                                ? "Any roll"
                                                : `${roll.low + i}+`,
                                    }),
                                )}
                                onChange={(minimum) => update({ minimum })}
                            />
                        )}
                        <ChoiceField
                            label="Change"
                            id="gang-change"
                            value={draft.change}
                            options={changes}
                            onChange={(change) =>
                                update({
                                    change,
                                    amount: monetary(change)
                                        ? draft.amount || 1
                                        : 0,
                                })
                            }
                        />
                        {monetary(draft.change) && (
                            <Field
                                label={
                                    roll
                                        ? "Credits per point rolled"
                                        : "Credits"
                                }
                                htmlFor="gang-amount"
                                description={
                                    draft.change === "pay"
                                        ? "The payment cannot exceed the remaining battle earnings."
                                        : undefined
                                }
                            >
                                <Input
                                    required
                                    type="number"
                                    min={1}
                                    max={178956970}
                                    value={draft.amount}
                                    onChange={(event) =>
                                        update({ amount: event.target.value })
                                    }
                                />
                            </Field>
                        )}
                    </Stack>
                </Card>
                <FormActions
                    cancelUrl={props.cancelUrl}
                    submitLabel={
                        props.version ? "Save changes" : "Create gang action"
                    }
                />
            </Stack>
            <aside className="self-start xl:sticky xl:top-6">
                <Card>
                    <Stack>
                        <Text variant="eyebrow">Preview</Text>
                        <SectionHeading level={2} variant="strong">
                            {draft.name || "Gang action"}
                        </SectionHeading>
                        <Text variant="supporting">
                            {
                                props.timings.find(
                                    (row) => row.value === draft.timing,
                                )?.label
                            }
                            {" · "}
                            {
                                props.targets.find(
                                    (row) => row.value === draft.target,
                                )?.label
                            }
                        </Text>
                        {roll && lower > roll.low && (
                            <Text variant="small">
                                {roll.low}–{lower - 1} · No change
                            </Text>
                        )}
                        <Text variant="small">
                            {roll &&
                                `${roll.label} · ${lower === roll.high ? lower : lower + "–" + roll.high} · `}
                            {effect}
                            {amount}
                        </Text>
                        {draft.optional && (
                            <Text variant="caption">Optional</Text>
                        )}
                    </Stack>
                </Card>
            </aside>
        </div>
    );
}
