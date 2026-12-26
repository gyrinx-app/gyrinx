import {
    Alert,
    Button,
    Checkbox,
    Field,
    InlineGroup,
    Input,
    NativeSelect,
    SectionHeading,
    Stack,
    Text,
    Textarea,
} from "../../ui";
import { value, type ReportDisplay } from "./types";
import type { Draft } from "./useReportDraft";

type Actions = NonNullable<ReportDisplay["gangActions"]>;

function field(form: Draft, key: string) {
    const id = `action-${key}`;
    return {
        id,
        name: id,
        value: value(form, id),
        onChange: (
            event: React.ChangeEvent<
                HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement
            >,
        ) => form.change(id, event.currentTarget.value),
    };
}

function Roll({
    form,
    id,
    count,
    sides,
}: {
    form: Draft;
    id: string;
    count: number;
    sides: number;
}) {
    const mode = field(form, `${id}-mode`);
    const intent = `report-roll:${id}`;
    const label = `${count === 1 ? "" : count}D${sides}`;
    const valid =
        Number.isInteger(count) &&
        count > 0 &&
        count <= 6 &&
        Number.isInteger(sides) &&
        sides >= 2 &&
        sides <= 100;
    return (
        <Stack spacing="tight">
            <InlineGroup variant="stretch">
                {mode.value !== "roll" && (
                    <Button
                        size="sm"
                        disabled={!!form.pending || !valid}
                        busy={form.pending === intent}
                        onClick={() => void form.send(intent)}
                    >
                        Roll {valid ? label + " " : ""}in Gyrinx
                    </Button>
                )}
                {mode.value !== "record" && (
                    <Button
                        size="sm"
                        disabled={!!form.pending || !valid}
                        onClick={() => form.change(mode.name, "record")}
                    >
                        Record my roll
                    </Button>
                )}
                {(mode.value === "roll" || mode.value === "record") && (
                    <Button
                        size="sm"
                        disabled={!!form.pending}
                        onClick={() => {
                            form.change(mode.name, "");
                            for (
                                let i = 1;
                                i <= (id === "other" ? 6 : count);
                                i++
                            )
                                form.change(`action-${id}-${i}`, "");
                            form.change(`action-${id}-proof`, "");
                        }}
                    >
                        Clear roll
                    </Button>
                )}
            </InlineGroup>
            {mode.value === "record" && valid && (
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {Array.from({ length: count }, (_, index) => {
                        const die = field(form, `${id}-${index + 1}`);
                        return (
                            <Field
                                key={die.name}
                                label={
                                    count === 1
                                        ? label
                                        : `D${sides} · Die ${index + 1}`
                                }
                                htmlFor={die.id}
                            >
                                <NativeSelect {...die} controlSize="lg">
                                    <option value="">Choose a face</option>
                                    {Array.from({ length: sides }, (_, n) => (
                                        <option value={n + 1} key={n}>
                                            {n + 1}
                                        </option>
                                    ))}
                                </NativeSelect>
                            </Field>
                        );
                    })}
                </div>
            )}
        </Stack>
    );
}

