import {
    Stack,
    SectionHeading,
    Text,
    Badge,
    Button,
    Checkbox,
    Field,
    HelpPopover,
    Input,
    Link,
    NativeSelect,
    Textarea,
} from "../../ui";
import { Counters } from "./Counters";
import { value, type ReportModel } from "./types";
import type { Draft } from "./useReportDraft";
export function ModelResults({
    model,
    form,
}: {
    model: ReportModel;
    form: Draft;
}) {
    const p = model.prefix;
    return (
        <fieldset
            id={`result-${model.id}`}
            className="min-w-0 scroll-mt-24 border border-box-border bg-surface p-4 sm:p-5"
        >
            <legend className="sr-only">{model.name}</legend>
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                <div className="min-w-0">
                    <SectionHeading
                        level={3}
                        variant="model"
                        className="flex min-w-0 flex-wrap items-center gap-2"
                    >
                        <span className="min-w-0">{model.name}</span>
                        <Badge
                            color={
                                model.statusColour as "ink" | "amber" | "red"
                            }
                        >
                            <span className="sr-only">Status: </span>
                            {model.statusLabel}
                        </Badge>
                    </SectionHeading>
                    {model.profileName && (
                        <Text variant="supporting" className="mt-1">
                            {model.profileName}
                        </Text>
                    )}
                    {model.ownedBy && (
                        <Text variant="supporting" className="mt-1">
                            Owned by {model.ownedBy}
                        </Text>
                    )}
                </div>
                <Text
                    as="label"
                    variant="small-label"
                    className="flex min-h-11 items-center gap-3"
                    htmlFor={`${p}-participated`}
                >
                    <Checkbox
                        id={`${p}-participated`}
                        name={`${p}-participated`}
                        className="size-5!"
                        checked={value(form, `${p}-participated`) === "on"}
                        onChange={(event) =>
                            form.change(
                                `${p}-participated`,
                                event.currentTarget.checked ? "on" : [],
                            )
                        }
                        aria-label={`${model.name} took part`}
                    />
                    Took part
                </Text>
            </div>
            {form.showErrors && model.errors.length > 0 && (
                <Text
                    as="ul"
                    variant="small-error"
                    id={`${p}-errors`}
                    className="mt-3 list-disc space-y-1 pl-5"
                >
                    {model.errors.map((error) => (
                        <li key={error}>{error}</li>
                    ))}
                </Text>
            )}
            <div className="mt-4 max-w-xl space-y-4">
                <Stack spacing="roomy">
                    <Field
                        label="XP gained"
                        htmlFor={`${p}-xp`}
                        description={
                            model.xpAvailable
                                ? `Current XP: ${model.xpBefore}`
                                : undefined
                        }
                    >
                        {model.xpAvailable ? (
                            <Input
                                id={`${p}-xp`}
                                name={`${p}-xp`}
                                type="number"
                                min="0"
                                inputMode="numeric"
                                controlSize="lg"
                                value={value(form, `${p}-xp`)}
                                onChange={(event) =>
                                    form.change(
                                        `${p}-xp`,
                                        event.currentTarget.value,
                                    )
                                }
                            />
                        ) : (
                            <HelpPopover
                                label={`Why ${model.name} cannot take XP`}
                            >
                                <p>{model.xpHelp}</p>
                            </HelpPopover>
                        )}
                    </Field>
                    <div id={`${p}-xp-help`}>
                        {form.showErrors && model.errors.length > 0 && (
                            <Link
                                tone="danger"
                                href={`#${p}-errors`}
                                className="block"
                            >
                                <Text
                                    as="span"
                                    variant="fine"
                                    className="underline"
                                >
                                    Check this model's results
                                </Text>
                            </Link>
                        )}
                    </div>
                    {model.counters.length > 0 && (
                        <div className="space-y-1.5">
                            <SectionHeading level={4} variant="step">
                                Counters
                            </SectionHeading>
                            <Counters
                                rows={model.counters}
                                effects={model.counterEffects}
                                steps
                                form={form}
                            />
                        </div>
                    )}
                </Stack>
                <Stack spacing="roomy">
                    {model.effects.map((effect) => (
                        <Stack key={effect.id}>
                            {effect.retainedChoices.length > 0 && (
                                <Text
                                    as="div"
                                    variant="small"
                                    className="space-y-2"
                                >
                                    <p>
                                        Some saved choices no longer fit this
                                        result. Reset its choices, then choose
                                        again.
                                    </p>
                                    <Button
                                        size="sm"
                                        busy={
                                            form.pending ===
                                            `clear-choices:${effect.id}`
                                        }
                                        onClick={() =>
                                            void form.send(
                                                `clear-choices:${effect.id}`,
                                            )
                                        }
                                        disabled={!!form.pending}
                                    >
                                        Reset choices
                                    </Button>
                                </Text>
                            )}
                            <Field
                                label={effect.label}
                                htmlFor={`effect-${effect.id}-pick`}
                            >
                                <NativeSelect
                                    id={`effect-${effect.id}-pick`}
                                    name={`effect-${effect.id}-pick`}
                                    controlSize="lg"
                                    value={value(
                                        form,
                                        `effect-${effect.id}-pick`,
                                    )}
                                    onChange={(event) =>
                                        form.change(
                                            `effect-${effect.id}-pick`,
                                            event.currentTarget.value,
                                        )
                                    }
                                >
                                    <option value="">Choose a result</option>
                                    {effect.retainedOption && (
                                        <option value={effect.selected}>
                                            {effect.name}
                                        </option>
                                    )}
                                    {model.effectGroups.map((group) => (
                                        <optgroup
                                            key={group.label}
                                            label={group.label}
                                        >
                                            {group.options.map((option) => (
                                                <option
                                                    key={option.value}
                                                    value={option.value}
                                                >
                                                    {option.label}
                                                </option>
                                            ))}
                                        </optgroup>
                                    ))}
                                </NativeSelect>
                            </Field>
                            {effect.questions.map((question, index) => (
                                <Field
                                    key={question.key}
                                    label={question.label}
                                    htmlFor={`effect-${effect.id}-choice-${index + 1}`}
                                >
                                    <NativeSelect
                                        id={`effect-${effect.id}-choice-${index + 1}`}
                                        name={`effect-${effect.id}-choice-${question.key}`}
                                        controlSize="lg"
                                        multiple={question.multiple}
                                        value={
                                            question.multiple
                                                ? form.draft.getAll(
                                                      `effect-${effect.id}-choice-${question.key}`,
                                                  )
                                                : value(
                                                      form,
                                                      `effect-${effect.id}-choice-${question.key}`,
                                                  )
                                        }
                                        onChange={(event) =>
                                            form.change(
                                                `effect-${effect.id}-choice-${question.key}`,
                                                [
                                                    ...event.currentTarget
                                                        .selectedOptions,
                                                ].map((option) => option.value),
                                            )
                                        }
                                    >
                                        {!question.multiple && (
                                            <option value="">
                                                {question.required
                                                    ? "Choose an option"
                                                    : "None"}
                                            </option>
                                        )}
                                        {question.options.map((option) => (
                                            <option
                                                key={option.value}
                                                value={option.value}
                                            >
                                                {option.label}
                                            </option>
                                        ))}
                                    </NativeSelect>
                                </Field>
                            ))}
                            <Button
                                size="sm"
                                variant="ghost"
                                aria-label={`Remove ${effect.label}`}
                                disabled={!!form.pending}
                                busy={
                                    form.pending ===
                                    `remove-effect:${effect.id}`
                                }
                                onClick={() =>
                                    void form.send(`remove-effect:${effect.id}`)
                                }
                            >
                                Remove
                            </Button>
                        </Stack>
                    ))}
                    {model.addEffectLabel ? (
                        <Button
                            size="sm"
                            disabled={!!form.pending}
                            busy={form.pending === `add-effect:${model.id}`}
                            onClick={() =>
                                void form.send(`add-effect:${model.id}`)
                            }
                        >
                            {model.addEffectLabel}
                        </Button>
                    ) : (
                        <Text variant="supporting">
                            This model has no injury or damage table.
                        </Text>
                    )}
                    <Field
                        label="Final status"
                        htmlFor={`${p}-status`}
                        errors={
                            model.statusConflict ? [model.statusConflict] : []
                        }
                    >
                        <NativeSelect
                            id={`${p}-status`}
                            name={`${p}-status`}
                            controlSize="lg"
                            value={value(form, `${p}-status`)}
                            onChange={(event) =>
                                form.change(
                                    `${p}-status`,
                                    event.currentTarget.value,
                                )
                            }
                        >
                            <option value="">
                                Set from its current status and results
                            </option>
                            {model.statusOptions.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                    {!model.statusConflict && model.statusChanges && (
                        <Text
                            variant="small"
                            className="flex flex-wrap items-center gap-2"
                        >
                            After this battle:{" "}
                            <Badge
                                color={
                                    model.finalStatusColour as
                                        "ink" | "amber" | "red"
                                }
                            >
                                {model.finalStatusLabel}
                            </Badge>
                        </Text>
                    )}
                    {model.equipmentApplies ? (
                        <>
                            <Field
                                label={model.equipmentLabel}
                                htmlFor={`${p}-equipment`}
                            >
                                <NativeSelect
                                    id={`${p}-equipment`}
                                    name={`${p}-equipment`}
                                    controlSize="lg"
                                    value={value(form, `${p}-equipment`)}
                                    onChange={(event) =>
                                        form.change(
                                            `${p}-equipment`,
                                            event.currentTarget.value,
                                        )
                                    }
                                >
                                    <option value="keep">
                                        Leave with the model
                                    </option>
                                    <option value="stash">
                                        Move equipment to the stash
                                    </option>
                                    <option value="lost">
                                        Mark equipment lost
                                    </option>
                                </NativeSelect>
                            </Field>
                            {model.equipmentChanged && (
                                <>
                                    <Text variant="small">
                                        {model.equipmentDisposition === "stash"
                                            ? "Moves to the stash"
                                            : "Marked lost"}
                                        :{" "}
                                        {model.equipmentNames.join(", ") ||
                                            "No equipment"}
                                        .
                                    </Text>
                                    {model.equipmentExclusions.length > 0 && (
                                        <Text variant="supporting">
                                            Stays with the model:{" "}
                                            {model.equipmentExclusions.join(
                                                ", ",
                                            )}
                                            .
                                        </Text>
                                    )}
                                </>
                            )}
                            <Text variant="caption">
                                Equipment moved or marked lost cannot be
                                restored by correcting this report.
                            </Text>
                        </>
                    ) : (
                        <Text variant="supporting">
                            You can move equipment or mark it lost only when
                            this model is dead or destroyed.
                        </Text>
                    )}
                </Stack>
            </div>
            <div className="mt-5 space-y-1.5">
                <Field
                    label={model.noteLabel}
                    htmlFor={`${p}-note`}
                    description={model.noteHelp}
                >
                    <Textarea
                        id={`${p}-note`}
                        name={`${p}-note`}
                        maxLength={model.noteLimit}
                        className="min-h-20"
                        value={value(form, `${p}-note`)}
                        onChange={(event) =>
                            form.change(`${p}-note`, event.currentTarget.value)
                        }
                    />
                </Field>
            </div>
        </fieldset>
    );
}
