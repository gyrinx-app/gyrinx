import { useId, useState } from "react";
import { Button, Field, Input, NativeSelect } from "../../ui";
import type { Credits, Rewards } from "./types";
import { creditExpression, normalizeRewards, parseRewards } from "./rewardData";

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
    // A cleared field or a minus sign is an unfinished edit, not a reward amount.
    const [partial, setPartial] = useState<string | null>(null);
    return (
        <Input
            aria-label={label}
            inputMode={positive ? "numeric" : "text"}
            value={partial ?? value}
            onBlur={() => setPartial(null)}
            onChange={({ target }) => {
                const text = target.value;
                if (text === "" || (!positive && text === "-")) {
                    setPartial(text);
                    if (!positive && text === "") onChange(0);
                    return;
                }
                if (!(positive ? /^[1-9]\d*$/ : /^-?\d+$/).test(text)) return;
                const amount = Number(text);
                if (Number.isSafeInteger(amount)) {
                    setPartial(null);
                    onChange(amount);
                }
            }}
        />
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
        <fieldset className="space-y-2" aria-label={`${label} credits`}>
            <legend className="mb-2 text-sm font-medium">Credits</legend>
            {fixed > 0 && (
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
                <div className="flex flex-wrap gap-2">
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
                </div>
            )}
            {(fixed > 0 || dice) && (
                <output
                    aria-label={`${label} credit expression`}
                    className="block text-sm tabular-nums"
                >
                    {creditExpression(value)}
                </output>
            )}
        </fieldset>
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
        <div className="space-y-5">
            {(["win", "draw", "loss"] as const).map((outcome) => {
                const label = outcome[0].toUpperCase() + outcome.slice(1);
                const reward = settings[outcome];
                return (
                    <fieldset
                        key={outcome}
                        className="space-y-3 border-t border-box-border pt-3"
                    >
                        <legend className="font-medium">{label} reward</legend>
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
                <legend className="font-medium">Phase entry</legend>
                <CreditFields
                    label="Phase entry"
                    value={settings.entry_credits}
                    onChange={(credits) =>
                        save({ ...settings, entry_credits: credits })
                    }
                />
            </fieldset>
        </div>
    );
}
