import { useId, useLayoutEffect, useRef, useState } from "react";
import {
    Button,
    Field,
    FieldErrors,
    Input,
    NativeSelect,
    Text,
    Stack,
    InlineGroup,
} from "../../ui";
import type { Credits, Rewards } from "./types";
import {
    creditExpression,
    normalizeRewards,
    parseRewards,
    validRewardAmount,
} from "./rewardData";

function RewardNumber({
    label,
    value,
    positive = false,
    onChange,
}: {
    label: string;
    value: number;
    positive?: boolean;
    onChange: (value: number) => void;
}) {
    const errorId = useId();
    const amountBeforeEdit = useRef(value);
    const [draft, setDraft] = useState<string | null>(null);
    const error = positive
        ? "Enter a whole number of 1 or more."
        : "Enter a whole number.";
    const input = useRef<HTMLInputElement>(null);
    const minimum = positive ? 1 : -Infinity;
    const invalid =
        draft === null
            ? !validRewardAmount(value, minimum)
            : positive || draft !== "-0";
    useLayoutEffect(() => {
        input.current?.setCustomValidity(invalid ? error : "");
    }, [invalid, error]);
    return (
        <>
            <Input
                ref={input}
                aria-label={label}
                aria-invalid={invalid || undefined}
                aria-describedby={invalid ? errorId : undefined}
                inputMode={positive ? "numeric" : "text"}
                required
                onFocus={() => {
                    amountBeforeEdit.current = value;
                }}
                value={draft ?? value}
                onChange={({ target }) => {
                    // A minus typed on either side of an existing zero starts a negative value.
                    const text =
                        !positive &&
                        value === 0 &&
                        draft === null &&
                        (target.value === "0-" || target.value === "-0")
                            ? "-"
                            : target.value;
                    const amount = Number(text);
                    const valid =
                        /^-?\d+$/.test(text) &&
                        validRewardAmount(amount, minimum);
                    target.setCustomValidity(valid ? "" : error);
                    if (valid) {
                        onChange(amount);
                        setDraft(Object.is(amount, -0) ? "-0" : null);
                    } else {
                        // A fractional edit must not leave its integer prefix in a retained draft.
                        if (value !== amountBeforeEdit.current)
                            onChange(amountBeforeEdit.current);
                        setDraft(text);
                    }
                }}
            />
            {invalid && <FieldErrors id={errorId} errors={[error]} />}
        </>
    );
}

function CreditFields({
    label,
    value,
    onChange,
}: {
    label: string;
    value: Credits;
    onChange: (value: Credits) => void;
}) {
    const prefix = useId();
    const { fixed, dice } = value;
    return (
        <Stack spacing="compact" as="fieldset" aria-label={`${label} credits`}>
            <Text as="legend" variant="small-label" className="mb-2">
                Credits
            </Text>
            {fixed !== 0 && (
                <div className="flex flex-wrap items-end gap-2">
                    <div className="w-24">
                        <Field
                            label="Fixed credits"
                            htmlFor={`${prefix}-fixed`}
                        >
                            <RewardNumber
                                label={`${label} fixed credits`}
                                value={fixed}
                                positive
                                onChange={(amount) =>
                                    onChange({ ...value, fixed: amount })
                                }
                            />
                        </Field>
                    </div>
                    <Button
                        size="sm"
                        onClick={() => onChange({ ...value, fixed: 0 })}
                    >
                        Remove fixed reward
                    </Button>
                </div>
            )}
            {dice && (
                <div className="flex flex-wrap items-end gap-2">
                    <div className="w-16">
                        <Field label="Dice" htmlFor={`${prefix}-count`}>
                            <RewardNumber
                                label={`${label} dice count`}
                                value={dice.count}
                                positive
                                onChange={(count) =>
                                    onChange({
                                        ...value,
                                        dice: { ...dice, count },
                                    })
                                }
                            />
                        </Field>
                    </div>
                    <div className="w-20">
                        <Field label="Die" htmlFor={`${prefix}-dice`}>
                            <NativeSelect
                                aria-label={`${label} die type`}
                                value={dice.sides}
                                onChange={(event) =>
                                    onChange({
                                        ...value,
                                        dice: {
                                            ...dice,
                                            sides: Number(event.target.value),
                                        },
                                    })
                                }
                            >
                                <option value="3">D3</option>
                                <option value="6">D6</option>
                            </NativeSelect>
                        </Field>
                    </div>
                    <div className="w-24">
                        <Field
                            label="Multiplier"
                            htmlFor={`${prefix}-multiplier`}
                        >
                            <RewardNumber
                                label={`${label} multiplier`}
                                value={dice.multiplier}
                                positive
                                onChange={(multiplier) =>
                                    onChange({
                                        ...value,
                                        dice: { ...dice, multiplier },
                                    })
                                }
                            />
                        </Field>
                    </div>
                    <Button
                        size="sm"
                        onClick={() => onChange({ ...value, dice: null })}
                    >
                        Remove dice reward
                    </Button>
                </div>
            )}
            {(!fixed || !dice) && (
                <InlineGroup variant="stretch">
                    {!fixed && (
                        <Button
                            size="sm"
                            onClick={() => onChange({ ...value, fixed: 1 })}
                        >
                            Add fixed reward
                        </Button>
                    )}
                    {!dice && (
                        <Button
                            size="sm"
                            onClick={() =>
                                onChange({
                                    ...value,
                                    dice: { count: 1, sides: 6, multiplier: 1 },
                                })
                            }
                        >
                            Add dice × multiplier reward
                        </Button>
                    )}
                </InlineGroup>
            )}
            {(fixed > 0 || dice) && (
                <Text
                    as="output"
                    variant="small"
                    aria-label={`${label} credit expression`}
                    className="block tabular-nums"
                >
                    {creditExpression(value)}
                </Text>
            )}
        </Stack>
    );
}
export function RewardSettings({
    value,
    onChange,
}: {
    value: string | Rewards;
    onChange: (value: string) => void;
}) {
    const settings =
        typeof value === "string"
            ? parseRewards(value)
            : normalizeRewards(value);
    const save = (next: Rewards) => onChange(JSON.stringify(next));
    return (
        <Stack spacing="generous">
            {(["win", "draw", "loss"] as const).map((outcome) => {
                const label = outcome[0].toUpperCase() + outcome.slice(1);
                const reward = settings[outcome];
                return (
                    <fieldset
                        key={outcome}
                        className="space-y-3 border-t border-box-border pt-3"
                    >
                        <Text as="legend" variant="emphasis">
                            {label} reward
                        </Text>
                        <CreditFields
                            label={label}
                            value={reward.credits}
                            onChange={(credits) =>
                                save({
                                    ...settings,
                                    [outcome]: { ...reward, credits },
                                })
                            }
                        />
                        <div className="max-w-28">
                            <Field
                                label="Reputation"
                                htmlFor={`${outcome}-reputation`}
                            >
                                <RewardNumber
                                    label={`${label} reputation`}
                                    value={reward.reputation}
                                    onChange={(reputation) =>
                                        save({
                                            ...settings,
                                            [outcome]: {
                                                ...reward,
                                                reputation,
                                            },
                                        })
                                    }
                                />
                            </Field>
                        </div>
                    </fieldset>
                );
            })}
            <fieldset className="space-y-3 border-t border-box-border pt-3">
                <Text as="legend" variant="emphasis">
                    Phase entry
                </Text>
                <CreditFields
                    label="Phase entry"
                    value={settings.entry_credits}
                    onChange={(credits) =>
                        save({ ...settings, entry_credits: credits })
                    }
                />
            </fieldset>
        </Stack>
    );
}
