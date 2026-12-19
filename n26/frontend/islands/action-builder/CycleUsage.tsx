import {
    CheckboxCard,
    Divider,
    Field,
    Input,
    NativeSelect,
    SectionHeading,
    Stack,
    Table,
    Text,
} from "../../ui";
import type { Draft } from "./ActionBuilder";

type CycleFields = Pick<
    Draft,
    "allowRepeatInCycle" | "warnSelectedFighterAction" | "cycleFighterLimit"
>;

export function canRepeat(draft: Draft) {
    return (
        draft.timing === "post_cycle" &&
        (draft.useMode === "free" || draft.useMode === "paid") &&
        (!draft.requiresEndedCycle ||
            !draft.outcomes.length ||
            draft.outcomes.some((o) => !o.additionalUse))
    );
}

export function CycleUsage({
    draft,
    labels,
    canWarn,
    update,
    setAdditional,
}: {
    draft: Draft;
    labels: string[];
    canWarn: boolean;
    update: (fields: Partial<CycleFields>) => void;
    setAdditional: (index: number, additional: boolean) => void;
}) {
    const sequence = draft.requiresEndedCycle;
    if (!sequence && !canRepeat(draft)) return null;
    return (
        <>
            <Divider />
            <Stack spacing="roomy">
                <Stack spacing="tight">
                    <SectionHeading level={3} variant="strong">
                        Cycle rules
                    </SectionHeading>
                    <Text variant="supporting">
                        Players can continue after a warning. Any price still
                        applies.
                    </Text>
                </Stack>
                {sequence && draft.outcomes.length > 0 && (
                    <Stack spacing="compact">
                        <Table hover={false} className="table-fixed">
                            <caption className="sr-only">
                                Cycle allowance by outcome
                            </caption>
                            <thead>
                                <tr>
                                    <th scope="col" className="w-2/5">
                                        Outcome
                                    </th>
                                    <th scope="col">Cycle allowance</th>
                                </tr>
                            </thead>
                            <tbody>
                                {draft.outcomes.map((outcome, index) => (
                                    <tr key={index}>
                                        <th scope="row">
                                            <Text
                                                as="span"
                                                variant="strong"
                                                className="whitespace-normal wrap-anywhere"
                                            >
                                                {labels[index]}
                                            </Text>
                                        </th>
                                        <td>
                                            <NativeSelect
                                                controlSize="sm"
                                                aria-label={`Cycle allowance for ${labels[index]}`}
                                                value={
                                                    outcome.additionalUse
                                                        ? "additional"
                                                        : "ordinary"
                                                }
                                                onChange={(event) =>
                                                    setAdditional(
                                                        index,
                                                        event.target.value ===
                                                            "additional",
                                                    )
                                                }
                                            >
                                                <option value="ordinary">
                                                    Ordinary
                                                </option>
                                                <option value="additional">
                                                    Additional
                                                </option>
                                            </NativeSelect>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                        <Text variant="supporting">
                            Each additional use is available once per fighter
                            per cycle. It leaves their ordinary action free.
                        </Text>
                    </Stack>
                )}
                {canRepeat(draft) && (
                    <CheckboxCard
                        wrap
                        label="May repeat this action"
                        description="A different ordinary action still prompts a warning."
                        checked={draft.allowRepeatInCycle}
                        onCheckedChange={(allowRepeatInCycle) =>
                            update({ allowRepeatInCycle })
                        }
                    />
                )}
                {canWarn && (
                    <CheckboxCard
                        wrap
                        label="Selected fighter gives up their action"
                        description="Warn if they also act this cycle, in either order."
                        checked={draft.warnSelectedFighterAction}
                        onCheckedChange={(warnSelectedFighterAction) =>
                            update({ warnSelectedFighterAction })
                        }
                    />
                )}
                {sequence && (
                    <Field
                        label="Fighters per gang per cycle"
                        htmlFor="cycle-fighter-limit"
                        description="Count each fighter once, even if they repeat the action. Leave blank for no limit."
                    >
                        <Input
                            id="cycle-fighter-limit"
                            type="number"
                            min="0"
                            placeholder="No limit"
                            className="max-w-36"
                            value={draft.cycleFighterLimit}
                            onChange={(event) =>
                                update({
                                    cycleFighterLimit: event.target.value,
                                })
                            }
                        />
                    </Field>
                )}
            </Stack>
        </>
    );
}

export function UsageSummary({
    draft,
    price,
    canWarn,
}: {
    draft: Draft;
    price: string;
    canWarn: boolean;
}) {
    const limit = draft.cycleFighterLimit;
    const entries = [
        [
            draft.useMode === "paid" || draft.useMode === "free"
                ? "Price"
                : "Earned use",
            draft.useMode === "paid"
                ? price
                    ? `Pay ${price} each time`
                    : "Price not set"
                : price,
        ],
    ];
    if (canRepeat(draft))
        entries.push([
            "Repeat use",
            draft.allowRepeatInCycle
                ? "May repeat this action"
                : "Normally once per cycle",
        ]);
    if (draft.requiresEndedCycle)
        entries.push([
            "Gang limit",
            limit === ""
                ? "No limit"
                : `${limit} ${Number(limit) === 1 ? "fighter" : "fighters"} per cycle`,
        ]);
    if (canWarn)
        entries.push([
            "Selected fighter",
            draft.warnSelectedFighterAction
                ? "Gives up their action"
                : "Keeps their action",
        ]);
    return (
        <Stack spacing="compact">
            <SectionHeading level={3} variant="summary">
                Usage
            </SectionHeading>
            <Table hover={false} className="table-fixed">
                <tbody>
                    {entries.map(([label, value]) => (
                        <tr key={label}>
                            <th className="w-2/5" scope="row">
                                <span className="whitespace-normal">
                                    {label}
                                </span>
                            </th>
                            <td>
                                <span className="whitespace-normal wrap-anywhere">
                                    {value}
                                </span>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </Table>
        </Stack>
    );
}
