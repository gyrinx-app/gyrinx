import { useId } from "react";
import { Field, Input, RadioCard, RadioCards, Text, Stack } from "../../ui";

export type CampaignRollSourceProps = {
    requestKey: string;
    source: string;
    rolled: string;
    choices: { value: string; label: string }[];
    sourceErrors: string[];
    rolledErrors: string[];
    count: string;
    countErrors: string[];
    maxDice: number;
    modifier: string;
    modifierErrors: string[];
    modifierApplication: string;
    modifierApplicationErrors: string[];
    modifierChoices: { value: string; label: string }[];
};

export function CampaignRollSource(
    props: CampaignRollSourceProps & {
        frozen: boolean;
        onChange: (
            changes: Partial<
                Pick<
                    CampaignRollSourceProps,
                    | "source"
                    | "rolled"
                    | "count"
                    | "modifier"
                    | "modifierApplication"
                >
            >,
        ) => void;
    },
) {
    const id = useId();
    const {
        source,
        count,
        rolled,
        modifier,
        modifierApplication: application,
        requestKey,
    } = props;
    const manual = source === "manual";
    const quantity = Number(count);
    const boundedCount = Math.min(props.maxDice, Math.max(1, quantity || 1));
    return (
        <Stack spacing="generous">
            <input type="hidden" name="request_key" value={requestKey} />
            <Field
                label="Number of dice *"
                htmlFor={`${id}-count`}
                errors={props.countErrors}
            >
                <Input
                    disabled={props.frozen}
                    id={`${id}-count`}
                    name="count"
                    type="number"
                    min={1}
                    max={props.maxDice}
                    inputMode="numeric"
                    required
                    className="max-w-32"
                    value={count}
                    onChange={(event) =>
                        props.onChange({ count: event.target.value })
                    }
                />
            </Field>
            <RadioCards
                legend="How to roll *"
                min="min(100%, 18rem)"
                errors={props.sourceErrors}
            >
                {props.choices.map((choice) => (
                    <RadioCard
                        disabled={props.frozen}
                        key={choice.value}
                        name="source"
                        value={choice.value}
                        label={choice.label}
                        checked={source === choice.value}
                        onChange={() =>
                            props.onChange({ source: choice.value })
                        }
                    >
                        {choice.value === "manual" && (
                            <Field
                                label={
                                    quantity > 1
                                        ? "Total before modifiers"
                                        : "Result if already rolled"
                                }
                                htmlFor={`${id}-result`}
                                errors={props.rolledErrors}
                            >
                                <Input
                                    id={`${id}-result`}
                                    name="rolled"
                                    type="number"
                                    min={boundedCount}
                                    max={66 * boundedCount}
                                    inputMode="numeric"
                                    disabled={props.frozen || !manual}
                                    required={manual}
                                    value={rolled}
                                    onChange={(event) =>
                                        props.onChange({
                                            rolled: event.target.value,
                                        })
                                    }
                                />
                            </Field>
                        )}
                    </RadioCard>
                ))}
            </RadioCards>
            <Field
                label="Modifier"
                htmlFor={`${id}-modifier`}
                errors={props.modifierErrors}
                description="A positive or negative whole number. Leave blank for no modifier."
            >
                <Input
                    disabled={props.frozen}
                    id={`${id}-modifier`}
                    name="modifier"
                    type="number"
                    min={-2147483648}
                    max={2147483647}
                    placeholder="0"
                    value={modifier}
                    onChange={(event) =>
                        props.onChange({ modifier: event.target.value })
                    }
                />
            </Field>
            <RadioCards
                legend="Apply modifier to"
                min="min(100%, 12rem)"
                errors={props.modifierApplicationErrors}
            >
                {props.modifierChoices.map((choice) => (
                    <RadioCard
                        disabled={props.frozen}
                        key={choice.value}
                        name="modifier_application"
                        value={choice.value}
                        label={choice.label}
                        checked={application === choice.value}
                        onChange={() =>
                            props.onChange({
                                modifierApplication: choice.value,
                            })
                        }
                    />
                ))}
            </RadioCards>
            {quantity > 1 && application === "each" && (
                <Text variant="supporting">
                    The total includes the modifier once for each die.
                </Text>
            )}
        </Stack>
    );
}
