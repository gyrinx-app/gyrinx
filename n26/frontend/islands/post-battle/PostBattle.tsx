import { useEffect, useLayoutEffect, useRef } from "react";
import { followReportLink } from "./readReport";
import {
    Stack,
    StatusText,
    Text,
    SectionHeading,
    ActionBar,
    Alert,
    Breadcrumbs,
    Button,
    Checkbox,
    FormActions,
    InlineGroup,
    Icon,
    Link,
    Spinner,
    WorkflowLayout,
    SplitRow,
} from "../../ui";
import { ModelResults } from "./ModelResults";
import { DelegationInjury } from "./DelegationInjury";
import { MissionResults } from "./MissionResults";
import { value, type PostBattleProps } from "./types";
import { useReportDraft } from "./useReportDraft";
export type { PostBattleProps } from "./types";
export function PostBattle(props: PostBattleProps) {
    const form = useReportDraft(props);
    const d = form.display;
    const dock = useRef<HTMLDivElement>(null);
    const blocked =
        !!form.pending || form.uncertain || (form.dirty && !form.conflict);
    const { onBlocked } = props;
    useLayoutEffect(() => onBlocked?.(blocked), [blocked, onBlocked]);
    const { summary: issues, count, messages } = form.issues;
    const participationError = messages.get("participation_confirmed")?.[0];
    useEffect(() => {
        if (!dock.current) return;
        const measure = () =>
            document.documentElement.style.setProperty(
                "--n26-battle-actions-height",
                `${dock.current?.getBoundingClientRect().height || 0}px`,
            );
        measure();
        const observer = new ResizeObserver(measure);
        observer.observe(dock.current);
        return () => {
            observer.disconnect();
            document.documentElement.style.removeProperty(
                "--n26-battle-actions-height",
            );
        };
    }, []);
    const selected = d.models.filter(
        (model) => value(form, `${model.prefix}-participated`) === "on",
    );
    const eligible = selected.filter((model) => model.xpAvailable);
    const toolbarLabel = (count: number, one: string, many: string) =>
        (count === 1 ? one : many).replace("{n}", String(count));
    const bulk = (amount: number) => {
        for (const model of eligible) {
            const number = Number(value(form, `${model.prefix}-xp`) || 0);
            if (!Number.isInteger(number)) return;
        }
        for (const model of eligible)
            form.change(
                `${model.prefix}-xp`,
                String(
                    Math.max(
                        0,
                        Number(value(form, `${model.prefix}-xp`) || 0) + amount,
                    ),
                ),
            );
    };
    const validXp = eligible.every((model) =>
        Number.isInteger(Number(value(form, `${model.prefix}-xp`) || 0)),
    );
    return (
        <div data-busy="off">
            <WorkflowLayout
                footer={null}
                fullWidth
                title={d.title}
                headingRef={props.headingRef}
                lead={d.lead}
                breadcrumb={<Breadcrumbs items={d.breadcrumbs} />}
                actions={
                    <StatusText
                        variant="supporting"

                        className="inline-flex min-w-44 items-center justify-start sm:justify-end gap-2"
                    >
                        <span className="inline-flex size-4">
                            {form.pending && <Spinner label="Saving draft" />}
                        </span>
                        {form.uncertain
                            ? "Save unconfirmed"
                            : form.dirty
                              ? "Unsaved changes"
                              : `Draft saved ${d.savedAt}`}
                    </StatusText>
                }
            >
                <Stack
                    ref={form.form}
                    method="post"
                    action={props.action}
                    id="post-battle-form"
                    noValidate
                    onSubmit={(event) => {
                        event.preventDefault();
                        void form.send("save");
                    }}
                    spacing="spacious"
                    as="form"
                    data-busy="off"
                >
                    {props.messages.map((message, index) => (
                        <Alert
                            key={index}
                            tone={
                                message.level >= 40
                                    ? "error"
                                    : message.level >= 30
                                      ? "warning"
                                      : message.level >= 25
                                        ? "success"
                                        : "info"
                            }
                        >
                            {message.text}
                        </Alert>
                    ))}
                    {d.correcting && !d.applied && (
                        <div className="border border-box-border bg-surface p-4">
                            <Text variant="strong">
                                Correcting recorded results
                            </Text>
                            <Text variant="supporting" className="mt-1">
                                Enter the corrected awards for this battle. Only
                                the difference from the previous report is
                                applied to today's totals.
                            </Text>
                            <Link
                                className="mt-2 inline-block"
                                href={d.receiptHref}
                                aria-disabled={blocked || undefined}
                                onClick={(event) =>
                                    followReportLink(event, props.onRead)
                                }
                            >
                                <Text as="span" variant="small">
                                    View recorded results
                                </Text>
                            </Link>
                        </div>
                    )}
                    {(form.notice || form.conflict || issues.length > 0) && (
                        <div ref={form.summary} tabIndex={-1}>
                            <Alert tone="error" dismissible={false}>
                                <SectionHeading level={2} variant="strong">
                                    Check these results
                                </SectionHeading>
                                {form.notice &&
                                    form.notice !== d.errors.join(" ") && (
                                        <p>{form.notice}</p>
                                    )}
                                {issues.length > 0 && (
                                    <ul className="mt-2 list-disc space-y-1 pl-5">
                                        {issues.map((error) => (
                                            <li key={error}>{error}</li>
                                        ))}
                                    </ul>
                                )}
                                {form.offerRecovery &&
                                    form.notice &&
                                    !form.conflict && (
                                        <div className="mt-3 flex flex-wrap gap-2">
                                            {form.uncertain && (
                                                <Button
                                                    busy={!!form.pending}
                                                    disabled={!!form.pending}
                                                    onClick={() =>
                                                        void form.send(
                                                            "autosave",
                                                        )
                                                    }
                                                >
                                                    Retry save
                                                </Button>
                                            )}
                                            <Button
                                                variant="ghost"
                                                disabled={!!form.pending}
                                                onClick={form.reloadForRecovery}
                                            >
                                                Reload to sign in or recover
                                            </Button>
                                        </div>
                                    )}
                                {form.uncertain && (
                                    <details className="mt-3">
                                        <summary className="cursor-pointer">
                                            Review unconfirmed model entries
                                        </summary>
                                        <ul>
                                            {form.unconfirmedModels.map(
                                                (model) => (
                                                    <li key={model.id}>
                                                        {model.name}:{" "}
                                                        {model.participated
                                                            ? "Took part"
                                                            : "Did not take part"}
                                                        ; {model.xp} XP
                                                        {model.note
                                                            ? `; Note: ${model.note}`
                                                            : ""}
                                                    </li>
                                                ),
                                            )}
                                        </ul>
                                    </details>
                                )}
                                {form.conflict && (
                                    <div className="mt-3 space-y-3">
                                        <p>
                                            {form.conflict.applied
                                                ? "These results have already been applied. Your entries remain below."
                                                : `Your entries remain below. The latest saved draft has revision ${form.conflict.revision}.`}
                                        </p>
                                        <details>
                                            <summary className="cursor-pointer">
                                                Compare latest saved changes
                                            </summary>
                                            <dl>
                                                {form.conflict.preview.rows.map(
                                                    (row) => (
                                                        <div key={row.id}>
                                                            <dt>{row.label}</dt>
                                                            <dd>{row.value}</dd>
                                                        </div>
                                                    ),
                                                )}
                                            </dl>
                                            <ul>
                                                {form.conflict.preview.models.map(
                                                    (model) => (
                                                        <li key={model.id}>
                                                            {model.name}:{" "}
                                                            {model.lines.join(
                                                                "; ",
                                                            )}
                                                        </li>
                                                    ),
                                                )}
                                            </ul>
                                        </details>
                                        {form.conflict.applied ? (
                                            <Stack spacing="compact">
                                                <Link
                                                    href={
                                                        form.conflict
                                                            .receiptHref
                                                    }
                                                    onClick={(event) =>
                                                        followReportLink(
                                                            event,
                                                            props.onRead,
                                                        )
                                                    }
                                                >
                                                    <span className="underline">
                                                        View recorded results
                                                    </span>
                                                </Link>
                                                <p>
                                                    Open the recorded results to
                                                    start a correction.
                                                </p>
                                            </Stack>
                                        ) : (
                                            <Button onClick={form.reviewLatest}>
                                                Use latest saved draft
                                            </Button>
                                        )}
                                    </div>
                                )}
                            </Alert>
                        </div>
                    )}
                    <fieldset disabled={form.frozen} className="contents">
                        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_18rem]">
                            <div className="min-w-0 space-y-8">
                                <MissionResults form={form} />
                                <Stack
                                    aria-labelledby="models-heading"
                                    as="section"
                                >
                                    <div>
                                        <SectionHeading
                                            level={2}
                                            id="models-heading"
                                        >
                                            Model results
                                        </SectionHeading>
                                        <Text
                                            variant="supporting"
                                            className="mt-1"
                                        >
                                            Tick the models that took part,
                                            including reinforcements that
                                            entered the battle. Unused
                                            reinforcements do not earn XP for
                                            taking part.
                                        </Text>
                                    </div>
                                    <div className="sm:sticky sm:top-[var(--n26-sticky-top)] sm:z-10">
                                        <ActionBar className="border border-box-border bg-ink-100 p-3 dark:bg-ink-900">
                                            <StatusText
                                                variant="small-emphasis"

                                                className="mr-auto w-full sm:w-auto"
                                            >
                                                {toolbarLabel(
                                                    selected.length,
                                                    d.toolbar.countOne,
                                                    d.toolbar.countMany,
                                                )}
                                                {selected.length !==
                                                    eligible.length &&
                                                    ` · ${eligible.length} eligible for XP`}
                                            </StatusText>
                                            <Button
                                                disabled={
                                                    !d.models.length ||
                                                    selected.length ===
                                                        d.models.length
                                                }
                                                onClick={() => {
                                                    for (const model of d.models)
                                                        form.change(
                                                            `${model.prefix}-participated`,
                                                            "on",
                                                        );
                                                }}
                                            >
                                                Mark all attended
                                            </Button>
                                            <Button
                                                disabled={
                                                    !eligible.length ||
                                                    !validXp ||
                                                    eligible.every(
                                                        (model) =>
                                                            Number(
                                                                value(
                                                                    form,
                                                                    `${model.prefix}-xp`,
                                                                ) || 0,
                                                            ) <= 0,
                                                    )
                                                }
                                                aria-label={toolbarLabel(
                                                    eligible.length,
                                                    d.toolbar.minusOne,
                                                    d.toolbar.minusMany,
                                                )}
                                                onClick={() => bulk(-1)}
                                            >
                                                −1 XP
                                            </Button>
                                            <Button
                                                disabled={
                                                    !eligible.length || !validXp
                                                }
                                                aria-label={toolbarLabel(
                                                    eligible.length,
                                                    d.toolbar.plusOne,
                                                    d.toolbar.plusMany,
                                                )}
                                                onClick={() => bulk(1)}
                                            >
                                                +1 XP
                                            </Button>
                                        </ActionBar>
                                    </div>
                                    <Stack spacing="roomy">
                                        {d.models.map((model) => (
                                            <ModelResults
                                                key={model.id}
                                                model={model}
                                                form={form}
                                            />
                                        ))}
                                        {!d.models.length && (
                                            <Text variant="supporting">
                                                No models on this gang's roster.
                                            </Text>
                                        )}
                                    </Stack>
                                </Stack>
                                {d.delegation && (
                                    <DelegationInjury
                                        form={form}
                                        election={d.delegation}
                                    />
                                )}
                            </div>
                            <aside
                                className="space-y-4 lg:sticky lg:top-20"
                                aria-labelledby="changes-heading"
                            >
                                <div
                                    className="border border-box-border bg-ink-100 p-4 dark:bg-ink-900"
                                    aria-busy={!!form.pending || form.dirty}
                                >
                                    <SectionHeading
                                        level={2}
                                        id="changes-heading"
                                    >
                                        Changes to apply
                                    </SectionHeading>
                                    <Text variant="supporting" className="mt-2">
                                        These changes take effect when you apply
                                        the results.
                                    </Text>
                                    <Text
                                        as="dl"
                                        variant="small"
                                        className="mt-4 space-y-3"
                                    >
                                        {d.preview.rows.map((row) => (
                                            <div
                                                key={row.id}
                                                className="flex min-w-0 justify-between gap-3"
                                            >
                                                <dt className="min-w-0 break-words">
                                                    {row.label}
                                                </dt>
                                                <dd className="min-w-0 break-words text-right tabular-nums">
                                                    {row.value}
                                                </dd>
                                            </div>
                                        ))}
                                    </Text>
                                    <Text
                                        as="ul"
                                        variant="small"
                                        className="mt-4 space-y-3"
                                    >
                                        {d.preview.models.map((model) => (
                                            <li key={model.id}>
                                                <Text variant="emphasis">
                                                    {model.name}
                                                </Text>
                                                {model.lines.map(
                                                    (line, index) => (
                                                        <Text
                                                            variant="muted"
                                                            key={index}
                                                            className="tabular-nums"
                                                        >
                                                            {line}
                                                        </Text>
                                                    ),
                                                )}
                                                {model.error && (
                                                    <Text variant="error">
                                                        {model.error}
                                                    </Text>
                                                )}
                                            </li>
                                        ))}
                                    </Text>
                                    <Button
                                        className="mt-4 w-full"
                                        busy={form.pending === "check"}
                                        disabled={!!form.pending}
                                        onClick={() => void form.send("check")}
                                    >
                                        Check changes
                                    </Button>
                                    <StatusText
                                        variant="caption"

                                        className="mt-4 flex items-start gap-2 border-t border-box-border pt-3"
                                    >
                                        <Icon
                                            name={
                                                form.notice
                                                    ? "triangle-alert"
                                                    : form.pending || form.dirty
                                                      ? "loader-circle"
                                                      : "check-check"
                                            }
                                            className="size-4 shrink-0"
                                        />
                                        {form.notice
                                            ? "Preview needs checking."
                                            : form.pending || form.dirty
                                              ? "Updating changes to apply."
                                              : "Preview is up to date."}
                                    </StatusText>
                                </div>
                            </aside>
                        </div>
                    </fieldset>
                    <div
                        ref={dock}
                        className="n26-battle-actions"
                        data-battle-actions=""
                        aria-label="Save post-battle results"
                    >
                        <div className="n26-site-container space-y-2 sm:space-y-3">
                            <div className="border border-amber-400 bg-amber-50 px-3 py-2 dark:border-amber-700 dark:bg-amber-950">
                                <label
                                    className="flex min-h-11 items-center gap-3"
                                    htmlFor="participation-check"
                                >
                                    <Checkbox
                                        id="participation-check"
                                        name="participation_confirmed"
                                        aria-label="I have checked which models took part."
                                        aria-required="true"
                                        aria-invalid={
                                            participationError
                                                ? true
                                                : undefined
                                        }
                                        aria-describedby={
                                            participationError
                                                ? "participation-help participation-error"
                                                : "participation-help"
                                        }
                                        className="size-5!"
                                        disabled={form.frozen}
                                        checked={
                                            value(
                                                form,
                                                "participation_confirmed",
                                            ) === "on"
                                        }
                                        onChange={(event) =>
                                            form.change(
                                                "participation_confirmed",
                                                event.currentTarget.checked
                                                    ? "on"
                                                    : [],
                                            )
                                        }
                                    />
                                    <span className="min-w-0">
                                        <Text
                                            as="span"
                                            variant="small-emphasis"
                                            className="block"
                                        >
                                            I have checked which models took
                                            part.{" "}
                                            <span className="font-normal text-amber-800 dark:text-amber-200">
                                                Required
                                            </span>
                                        </Text>
                                        <span
                                            id="participation-help"
                                            className="mt-1 block text-xs text-amber-900 max-sm:sr-only dark:text-amber-100"
                                        >
                                            Include reinforcements that entered
                                            the battle. Leave unused
                                            reinforcements unselected.
                                        </span>
                                    </span>
                                </label>
                                {participationError && (
                                    <Text
                                        as="p"
                                        id="participation-error"
                                        variant="small-error"
                                    >
                                        {participationError}
                                    </Text>
                                )}
                            </div>
                            <SplitRow>
                                <Text variant="supporting">
                                    Entries save as you go. The gang changes
                                    only when you apply the results.
                                </Text>
                                <FormActions
                                    className="w-full sm:w-auto"
                                    issueCount={form.frozen ? 0 : count}
                                >
                                    <InlineGroup>
                                        <Button
                                            busy={form.busyIntent === "save"}
                                            disabled={
                                                !!form.pending || form.frozen
                                            }
                                            onClick={() =>
                                                void form.send("save")
                                            }
                                        >
                                            Save draft
                                        </Button>
                                        <Button
                                            variant="success"
                                            busy={form.busyIntent === "apply"}
                                            disabled={
                                                !!form.pending || form.frozen
                                            }
                                            onClick={() =>
                                                void form.send("apply")
                                            }
                                        >
                                            Apply results
                                        </Button>
                                    </InlineGroup>
                                </FormActions>
                            </SplitRow>
                        </div>
                    </div>
                </Stack>
            </WorkflowLayout>
        </div>
    );
}
