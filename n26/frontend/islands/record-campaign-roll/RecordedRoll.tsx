import { useEffect, useRef, useState, type ReactNode } from "react";
import {
    Button,
    ButtonLink,
    Card,
    Field,
    FormActions,
    FormSection,
    Icon,
    Link,
    SplitRow,
    Text,
    Textarea,
    WorkflowLayout,
    WorkflowPage,
    choiceRecipes,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { fieldErrors } from "../../http/command";
import {
    isResult,
    trail,
    useRetryGuard,
    type DiceActions,
    type DiceDetails,
} from "./dice";

function DieFace({ value }: { value: string }) {
    const die = choiceRecipes.die;
    const faces = die.faces as Record<string, readonly boolean[]>;
    const pips = faces[value] ?? Array.from({ length: 9 }, () => false);
    return (
        <Text as="span" variant="figure">
            <span
                className={die.root}
                role="img"
                aria-label={`A die showing ${value}`}
            >
                {pips.map((filled, index) => (
                    <span
                        key={index}
                        className={filled ? die.filledPip : die.pip}
                    />
                ))}
            </span>
        </Text>
    );
}

export type RecordedRollProps = DiceDetails & {
    kind: "result";
    againUrl: string;
    requestKey: string;
    revision: string;
    sourceLine: string;
    groups: Array<{ value: number; faces: string[] }>;
    beforeModifier: string;
    total: number;
    calculation: string;
    modifierLine: string;
    details: string[];
    battle: { label: string; href: string } | null;
    mayNote: boolean;
    outcome: { value: string; errors: string[] };
    savedOutcome: string;
};

function Result({
    page: props,
    repeat,
}: {
    page: RecordedRollProps;
    repeat?: ReactNode;
}) {
    return (
        <Card>
            <div className="flex flex-col gap-4">
                <SplitRow>
                    <Text variant="supporting">{props.sourceLine}</Text>
                    {repeat}
                </SplitRow>
                {props.groups.length > 0 ? (
                    <div className="flex flex-wrap gap-4">
                        {props.groups.map((group, groupIndex) => (
                            <div key={groupIndex} className="flex gap-2">
                                {group.faces.map((face, faceIndex) => (
                                    <DieFace
                                        key={`${groupIndex}-${faceIndex}`}
                                        value={face}
                                    />
                                ))}
                            </div>
                        ))}
                    </div>
                ) : (
                    <Text variant="muted">{props.beforeModifier}</Text>
                )}
                <Text variant="supporting">Total</Text>
                <Text variant="figure">{props.total}</Text>
                <Text variant="body" className="break-words tabular-nums">
                    {props.calculation}
                </Text>
                {props.modifierLine && (
                    <Text variant="supporting">{props.modifierLine}</Text>
                )}
                {props.details.map((line) => (
                    <Text key={line} variant="supporting">
                        {line}
                    </Text>
                ))}
                {props.battle && (
                    <Text variant="supporting">
                        Battle:{" "}
                        <Link href={props.battle.href} tone="current">
                            {props.battle.label}
                        </Link>
                    </Text>
                )}
            </div>
        </Card>
    );
}

type Props = DiceActions & {
    page: RecordedRollProps;
    onRepeat: () => void;
    loading: boolean;
};

function header(page: RecordedRollProps) {
    return {
        title: (
            <>
                <Icon
                    name="dices"
                    className="mr-2 inline-block size-6 align-text-bottom sm:size-7"
                />
                {page.title}
            </>
        ),
        lead: page.lead,
        breadcrumb: trail(page),
    };
}

export function RecordedRoll(props: Props) {
    const { page, headingRef } = props;
    const [review, setReview] = useState<{
        page: RecordedRollProps;
        original: RecordedRollProps;
    } | null>(null);
    const comparing = review?.original === page;
    if (!page.mayNote)
        return (
            <WorkflowLayout
                {...header(page)}
                headingRef={headingRef}
                footer={
                    <FormActions>
                        <ButtonLink href={page.cancelUrl} variant="ghost">
                            {page.cancelLabel}
                        </ButtonLink>
                    </FormActions>
                }
            >
                <Result page={page} />
                {page.savedOutcome && (
                    <FormSection title="Outcome note">
                        <Text
                            className="whitespace-pre-line wrap-anywhere"
                            variant="body"
                        >
                            {page.savedOutcome}
                        </Text>
                    </FormSection>
                )}
            </WorkflowLayout>
        );
    return (
        <NoteEditor
            {...props}
            key={review?.page.requestKey ?? page.href}
            page={comparing ? review.page : page}
            comparing={comparing}
            onReview={(fresh) => setReview({ page: fresh, original: page })}
        />
    );
}

function NoteEditor({
    page,
    headingRef,
    onSaved,
    onRetry,
    onPending,
    onReview,
    onRepeat,
    comparing,
    loading,
}: Props & {
    comparing: boolean;
    onReview: (page: RecordedRollProps) => void;
}) {
    const [latest, setLatest] = useState<RecordedRollProps | null>(null);
    const note = useRef<HTMLTextAreaElement>(null);
    const saved = useRef(false);
    const form = useWorkflowForm({
        values: {
            outcome: page.outcome.value,
            revision: page.revision,
            request_key: page.requestKey,
        },
        errors: { __all__: page.errors, outcome: page.outcome.errors },
        csrfToken: latest?.csrfToken ?? page.csrfToken,
        recoveryKey: page.recoveryKey,
        commandHref: page.action,
        onPending,
        interpret(status, data): WorkflowResult | null {
            const next = data.page;
            if (
                data.requestKey !== form.values.request_key ||
                !isResult(next, page) ||
                next.href !== page.href ||
                !next.mayNote ||
                next.requestKey === data.requestKey
            )
                return null;
            if (status === 200 && typeof data.notice === "string") {
                form.setValues({
                    outcome: next.savedOutcome,
                    request_key: next.requestKey,
                    revision: next.revision,
                });
                saved.current = true;
                setLatest(null);
                onSaved(next, data.notice);
                return { kind: "updated" };
            }
            if (
                (status === 409 || status === 422) &&
                (!form.uncertain || data.recorded === true) &&
                fieldErrors(data.errors)
            ) {
                setLatest(next);
                if (
                    status === 409 ||
                    form.uncertain ||
                    next.revision !== form.values.revision
                )
                    return { kind: "conflict", errors: data.errors };
                form.setValues({
                    ...form.values,
                    request_key: next.requestKey,
                });
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });
    useRetryGuard(form.uncertain, onRetry);
    useEffect(() => {
        if (comparing) note.current?.focus();
    }, [comparing]);
    const { values } = form;
    const dirty = values.outcome !== page.savedOutcome;
    const locked = loading || form.frozen;
    useEffect(() => {
        if (saved.current && !locked) {
            saved.current = false;
            note.current?.focus({ preventScroll: true });
        }
    }, [locked, page.requestKey]);
    const comparison = form.conflicted ? latest : comparing ? page : null;
    const repeat =
        dirty || locked ? (
            <Button variant="default" size="sm" disabled busy={loading}>
                Roll again
            </Button>
        ) : (
            <ButtonLink
                size="sm"
                href={page.againUrl}
                onClick={(event) => {
                    if (
                        event.button ||
                        event.metaKey ||
                        event.ctrlKey ||
                        event.shiftKey ||
                        event.altKey ||
                        event.defaultPrevented
                    )
                        return;
                    event.preventDefault();
                    onRepeat();
                }}
            >
                Roll again
            </ButtonLink>
        );
    return (
        <WorkflowPage
            {...header(page)}
            headingRef={headingRef}
            method="post"
            action={page.action}
            aria-busy={form.pending}
            noValidate
            onSubmit={form.save}
            footer={
                <CommandActions
                    workflow={form}
                    cancelUrl={page.cancelUrl}
                    cancelLabel={dirty ? "Cancel" : page.cancelLabel}
                    submitLabel={
                        form.conflicted
                            ? "Review changes"
                            : form.uncertain
                              ? "Retry save"
                              : page.submitLabel
                    }
                    submitDisabled={!dirty && !form.uncertain}
                    inlineFields={["outcome"]}
                    onReview={
                        form.conflicted && latest
                            ? () =>
                                  form.review(() =>
                                      onReview({
                                          ...latest,
                                          outcome: {
                                              ...latest.outcome,
                                              value: values.outcome,
                                          },
                                      }),
                                  )
                            : undefined
                    }
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={page.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="revision" value={values.revision} />
            <Result page={page} repeat={repeat} />
            <FormSection
                boxed
                title="Outcome note"
                description="The roll is saved. You can add a note about what happened."
            >
                {comparison && (
                    <div>
                        <Text variant="strong">Saved note</Text>
                        <Text
                            variant="body"
                            className="whitespace-pre-line wrap-anywhere"
                        >
                            {comparison.savedOutcome || "No note saved."}
                        </Text>
                    </div>
                )}
                <Field
                    label={comparison ? "Your draft" : "Note"}
                    htmlFor="roll-outcome"
                    errors={form.errors.outcome}
                >
                    <Textarea
                        id="roll-outcome"
                        ref={note}
                        name="outcome"
                        rows={3}
                        maxLength={512}
                        disabled={locked}
                        value={values.outcome}
                        onChange={(event) => {
                            form.clearFieldError("outcome");
                            form.setValues({
                                ...values,
                                outcome: event.target.value,
                            });
                        }}
                    />
                </Field>
                {dirty && !locked && (
                    <div>
                        <Button
                            variant="text"
                            onClick={() => {
                                form.clearFieldError("outcome");
                                form.setValues({
                                    ...values,
                                    outcome: page.savedOutcome,
                                });
                                note.current?.focus();
                            }}
                        >
                            Discard changes
                        </Button>
                    </div>
                )}
            </FormSection>
        </WorkflowPage>
    );
}