function GrantedAction({
    form,
    item,
}: {
    form: Draft;
    item: Actions["items"][number];
}) {
    const mode = field(form, `${item.id}-mode`);
    const target = field(form, `${item.id}-target`);
    const intent = `report-draw:${item.id}`;
    const skipped = item.optional && mode.value === "skip";
    return (
        <Stack spacing="tight" as="section" aria-label={item.name}>
            <SectionHeading level={4} variant="compact">
                {item.name}
            </SectionHeading>
            {item.active && item.optional && (
                <InlineGroup variant="stretch">
                    {!item.count && (
                        <Button
                            size="sm"
                            aria-pressed={mode.value === "apply"}
                            disabled={!!form.pending}
                            onClick={() => form.change(mode.name, "apply")}
                        >
                            Apply
                        </Button>
                    )}
                    <Button
                        size="sm"
                        disabled={!!form.pending}
                        onClick={() =>
                            form.change(mode.name, skipped ? "" : "skip")
                        }
                    >
                        {skipped ? "Undo skip" : "Skip"}
                    </Button>
                </InlineGroup>
            )}
            {item.active && !skipped && item.targets.length > 0 && (
                <div className="flex flex-wrap items-end gap-3">
                    <Button
                        size="sm"
                        disabled={!!form.pending}
                        busy={form.pending === intent}
                        onClick={() => void form.send(intent)}
                    >
                        Draw a fighter in Gyrinx
                    </Button>
                    <Field label="Fighter drawn" htmlFor={target.id}>
                        <NativeSelect
                            {...target}
                            controlSize="lg"
                            onChange={(event) => {
                                form.change(`action-${item.id}-draw`, "");
                                target.onChange(event);
                            }}
                        >
                            <option value="">Record your draw</option>
                            {item.targets.map((option) => (
                                <option value={option.value} key={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                </div>
            )}
            {item.active && !skipped && item.count > 0 && (
                <Roll
                    form={form}
                    id={item.id}
                    count={item.count}
                    sides={item.sides}
                />
            )}
            {item.summary && !form.dirty && (
                <Text variant="small">{item.summary}</Text>
            )}
            {item.error && form.showErrors && (
                <Alert tone="error" dismissible={false}>
                    {item.error}
                </Alert>
            )}
        </Stack>
    );
}

function OtherResult({ form, actions }: { form: Draft; actions: Actions }) {
    const name = field(form, "other-rule");
    const note = field(form, "other-note");
    const count = field(form, "other-count");
    const sides = field(form, "other-sides");
    const rolled = field(form, "other-mode").value === "roll";
    return (
        <details
            open={
                name.value ||
                note.value ||
                actions.otherError ||
                actions.otherSummary
                    ? true
                    : undefined
            }
        >
            <summary className="cursor-pointer py-2">
                <Text variant="strong" as="span">
                    Other roll or result
                </Text>
            </summary>
            <Stack>
                <Text variant="supporting">
                    Use 1 to 6 dice with 2 to 100 sides, or record a ruling as a
                    note. Apply any changes to your gang yourself.
                </Text>
                <Field label="Rule name" htmlFor={name.id}>
                    <Input {...name} maxLength={120} controlSize="lg" />
                </Field>
                <div className="grid grid-cols-2 gap-3">
                    <Field label="Number of dice" htmlFor={count.id}>
                        <Input
                            {...count}
                            type="number"
                            inputMode="numeric"
                            min={1}
                            max={6}
                            disabled={rolled}
                            controlSize="lg"
                        />
                    </Field>
                    <Field label="Sides per die" htmlFor={sides.id}>
                        <Input
                            {...sides}
                            type="number"
                            inputMode="numeric"
                            min={2}
                            max={100}
                            disabled={rolled}
                            controlSize="lg"
                        />
                    </Field>
                </div>
                <Roll
                    form={form}
                    id="other"
                    count={Number(count.value)}
                    sides={Number(sides.value)}
                />
                <Field label="Result or ruling" htmlFor={note.id}>
                    <Textarea {...note} rows={3} maxLength={1000} />
                </Field>
                {actions.otherSummary && !form.dirty && (
                    <Text
                        variant="small"
                        className="wrap-anywhere whitespace-pre-wrap"
                    >
                        {actions.otherSummary}
                    </Text>
                )}
                {actions.otherError && form.showErrors && (
                    <Alert tone="error" dismissible={false}>
                        {actions.otherError}
                    </Alert>
                )}
            </Stack>
        </details>
    );
}

export function ReportActions({
    form,
    actions,
}: {
    form: Draft;
    actions: Actions;
}) {
    // Hide the previous agreement's reminders while a new choice saves.
    const wrapUp =
        actions.history?.options.length &&
        actions.fields.agreement !== value(form, "action-agreement")
            ? []
            : (actions.history?.wrapUp ?? []);
    return (
        <Stack>
            {actions.history && (
                <Stack spacing="tight">
                    {actions.history.options.length > 0 ? (
                        <>
                            <Field
                                label="Which Alliance was active at the battle?"
                                htmlFor="action-agreement"
                            >
                                <NativeSelect
                                    {...field(form, "agreement")}
                                    controlSize="lg"
                                >
                                    <option value="">Choose an Alliance</option>
                                    {actions.history.options.map((option) => (
                                        <option
                                            value={option.value}
                                            key={option.value}
                                        >
                                            {option.label}
                                        </option>
                                    ))}
                                </NativeSelect>
                            </Field>
                            <Text variant="supporting">
                                The gang changed its Alliance on this date.
                                Confirm who was allied when the battle ended.
                            </Text>
                        </>
                    ) : (
                        <SectionHeading level={3}>
                            Alliance at battle · {actions.history.name}
                        </SectionHeading>
                    )}
                    {actions.history.members.length > 0 && (
                        <Text variant="supporting">
                            Check which former delegates took part. Their
                            original cards stay in history.
                        </Text>
                    )}
                    {actions.history.members.map((member) => {
                        const input = field(form, `member-${member.value}`);
                        return (
                            <label
                                key={member.value}
                                className="flex min-h-11 items-center gap-3"
                            >
                                <Checkbox
                                    id={input.id}
                                    name={input.name}
                                    checked={input.value === "yes"}
                                    onChange={(event) =>
                                        form.change(
                                            input.name,
                                            event.currentTarget.checked
                                                ? "yes"
                                                : "",
                                        )
                                    }
                                />
                                <Text variant="small" as="span">
                                    {member.label} took part
                                </Text>
                            </label>
                        );
                    })}
                </Stack>
            )}
            {actions.items.length > 0 && (
                <SectionHeading level={3}>Gang actions</SectionHeading>
            )}
            {actions.askResult && (
                <Field label="Battle result" htmlFor="action-result">
                    <NativeSelect
                        {...field(form, "result")}
                        controlSize="lg"
                        disabled={actions.resultLocked}
                    >
                        <option value="unknown">Unknown</option>
                        <option value="won">Won</option>
                        <option value="lost">Lost</option>
                        <option value="draw">Draw</option>
                    </NativeSelect>
                </Field>
            )}
            {actions.askEnemy && (
                <Field
                    label="Did an enemy leader go Out of Action?"
                    htmlFor="action-enemy"
                >
                    <NativeSelect {...field(form, "enemy")} controlSize="lg">
                        <option value="">Choose an answer</option>
                        <option value="yes">Yes</option>
                        <option value="no">No</option>
                        <option value="unknown">Unknown</option>
                    </NativeSelect>
                </Field>
            )}
            {actions.items.map((item) => (
                <GrantedAction form={form} item={item} key={item.id} />
            ))}
            {wrapUp.length > 0 && (
                <Stack spacing="tight">
                    <SectionHeading level={3}>Wrap-up reminders</SectionHeading>
                    {wrapUp.map((rule, index) => (
                        <Alert
                            key={index}
                            tone="info"
                            title={rule.title}
                            dismissible={false}
                        >
                            {rule.summary}
                        </Alert>
                    ))}
                </Stack>
            )}
            <OtherResult form={form} actions={actions} />
        </Stack>
    );
}
