import { useId } from "react";
import { actionTable } from "./choiceTable";
import {
    Field,
    Text,
    Table,
    NativeSelect,
    RadioCard,
    RadioCards,
    Stack,
    RollResult,
    FormSection,
} from "../ui";

type Prompt = {
    results?: Record<string, string>;
    dice: string;
    label: string;
    participant?: boolean;
    modifier?: number;
    values?: string[];
};
type Band = { low?: number | null; high?: number | null; natural?: number };
type Option = { bands: Band[]; label: string; prompts: Prompt[] };
export type DiceEntrySpec = {
    reroll?: Record<string, string>;
    limit?: number;
    modifier?: number;
    options?: Option[];
    dice: string;
    submit: string;
    results?: Record<string, string>;
};
export const preference = "n26-action-dice";
export function preferredDice() {
    try {
        return localStorage.getItem(preference) === "record" ? "[]" : "";
    } catch {
        return "";
    }
}
export function readDice(raw: string) {
    try {
        const rows = JSON.parse(raw);
        if (
            Array.isArray(rows) &&
            rows.every(
                (row) => Array.isArray(row) && row.every(Number.isInteger),
            )
        )
            return rows as number[][];
    } catch {
        /* A damaged draft needs fresh dice. */
    }
    return [];
}
export function validRoll(dice: string, row: number[] = []) {
    return (
        row.length === (dice === "2D6" || dice === "D66" ? 2 : 1) &&
        row.every((n) => n >= 1 && n <= (dice === "D3" ? 3 : 6))
    );
}
function totalOf(dice: string, row: number[]) {
    return dice === "D66"
        ? row[0] * 10 + row[1]
        : row.reduce((a, b) => a + b, 0);
}

export function rollPlan(
    spec: DiceEntrySpec,
    raw: string,
    modifier = 0,
    participant = false,
) {
    const rows = readDice(raw);
    const first = rows[0] || [];
    const ready = validRoll(spec.dice, first);
    const total = totalOf(spec.dice, first);
    modifier += spec.modifier || 0;
    const adjusted = total + modifier;
    const natural = spec.options?.find((o) =>
        o.bands.some((b) => b.natural === total),
    );
    const selected = ready
        ? natural ||
          spec.options?.find((o) =>
              o.bands.some(
                  (b) =>
                      b.natural === undefined &&
                      (b.low == null || adjusted >= b.low) &&
                      (b.high == null || adjusted <= b.high),
              ),
          )
        : undefined;
    const prompts =
        selected?.prompts.filter((p) => !p.participant || participant) || [];
    const reroll = spec.reroll;
    const labels = { ...spec.results };
    let exhausted = false;
    if (reroll) {
        for (const [key, reason] of Object.entries(reroll))
            labels[key] = reason + " Roll again.";
        for (const [i, row] of rows.entries()) {
            if (!validRoll(spec.dice, row) || !reroll[totalOf(spec.dice, row)])
                break;
            if (i + 1 >= (spec.limit || 1)) {
                exhausted = true;
                break;
            }
            prompts.push({
                dice: spec.dice,
                label: "Reroll " + (i + 1),
                results: labels,
            });
        }
    }
    return {
        rows,
        modifier,
        exhausted,
        prompts,
        description: selected
            ? (natural ? "Natural " + total + " · " : "") + selected.label
            : labels[total],
        complete:
            ready &&
            !exhausted &&
            (!spec.options || !!selected) &&
            rows.length === prompts.length + 1 &&
            prompts.every((p, i) => validRoll(p.dice, rows[i + 1])),
    };
}

export function DiceFields({
    dice,
    row,
    change,
    disabled,
    label,
    description,
    modifier = 0,
}: {
    description?: string;
    modifier?: number;
    dice: string;
    row: number[];
    change: (faces: number[]) => void;
    disabled: boolean;
    label: string;
}) {
    const prefix = useId();
    const total = totalOf(dice, row);
    const labels =
        dice === "2D6"
            ? ["Die 1", "Die 2"]
            : dice === "D66"
              ? ["Tens", "Units"]
              : [label];
    return (
        <Stack spacing="tight">
            <div className="grid grid-cols-2 gap-2">
                {labels.map((name, i) => (
                    <Field key={i} htmlFor={prefix + i} label={name}>
                        <NativeSelect
                            id={prefix + i}
                            disabled={disabled}
                            value={row[i] || ""}
                            required
                            onChange={(event) => {
                                const updated = labels.map(
                                    (_, j) => row[j] || 0,
                                );
                                updated[i] = Number(event.target.value);
                                change(updated);
                            }}
                        >
                            <option value="">Choose…</option>
                            {Array.from(
                                { length: dice === "D3" ? 3 : 6 },
                                (_, j) => (
                                    <option key={j} value={j + 1}>
                                        {j + 1}
                                    </option>
                                ),
                            )}
                        </NativeSelect>
                    </Field>
                ))}
            </div>
            {validRoll(dice, row) && (
                <RollResult
                    dice={dice}
                    faces={dice === "D3" ? [] : row}
                    total={total}
                    modifier={modifier}
                    description={description}
                />
            )}
        </Stack>
    );
}

