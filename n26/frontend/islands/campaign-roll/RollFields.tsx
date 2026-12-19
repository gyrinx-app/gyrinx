import { useEffect, useId, useRef } from "react";
import {
    CheckboxCardItem,
    Field,
    FieldErrors,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    Stack,
    Text,
    StatusText,
} from "../../ui";
import type { FormErrors } from "../../http/command";
import type { Prompt, Table } from "./roll";

export function initialRoll(page: Prompt | null) {
    return {
        table: page?.table ?? "",
        type: page?.assetType ?? "",
        gang: page?.gangId ?? "",
        request_key: page?.requestKey ?? "",
        revision:
            page?.tables.find((t) => t.value === page.table)?.revision ?? "",
        count: page?.count ? (page.rolled.value ? "1" : page.count.value) : "",
        rolled: page?.rolled.value ?? "",
        avoid_duplicates: page?.avoidDuplicates?.checked ? "on" : "",
    };
}
export type RollValues = ReturnType<typeof initialRoll>;

function preview(table: Table, rolled: string) {
    const face = table.faces[String(Number(rolled))];
    if (face === undefined)
        return "You cannot roll " + rolled + " on a " + table.die + ".";
    if (face === null) return "No entry covers this roll.";
    if (!face.available)
        return "No unclaimed " + face.name + " is available in the pool.";
    return "Preview: " + face.name + ".";
}

export function RollFields({
    page,
    values,
    errors,
    change,
    table,
    frozen,
}: {
    page: Prompt;
    values: RollValues;
    errors: FormErrors;
    table: Table;
    change: (field: keyof RollValues, value: string) => void;
    frozen: boolean;
}) {
    const description = useId();
    const countId = useId();
    const previewId = useId();
    const root = useRef<HTMLFieldSetElement>(null);
    const { rolled } = values;
    const duplicate = page.avoidDuplicates;
    const available = table.availableCount;
    useEffect(() => {
        const focused = page.focused;
        if (!focused) return;
        const form = root.current?.form;
        if (!form) return;
        const target = Array.from(form.elements).find((control) => {
            if (control instanceof HTMLButtonElement)
                return (
                    control.type ===
                        (focused === "cancel" ? "button" : "submit") &&
                    ["cancel", "submit"].includes(focused)
                );
            return (
                control instanceof HTMLInputElement &&
                (control.name === "table"
                    ? "table:" + control.value
                    : control.name) === focused
            );
        });
        // The dialog opens after its children mount. Focus can enter it then.
        if (target instanceof HTMLElement) queueMicrotask(() => target.focus());
    }, [page.focused]);
    return (
        <fieldset ref={root} disabled={frozen} className="contents">
            <FormSection boxed>
                {page.tables.length === 1 ? (
                    <Stack spacing="tight">
                        <input type="hidden" name="table" value={table.value} />
                        <Stack as="dl" spacing="tight">
                            <Text as="dt" variant="strong">
                                Table
                            </Text>
                            <Text as="dd" variant="body">
                                {table.label}{" "}
                                <Text as="span" variant="muted">
                                    · {table.die}
                                </Text>
                            </Text>
                        </Stack>
                        {!!errors.table?.length && (
                            <FieldErrors errors={errors.table} />
                        )}
                    </Stack>
                ) : (
                    <RadioCards
                        legend="Table"
                        errors={errors.table ?? []}
                        min="12rem"
                    >
                        {page.tables.map((option) => (
                            <RadioCard
                                key={option.value}
                                name="table"
                                value={option.value}
                                label={option.label}
                                description={
                                    option.die +
                                    (option.availableCount == null
                                        ? ""
                                        : " · " +
                                          option.availableCount +
                                          " available")
                                }
                                checked={table.value === option.value}
                                onChange={() => change("table", option.value)}
                            />
                        ))}
                    </RadioCards>
                )}
                {page.allocating && (
                    <StatusText>
                        {available === 0
                            ? "No unclaimed territories from this table in the pool."
                            : available === 1
                              ? "1 matching territory available in the pool."
                              : available +
                                " matching territories available in the pool."}
                    </StatusText>
                )}
                {page.count && (
                    <Field
                        label={page.count.label}
                        htmlFor={countId}
                        errors={errors.count}
                        description={
                            rolled
                                ? "Clear ‘Your own roll’ to roll more than one."
                                : page.count.helpText
                        }
                    >
                        <Input
                            id={countId}
                            name="count"
                            type="number"
                            inputMode="numeric"
                            min={1}
                            max={100}
                            required
                            value={values.count}
                            readOnly={!!rolled}
                            onChange={(event) =>
                                change("count", event.target.value)
                            }
                        />
                    </Field>
                )}
                {(available !== 0 || !!rolled || !!errors.rolled?.length) && (
                    <Field
                        label={page.rolled.label}
                        htmlFor={page.inputId}
                        errors={errors.rolled}
                        descriptionPlacement="before"
                        description={
                            <>
                                {page.rolled.helpText}{" "}
                                <span className="block">
                                    A {table.die} roll is {table.lowest} to{" "}
                                    {table.highest}.
                                </span>
                            </>
                        }
                    >
                        <Input
                            id={page.inputId}
                            name="rolled"
                            type="number"
                            min={1}
                            inputMode="numeric"
                            autoComplete="off"
                            value={rolled}
                            aria-describedby={
                                rolled && !errors.rolled?.length
                                    ? previewId
                                    : undefined
                            }
                            onChange={(event) =>
                                change("rolled", event.target.value)
                            }
                        />
                        {rolled && !errors.rolled?.length && (
                            <StatusText id={previewId}>
                                {preview(table, rolled)}
                            </StatusText>
                        )}
                    </Field>
                )}
                {duplicate && (
                    <Stack spacing="tight">
                        <CheckboxCardItem
                            name="avoid_duplicates"
                            value="on"
                            label={duplicate.label}
                            checked={!!values.avoid_duplicates}
                            disabled={!!rolled}
                            onCheckedChange={(value) =>
                                change("avoid_duplicates", value ? "on" : "")
                            }
                            describedBy={description}
                        />
                        <Text id={description} variant="supporting">
                            {rolled
                                ? "Your own roll is recorded as entered."
                                : duplicate.helpText}
                        </Text>
                        {!!errors.avoid_duplicates?.length && (
                            <FieldErrors errors={errors.avoid_duplicates} />
                        )}
                    </Stack>
                )}
            </FormSection>
        </fieldset>
    );
}
