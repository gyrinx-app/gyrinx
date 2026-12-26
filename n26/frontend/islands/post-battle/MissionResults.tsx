import {
    Stack,
    SectionHeading,
    Text,
    Button,
    Field,
    Icon,
    Input,
} from "../../ui";
import { Counters } from "./Counters";
import { ReportActions } from "./ReportActions";
import { value } from "./types";
import type { Draft } from "./useReportDraft";
export function MissionResults({ form }: { form: Draft }) {
    const d = form.display;
    const credits = d.mission.creditLines.reduce((total, line) => {
        const amount = Number(value(form, `credit-${line.id}-amount`) || 0);
        return total + (Number.isInteger(amount) && amount >= 0 ? amount : 0);
    }, 0);
    return (
        <fieldset className="min-w-0 scroll-mt-24 space-y-6 border border-box-border bg-surface p-4 sm:p-5">
            <legend className="sr-only">Mission results</legend>
            <div>
                <SectionHeading level={2}>Mission results</SectionHeading>
                <Text variant="supporting" className="mt-1">
                    Enter the credits the gang gained and any change to its
                    counters.
                </Text>
            </div>
            {d.territory && (
                <section
                    className="space-y-2 border border-box-border bg-ink-100 p-4 dark:bg-ink-900"
                    aria-labelledby="territory-result-heading"
                >
                    <SectionHeading
                        level={3}
                        variant="supporting-label"
                        id="territory-result-heading"
                    >
                        {d.territory.heading}
                    </SectionHeading>
                    <Text variant="prominent">{d.territory.name}</Text>
                    <Text variant="small">{d.territory.outcome}</Text>
                    {d.territory.currentHolder && (
                        <Text variant="supporting">
                            {d.territory.currentHolder}
                        </Text>
                    )}
                    <Text variant="caption" className="flex items-center gap-2">
                        {d.territory.applied && (
                            <Icon
                                name="check-check"
                                className="size-4 shrink-0"
                            />
                        )}
                        {d.territory.note}
                    </Text>
                </section>
            )}
            <Stack>
                <SectionHeading level={3} id="credits-heading">
                    Credits
                </SectionHeading>
                <Stack as="ul" aria-labelledby="credits-heading">
                    {d.mission.creditLines.map((line) => (
                        <li
                            key={line.id}
                            className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-3 border-b border-box-border pb-3 last:border-0 last:pb-0 sm:grid-cols-[8rem_minmax(0,1fr)_auto]"
                        >
                            <Text as="div" variant="small">
                                <Field
                                    label="Amount"
                                    htmlFor={`credit-${line.id}-amount`}
                                    errors={form.issues.messages.get(
                                        `credit-${line.id}-amount`,
                                    )}
                                >
                                    <Input
                                        id={`credit-${line.id}-amount`}
                                        name={`credit-${line.id}-amount`}
                                        type="number"
                                        min="0"
                                        inputMode="numeric"
                                        controlSize="lg"
                                        value={value(
                                            form,
                                            `credit-${line.id}-amount`,
                                        )}
                                        onChange={(event) =>
                                            form.change(
                                                `credit-${line.id}-amount`,
                                                event.currentTarget.value,
                                            )
                                        }
                                    />
                                </Field>
                            </Text>
                            <Text
                                as="div"
                                variant="small"
                                className="col-span-2 sm:col-span-1"
                            >
                                <Field
                                    label="Reason"
                                    htmlFor={`credit-${line.id}-reason`}
                                    errors={form.issues.messages.get(
                                        `credit-${line.id}-reason`,
                                    )}
                                >
                                    <Input
                                        id={`credit-${line.id}-reason`}
                                        name={`credit-${line.id}-reason`}
                                        maxLength={255}
                                        placeholder="e.g. Scenario reward"
                                        controlSize="lg"
                                        value={value(
                                            form,
                                            `credit-${line.id}-reason`,
                                        )}
                                        onChange={(event) =>
                                            form.change(
                                                `credit-${line.id}-reason`,
                                                event.currentTarget.value,
                                            )
                                        }
                                    />
                                </Field>
                            </Text>
                            <Button
                                size="sm"
                                aria-label={line.removeLabel}
                                className="col-start-2 row-start-1 mt-6 h-12 sm:col-start-3"
                                disabled={!!form.pending}
                                busy={
                                    form.pending ===
                                    `remove-credit-line:${line.id}`
                                }
                                onClick={() =>
                                    void form.send(
                                        `remove-credit-line:${line.id}`,
                                    )
                                }
                            >
                                <Icon name="x" className="size-4" />
                            </Button>
                        </li>
                    ))}
                </Stack>
                {d.mission.canAddLine && (
                    <Button
                        size="sm"
                        disabled={!!form.pending}
                        busy={form.pending === "add-credit-line"}
                        onClick={() => void form.send("add-credit-line")}
                    >
                        <span className="inline-flex items-center gap-2">
                            <Icon name="plus" className="size-4" />
                            Add credit source
                        </span>
                    </Button>
                )}
                <Text
                    as="div"
                    variant="small"
                    className="flex items-baseline justify-between gap-3 border-t border-box-border pt-3"
                >
                    <Text variant="muted">
                        {d.gangActions?.items.length
                            ? "Battle earnings"
                            : "Credits from this battle"}
                    </Text>
                    <Text variant="section" className="tabular-nums">
                        {credits > 0 ? "+" : ""}
                        {credits}¢
                    </Text>
                </Text>
            </Stack>
            {d.gangActions && (
                <ReportActions form={form} actions={d.gangActions} />
            )}
            {d.mission.counters.length > 0 && (
                <Stack>
                    <SectionHeading level={3}>Gang counters</SectionHeading>
                    <Counters
                        rows={d.mission.counters}
                        effects={d.mission.counterEffects}
                        steps={false}
                        form={form}
                    />
                </Stack>
            )}
        </fieldset>
    );
}
