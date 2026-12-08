import { useId } from "react";
import {
    Button,
    Field,
    Icon,
    InlineGroup,
    NativeSelect,
    SectionHeading,
    Stack,
    Text,
} from "./index";

export type CounterOption = { value: string; label: string };

export function FighterChoiceDetailsEditor({
    values,
    counters,
    onChange,
    headingLevel,
    shared = false,
}: {
    values: string[];
    counters: CounterOption[];
    onChange: (values: string[]) => void;
    headingLevel: 2 | 4;
    shared?: boolean;
}) {
    const prefix = useId();
    function set(index: number, value: string) {
        onChange(values.map((entry, i) => (i === index ? value : entry)));
    }
    function move(index: number, by: number) {
        const next = [...values];
        [next[index], next[index + by]] = [next[index + by], next[index]];
        onChange(next);
    }
    return (
        <Stack spacing="compact">
            <SectionHeading level={headingLevel}>
                Show when choosing a fighter
            </SectionHeading>
            <Text variant="supporting">
                These details appear beneath each fighter’s name and profile.
                {shared &&
                    " All actions using this outcome share these details."}
            </Text>
            {values.map((value, i) => (
                <div
                    key={i}
                    className="rounded-box border border-box-border p-3"
                >
                    <div className="flex flex-col gap-2 md:flex-row md:items-end">
                        <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-2">
                            <Field
                                label={`Detail ${i + 1}`}
                                htmlFor={`${prefix}-type-${i}`}
                            >
                                <NativeSelect
                                    id={`${prefix}-type-${i}`}
                                    value={
                                        value === "condition"
                                            ? "condition"
                                            : "counter"
                                    }
                                    onChange={(e) =>
                                        set(
                                            i,
                                            e.target.value === "condition"
                                                ? "condition"
                                                : "",
                                        )
                                    }
                                >
                                    <option
                                        value="condition"
                                        disabled={
                                            value !== "condition" &&
                                            values.includes("condition")
                                        }
                                    >
                                        Condition and lasting injuries
                                    </option>
                                    <option value="counter">Counter</option>
                                </NativeSelect>
                            </Field>
                            {value !== "condition" && (
                                <Field
                                    label="Counter"
                                    htmlFor={`${prefix}-counter-${i}`}
                                >
                                    <NativeSelect
                                        id={`${prefix}-counter-${i}`}
                                        value={value}
                                        required
                                        onChange={(e) => set(i, e.target.value)}
                                    >
                                        <option value="">
                                            Choose a counter
                                        </option>
                                        {counters.map((c) => (
                                            <option
                                                key={c.value}
                                                value={c.value}
                                                disabled={
                                                    c.value !== value &&
                                                    values.includes(c.value)
                                                }
                                            >
                                                {c.label}
                                            </option>
                                        ))}
                                    </NativeSelect>
                                </Field>
                            )}
                        </div>
                        <InlineGroup>
                            {values.length > 1 && (
                                <>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        aria-label={`Move detail ${i + 1} up`}
                                        disabled={!i}
                                        onClick={() => move(i, -1)}
                                    >
                                        <Icon name="arrow-up" />
                                    </Button>
                                    <Button
                                        variant="ghost"
                                        size="sm"
                                        aria-label={`Move detail ${i + 1} down`}
                                        disabled={i === values.length - 1}
                                        onClick={() => move(i, 1)}
                                    >
                                        <Icon name="arrow-down" />
                                    </Button>
                                </>
                            )}
                            <Button
                                variant="ghost"
                                size="sm"
                                aria-label={`Remove detail ${i + 1}`}
                                onClick={() =>
                                    onChange(values.filter((_, j) => j !== i))
                                }
                            >
                                Remove
                            </Button>
                        </InlineGroup>
                    </div>
                </div>
            ))}
            <InlineGroup>
                <Button
                    variant="default"
                    size="sm"
                    disabled={
                        values.includes("") ||
                        values.length >= counters.length + 1
                    }
                    onClick={() =>
                        onChange([
                            ...values,
                            values.includes("condition") ? "" : "condition",
                        ])
                    }
                >
                    Add detail
                </Button>
            </InlineGroup>
        </Stack>
    );
}
