import { useId } from "react";
import {
    ButtonLink,
    Field,
    FieldErrors,
    Input,
    SectionHeading,
    Stack,
    StatusText,
    Tally,
    Text,
    TickList,
    TickListGroup,
    TickListOption,
} from "../../ui";
import type { FormErrors } from "../../http/command";
import type { Founding, Offer, Receipt } from "./trade";

export function VisitPicker({
    offer,
    checked,
    brought,
    errors,
    disabled,
    onChange,
    onAmount,
}: {
    offer: Offer;
    checked: string[];
    brought: string;
    errors: FormErrors;
    disabled: boolean;
    onChange: (keys: string[]) => void;
    onAmount: (amount: string) => void;
}) {
    const { groups, amountLabel, amountDescription, emptyMessage } = offer;
    const errorId = useId();
    const overridden = brought.trim() !== "";
    const total = groups
        .flatMap((group) => group.options)
        .reduce(
            (sum, option) =>
                sum + (checked.includes(option.key) ? option.points : 0),
            0,
        );
    return (
        <Stack spacing="generous">
            <fieldset
                className="min-w-0 border-0 p-0"
                disabled={disabled || overridden}
                aria-invalid={errors.visiting?.length ? true : undefined}
                aria-describedby={errors.visiting?.length ? errorId : undefined}
            >
                <legend className="sr-only">Who is visiting</legend>
                {groups.length ? (
                    <TickList>
                        {groups.map((group) => (
                            <TickListGroup key={group.name} name={group.name}>
                                {group.options.map((option) => (
                                    <TickListOption
                                        key={option.key}
                                        name="visiting"
                                        value={option.key}
                                        label={option.name}
                                        checked={checked.includes(option.key)}
                                        disabled={disabled || overridden}
                                        onChange={(value) =>
                                            onChange(
                                                value
                                                    ? [...checked, option.key]
                                                    : checked.filter(
                                                          (key) =>
                                                              key !==
                                                              option.key,
                                                      ),
                                            )
                                        }
                                    />
                                ))}
                            </TickListGroup>
                        ))}
                    </TickList>
                ) : (
                    <Text variant="supporting">{emptyMessage}</Text>
                )}
                <FieldErrors id={errorId} errors={errors.visiting ?? []} />
            </fieldset>
            <div className="max-w-xs">
                <Field
                    label={amountLabel}
                    description={amountDescription}
                    errors={errors.brought}
                    htmlFor="brought"
                >
                    <Input
                        id="brought"
                        name="brought"
                        type="text"
                        inputMode="numeric"
                        disabled={disabled}
                        value={brought}
                        onChange={(event) => onAmount(event.target.value)}
                    />
                </Field>
            </div>
            {!!groups.length && !overridden && (
                <StatusText variant="body">
                    Selected models add{" "}
                    <strong className="tabular-nums">{total}</strong> TP
                </StatusText>
            )}
        </Stack>
    );
}

export function VisitReceipt({ receipt }: { receipt: Receipt }) {
    return (
        <Stack spacing="generous">
            <Tally
                facts={[
                    {
                        label: "Available",
                        value: receipt.available + " TP",
                        sub: receipt.sources,
                        ruled: false,
                        strong: false,
                    },
                    {
                        label: "Spent",
                        value: receipt.spent + " TP",
                        sub: "",
                        ruled: false,
                        strong: false,
                    },
                    {
                        label: "Remaining",
                        value: receipt.remaining + " TP",
                        sub: "",
                        ruled: true,
                        strong: true,
                    },
                ]}
            />
            {!!receipt.visitors.length && (
                <Text variant="supporting">
                    Visited by {receipt.visitors.join(", ")}.
                </Text>
            )}
            {!!receipt.roster.length && (
                <div>
                    <SectionHeading level={3} variant="group">
                        Equip a model
                    </SectionHeading>
                    <ul className="divide-y divide-box-border">
                        {receipt.roster.map((model) => (
                            <li
                                key={model.id}
                                className="flex items-center justify-between gap-3 py-2"
                            >
                                <Text
                                    as="span"
                                    variant="small"
                                    className="min-w-0 break-words"
                                >
                                    {model.name}
                                </Text>
                                <ButtonLink
                                    href={model.equipHref}
                                    size="xs"
                                    variant="default"
                                    aria-label={"Equip " + model.name}
                                >
                                    Equip
                                </ButtonLink>
                            </li>
                        ))}
                    </ul>
                </div>
            )}
        </Stack>
    );
}

export function Grants({ founding }: { founding: Founding }) {
    if (!founding.allowances.length) return null;
    return (
        <ul className="divide-y divide-box-border">
            {founding.allowances.map((row) => (
                <li
                    key={row.id}
                    className="flex items-center justify-between gap-3 py-2"
                >
                    <div className="min-w-0 break-words">
                        <Text variant="small">
                            <strong>{row.name}</strong>
                        </Text>
                        <Text variant="supporting">
                            {row.remaining} TP left · {row.spent} of{" "}
                            {row.available} spent
                        </Text>
                    </div>
                    {founding.act === "finish" && row.equipHref && (
                        <ButtonLink
                            href={row.equipHref}
                            size="xs"
                            variant="default"
                            aria-label={"Equip " + row.name}
                        >
                            Equip
                        </ButtonLink>
                    )}
                </li>
            ))}
        </ul>
    );
}
