import { useId } from "react";
import {
    Field,
    NativeSelect,
    RadioCard,
    RadioCards,
    Stack,
    RollResult,
    FormSection,
} from "../ui";

export type DiceEntrySpec = {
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
export function DiceFields({
    dice,
    row,
    change,
    disabled,
    label,
    results,
}: {
    results?: Record<string, string>;
    dice: string;
    row: number[];
    change: (faces: number[]) => void;
    disabled: boolean;
    label: string;
}) {
    const prefix = useId();
    const total =
        dice === "D66" ? row[0] * 10 + row[1] : row.reduce((a, b) => a + b, 0);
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
                    description={results?.[total]}
                />
            )}
        </Stack>
    );
}

export function DiceEntry({
    spec,
    raw,
    change,
    frozen,
}: {
    spec: DiceEntrySpec;
    raw: string;
    change: (raw: string) => void;
    frozen: boolean;
}) {
    const id = useId();
    const manual = !!raw;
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
                    results={spec.results}
                    dice={spec.dice}
                    row={readDice(raw)[0] || []}
                    change={(row) => change(JSON.stringify([row]))}
                    disabled={frozen}
                    label={"Your " + spec.dice + " roll"}
                />
            )}
        </FormSection>
    );
}