export function DiceEntry({
    spec,
    plan,
    raw,
    change,
    frozen,
}: {
    spec: DiceEntrySpec;
    plan: ReturnType<typeof rollPlan>;
    raw: string;
    change: (raw: string) => void;
    frozen: boolean;
}) {
    const id = useId();
    const manual = !!raw;
    function update(i: number, faces: number[]) {
        const rows = spec.reroll ? plan.rows.slice(0, i + 2) : [...plan.rows];
        while (rows.length < i + 2) rows.push([]);
        rows[i + 1] = faces;
        change(JSON.stringify(rows));
    }
    function choose(record: boolean) {
        try {
            localStorage.setItem(preference, record ? "record" : "roll");
        } catch {
            /* Storage is optional. */
        }
        change(record ? "[]" : "");
    }
    return (
        <FormSection boxed>
            <input type="hidden" name="table_dice" value={raw} />
            <RadioCards legend={"Roll " + spec.dice} min="min(100%, 15rem)">
                <RadioCard
                    name={id}
                    value="roll"
                    label="Roll in Gyrinx"
                    checked={!manual}
                    disabled={frozen}
                    onChange={() => choose(false)}
                />
                <RadioCard
                    name={id}
                    value="record"
                    label="Record my roll"
                    checked={manual}
                    disabled={frozen}
                    onChange={() => choose(true)}
                />
            </RadioCards>
            {manual && (
                <DiceFields
                    description={plan.description}
                    modifier={plan.modifier}
                    dice={spec.dice}
                    row={plan.rows[0] || []}
                    change={(row) => change(JSON.stringify([row]))}
                    disabled={frozen}
                    label={"Your " + spec.dice + " roll"}
                />
            )}
            {manual && plan.prompts.some((prompt) => prompt.values) && (
                <Table density="compact" hover={false} className={actionTable}>
                    <thead>
                        <tr>
                            <th>Characteristic</th>
                            <th className="w-24 sm:w-32">D6</th>
                            <th className="w-1/5 text-right">Value</th>
                        </tr>
                    </thead>
                    <tbody>
                        {plan.prompts.map((prompt, i) => {
                            if (!prompt.values) return null;
                            const face = plan.rows[i + 1]?.[0] || 0;
                            return (
                                <tr key={i}>
                                    <td className="align-middle">
                                        {prompt.label}
                                    </td>
                                    <td>
                                        <NativeSelect
                                            controlSize="sm"
                                            required
                                            aria-label={prompt.label + " (D6)"}
                                            value={face || ""}
                                            disabled={frozen}
                                            onChange={(event) =>
                                                update(i, [
                                                    Number(event.target.value),
                                                ])
                                            }
                                        >
                                            <option value="">—</option>
                                            {prompt.values.map((_, index) => (
                                                <option
                                                    key={index}
                                                    value={index + 1}
                                                >
                                                    {index + 1}
                                                </option>
                                            ))}
                                        </NativeSelect>
                                    </td>
                                    <td className="text-right align-middle tabular-nums">
                                        <Text variant="strong">
                                            {prompt.values[face - 1] || "—"}
                                        </Text>
                                    </td>
                                </tr>
                            );
                        })}
                    </tbody>
                </Table>
            )}
            {manual &&
                plan.prompts.map((prompt, i) => {
                    if (prompt.values) return null;
                    const row = plan.rows[i + 1] || [];
                    const label = prompt.label + " (" + prompt.dice + ")";
                    return (
                        <div key={i}>
                            {(prompt.dice === "2D6" ||
                                prompt.dice === "D66") && (
                                <Text variant="strong">{label}</Text>
                            )}
                            <DiceFields
                                dice={prompt.dice}
                                row={row}
                                label={label}
                                modifier={prompt.modifier}
                                description={
                                    prompt.results?.[totalOf(prompt.dice, row)]
                                }
                                change={(faces) => update(i, faces)}
                                disabled={frozen}
                            />
                        </div>
                    );
                })}
            {plan.exhausted && (
                <Text variant="supporting">
                    Reroll limit reached. Check the table and your recorded
                    dice.
                </Text>
            )}
        </FormSection>
    );
}
