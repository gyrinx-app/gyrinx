import { useId, useState } from "react";
import { Field, InlineGroup, Input, Stack, Text } from ".";

type Reading = {
    value: number;
    recorded: number;
    minimum?: number;
    maximum: number;
    errors?: string[];
};

/** The field submits the requested change, even when the minimum limits the result. */
export function useCounterChange(
    { value, recorded, minimum = 0, maximum, errors }: Reading,
    initial = "",
) {
    const [change, update] = useState(initial);
    const [cleared, setCleared] = useState<string[]>();
    const problems = errors === cleared ? undefined : errors;
    function setChange(value: string) {
        setCleared(errors);
        update(value);
    }
    const amount = Number(change);
    const additionsOnly = minimum === 0 && recorded === 0;
    const blocked = additionsOnly && amount < 0;
    const valid =
        !blocked &&
        !problems?.length &&
        /^-?[0-9]+$/.test(change) &&
        amount !== 0 &&
        Math.abs(amount) <= maximum;
    // A raised minimum may already be reflected in the total but not in storage.
    const start = Math.max(minimum, recorded);
    const contributions = value - start;
    const delta = valid ? Math.max(minimum, recorded + amount) - start : null;
    return {
        change,
        setChange,
        errors: problems,
        maximum,
        minimumChange: additionsOnly ? 1 : -maximum,
        blocked,
        belowMinimum: recorded < minimum && !valid,
        value: value + (delta ?? 0),
        delta,
        contributions,
        minimumTotal: minimum + contributions,
        atLimit: delta !== null && amount !== delta,
    };
}

/** Preview a signed adjustment to the recorded part of a gang or fighter counter. */
export function CounterChangeField({
    counter,
    autoFocus,
}: {
    counter: ReturnType<typeof useCounterChange>;
    autoFocus?: boolean;
}) {
    const id = useId();
    const { value, delta, contributions, minimumTotal, blocked, atLimit } =
        counter;
    return (
        <Stack spacing="generous">
            <Stack spacing="tight" role="status" aria-atomic="true">
                <Text variant="supporting">
                    {delta !== null ? "New total" : "Current total"}
                </Text>
                <InlineGroup>
                    <Text variant="figure" data-counter-preview>
                        {value}
                    </Text>
                    {delta !== null && (
                        <Text
                            variant="supporting"
                            className="tabular-nums"
                            data-counter-delta
                        >
                            {`${delta >= 0 ? "+" : ""}${delta}`}
                        </Text>
                    )}
                </InlineGroup>
                {contributions !== 0 && (
                    <Text variant="supporting" className="tabular-nums">
                        <span>
                            {value - contributions}{" "}
                            {counter.belowMinimum ? "minimum" : "recorded"}
                        </span>
                        {" · "}
                        <span>{contributions} from contributions</span>
                    </Text>
                )}
            </Stack>
            <Field
                label="Change *"
                htmlFor={id}
                errors={
                    blocked
                        ? ["The recorded value is 0. Enter a positive amount."]
                        : counter.errors
                }
                description={
                    blocked
                        ? undefined
                        : atLimit
                          ? `The minimum total is ${minimumTotal}.`
                          : counter.minimumChange === 1
                            ? "Enter a positive amount to increase the total."
                            : "Use a positive number to add or a negative number to remove."
                }
            >
                <Input
                    id={id}
                    name="change"
                    type="number"
                    required
                    min={counter.minimumChange}
                    max={counter.maximum}
                    value={counter.change}
                    onChange={(event) => counter.setChange(event.target.value)}
                    autoFocus={autoFocus}
                />
            </Field>
        </Stack>
    );
}
