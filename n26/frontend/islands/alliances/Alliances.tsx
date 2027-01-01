import { type FormEvent, useEffect, useState } from "react";
import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    FieldErrorSummary,
    FlowProgress,
    FormActions,
    FormSection,
    InlineGroup,
    SectionHeading,
    Stack,
    Text,
    WorkflowPage,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { FighterOptions, Profiles, Questions } from "./Choices";
import {
    BreakAlliance,
    Delegation,
    FormAlliance,
    InjuryHistory,
    Manage,
    Offers,
    matchingAllies,
    Quote,
    Terms,
} from "./Terms";
import { type Props, useCommand } from "./command";
import { address, stepsFor, useRoute } from "./navigation";
import {
    choiceNames,
    discardDrafts,
    money,
    useDraft,
    useReview,
} from "./workflow";

type Command = ReturnType<typeof useCommand>;
type Route = ReturnType<typeof useRoute>;

function signInUrl(href: string) {
    const url = new URL(href, location.href);
    url.searchParams.set("next", location.pathname + location.search);
    return url.pathname + url.search;
}

function Breadcrumb({
    props,
    frozen = false,
}: {
    props: Props;
    frozen?: boolean;
}) {
    return (
        <Breadcrumbs
            items={[
                {
                    label: props.gangName,
                    href: frozen ? undefined : props.gangHref,
                },
                { label: "Alliance" },
            ]}
        />
    );
}

function Recovery({ command, props }: { command: Command; props: Props }) {
    const { form, summary } = command;
    return (
        <WorkflowPage
            title={
                form.conflicted
                    ? "Review alliance changes"
                    : "Confirm the earlier save"
            }
            breadcrumb={<Breadcrumb props={props} frozen />}
            onSubmit={(event) => {
                event.preventDefault();
                void form.submit(new URLSearchParams());
            }}
            footer={
                <CommandActions
                    cancelUrl=""
                    workflow={form}
                    submitLabel={
                        form.conflicted ? "Review changes" : "Retry save"
                    }
                    onReview={
                        form.conflicted
                            ? () => form.review(props.href)
                            : undefined
                    }
                />
            }
        >
            <FormSection boxed title={summary?.get("title") || "Alliance"}>
                {summary?.getAll("detail").map((label, i) => (
                    <Text key={i} variant="body">
                        {label}
                    </Text>
                ))}
            </FormSection>
        </WorkflowPage>
    );
}

function Progress({
    props,
    route,
    labels,
    steps,
    current,
    ready,
    frozen,
}: {
    props: Props;
    route: Route;
    labels: string[];
    steps: ReturnType<typeof stepsFor>;
    current: number;
    ready: boolean;
    frozen: boolean;
}) {
    const { ally, step } = route;
    const links =
        step === "offer"
            ? [
                  { label: steps[0].label, current: true },
                  { label: steps[1].label },
                  ...(props.allies.some((option) => option.fighters.length)
                      ? [{ label: "Delegation (optional)" }]
                      : []),
              ]
            : steps.map((item, index) => ({
                  label: item.label,
                  current: index === current,
                  complete: index < current,
                  href:
                      index !== current &&
                      (item.step === "offer" || item.step === "form" || ready)
                          ? address(props.href, ally.key, item.step)
                          : "",
              }));
    return (
        <Stack>
            <FlowProgress
                steps={links}
                layout="sidebar"
                label="Alliance progress"
                className="text-balance"
                onNavigate={route.visit}
                disabled={frozen}
            />
            {step !== "offer" && step !== "form" && (
                <Stack spacing="tight">
                    <InlineGroup>
                        <Text variant="strong">{ally.name}</Text>
                        {ally.strong && (
                            <Badge color="green">Strong alliance</Badge>
                        )}
                    </InlineGroup>
                    <Text variant="supporting">
                        {[
                            props.active
                                ? "Tithe paid"
                                : money(ally.tithe) + " due",
                            ...labels,
                        ].join(" · ")}
                    </Text>
                </Stack>
            )}
        </Stack>
    );
}

function Flow({
    props,
    route,
    command,
    filter,
    setFilter,
}: {
    props: Props;
    route: Route;
    command: Command;
    filter: string;
    setFilter: (value: string) => void;
}) {
    const { active, credits, rating, canEdit } = props;
    const { ally, step, headingRef, go } = route;
    const { form } = command;
    const { draft, update } = useDraft(props, ally);
    const forming = !active;
    const inFlow = step !== "manage" && step !== "break";
    const visible = matchingAllies(props.allies, filter);
    const selected = visible.includes(ally);
    const { review, loading, retry, error, equipmentError, signIn } = useReview(
        props.href,
        ally,
        draft,
        canEdit && inFlow,
    );
    const changed = !!review && review.displayRevision !== ally.displayRevision;
    useEffect(() => {
        if (changed) {
            headingRef.current?.focus({ preventScroll: true });
            window.scrollTo(0, 0);
        }
    }, [changed, headingRef]);
    if (changed) {
        return (
            <WorkflowPage
                title="Review alliance changes"
                headingRef={headingRef}
                breadcrumb={<Breadcrumb props={props} />}
                onSubmit={(event) => {
                    event.preventDefault();
                    command.navigate(address(props.href, ally.key, step));
                }}
                footer={
                    <Button type="submit" variant="primary">
                        Review changes
                    </Button>
                }
            >
                <Text variant="body">
                    The gang’s totals or the alliance terms have changed. Check
                    the new figures before continuing.
                </Text>
            </WorkflowPage>
        );
    }
    const labels =
        active?.choices ?? choiceNames(review?.questions ?? [], draft.choices);
    const leaving = step === "break";
    const amount = forming || leaving ? ally.tithe : 0;
    const affordable = credits === null || amount <= credits;
    const ready = !loading && !error && !!review?.complete && affordable;
    const steps = stepsFor(ally, forming);
    const current = steps.findIndex((item) => item.step === step);
    const index = steps[current]?.fighterIndex;
    const previous = steps[current - 1]?.step ?? (forming ? "offer" : "manage");
    const next = steps[current + 1]?.step;
    const title =
        step === "offer"
            ? "Choose an alliance"
            : step === "manage"
              ? "Manage alliance"
              : leaving
                ? "Break alliance"
                : step === "form"
                  ? "Form alliance"
                  : steps[current].label;
    const choices = steps.filter((item) => item.fighterIndex !== undefined);
    const start = () => go(choices[0]?.step ?? "review");
    const quote = (
        <Quote
            {...{ amount, rating, credits, leaving }}
            recruiting={!forming && !leaving}
        />
    );
    function cancel() {
        if (form.frozen) return;
        discardDrafts(props);
        command.navigate(props.gangHref);
    }
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (form.frozen || !canEdit) return;
        if (step === "offer" && selected) return go("form");
        if (!affordable) return;
        if (leaving && active?.canBreak) {
            command.save(ally, "break", active.revision, draft, [
                ...active.members,
                ...active.consequences,
            ]);
        } else if (ready && review) {
            if (step === "form" && forming)
                command.save(
                    ally,
                    "form",
                    review.formationRevision,
                    draft,
                    labels,
                );
            if (
                step === "review" &&
                !equipmentError &&
                (forming || active?.canRecruit)
            )
                command.save(
                    ally,
                    forming ? "form_and_hire" : "hire",
                    review.revision,
                    draft,
                    labels,
                );
        }
    }
    const count = ally.fighters.length;
    const inline =
        step === "form" ? (review?.questions.map((q) => q.key) ?? []) : [];
    const errors = Object.entries(form.errors)
        .filter(([key]) => !inline.includes(key))
        .flatMap(([, values]) => values);
    const navigation = inFlow && canEdit && (
        <FormActions
            issueCount={
                inline.filter((field) => form.errors[field]?.length).length
            }
        >
            {step !== "offer" && (
                <Button
                    className="mr-auto"
                    onClick={() => go(previous)}
                    disabled={form.frozen}
                >
                    Back
                </Button>
            )}
            <Button variant="ghost" onClick={cancel} disabled={form.frozen}>
                Cancel
            </Button>
            {step === "offer" && selected && (
                <Button variant="primary" type="submit" disabled={form.frozen}>
                    Review alliance
                </Button>
            )}
            {step === "form" && (
                <FormAlliance
                    ally={ally}
                    choiceCount={choices.length}
                    choose={start}
                    disabled={!ready || form.frozen}
                    pending={form.pending}
                />
            )}
            {index !== undefined && next && (
                <Button
                    variant="primary"
                    onClick={() => go(next)}
                    disabled={!ready || form.frozen}
                    busy={loading}
                >
                    {next === "review" ? "Review fighters" : "Next fighter"}
                </Button>
            )}
            {step === "review" && (
                <Button
                    type="submit"
                    variant="success"
                    busy={form.pending || loading}
                    disabled={!ready || !!equipmentError || form.frozen}
                    className="whitespace-normal @max-sm:w-full"
                >
                    {forming
                        ? `Pay ${money(amount)} and add fighters`
                        : `Add ${count} ${count === 1 ? "fighter" : "fighters"}`}
                </Button>
            )}
        </FormActions>
    );
    return (
        <WorkflowPage
            fullWidth={inFlow}
            headingRef={headingRef}
            title={title}
            breadcrumb={<Breadcrumb props={props} frozen={form.frozen} />}
            progress={
                inFlow &&
                steps.length > 1 && (
                    <Progress
                        {...{ props, route, labels, ready, steps, current }}
                        frozen={form.frozen}
                    />
                )
            }
            onSubmit={save}
            aria-busy={form.pending || loading}
            footer={
                form.reloadSession ? (
                    <CommandActions
                        workflow={form}
                        onCancel={cancel}
                        cancelUrl=""
                        submitLabel=""
                    />
                ) : leaving ? (
                    <FormActions>
                        <Button
                            variant="ghost"
                            disabled={form.frozen}
                            onClick={() => go("manage")}
                        >
                            Keep alliance
                        </Button>
                        <Button
                            type="submit"
                            variant="danger"
                            busy={form.pending}
                            disabled={!affordable || form.frozen}
                        >
                            Pay {money(amount)} and break alliance
                        </Button>
                    </FormActions>
                ) : step === "manage" ? (
                    <FormActions>
                        {canEdit && active?.canBreak && (
                            <Button
                                variant="danger-outlined"
                                onClick={() => go("break")}
                                disabled={form.frozen}
                            >
                                Break alliance ({money(ally.tithe)})
                            </Button>
                        )}
                        <ButtonLink href={props.gangHref}>Done</ButtonLink>
                    </FormActions>
                ) : (
                    navigation
                )
            }
        >
            {!form.reloadSession && (form.notice || errors.length > 0) && (
                <FieldErrorSummary
                    ref={form.summary}
                    aria-label="Save errors"
                    messages={[form.notice, ...errors]}
                />
            )}
            {props.notice && (
                <Alert tone="info" dismissible={false}>
                    {props.notice}
                </Alert>
            )}
            {step !== "offer" && !affordable && (
                <Alert tone="warning" dismissible={false}>
                    You need {money(amount - credits)} more to{" "}
                    {leaving ? "break" : "form"} this alliance.
                </Alert>
            )}
            {equipmentError && (index !== undefined || step === "review") && (
                <Alert tone="warning" dismissible={false}>
                    {equipmentError}
                </Alert>
            )}
            {error && (
                <Alert tone="warning" dismissible={false}>
                    <Stack spacing="compact">
                        <Text variant="body">{error}</Text>
                        <InlineGroup>
                            {signIn ? (
                                <ButtonLink
                                    size="sm"
                                    href={signInUrl(props.signInHref)}
                                >
                                    Sign in again
                                </ButtonLink>
                            ) : (
                                <>
                                    <Button size="sm" onClick={retry}>
                                        Retry
                                    </Button>
                                    <Button
                                        size="sm"
                                        onClick={() => {
                                            update(null);
                                            retry();
                                        }}
                                    >
                                        Reset choices
                                    </Button>
                                </>
                            )}
                        </InlineGroup>
                    </Stack>
                </Alert>
            )}
            <Stack as="fieldset" spacing="roomy" disabled={form.frozen}>
                {step === "offer" && (
                    <>
                        <Offers
                            allies={visible}
                            credits={credits}
                            searchable={props.allies.length > 3}
                            chosen={ally}
                            select={route.select}
                            {...{ filter, setFilter }}
                        />
                        {selected && (
                            <>
                                <Terms ally={ally} />
                                <Delegation
                                    key={ally.key}
                                    {...{ ally, review, draft, loading }}
                                />
                            </>
                        )}
                        <InjuryHistory items={props.history} />
                    </>
                )}
                {step === "manage" && active && (
                    <>
                        <Manage
                            {...{ active, ally, canEdit }}
                            recruit={start}
                        />
                        <InjuryHistory items={props.history} />
                    </>
                )}
                {leaving && active && (
                    <>
                        <SectionHeading level={2}>{ally.name}</SectionHeading>
                        <BreakAlliance active={active} />
                        <FormSection boxed>{quote}</FormSection>
                    </>
                )}
                {step === "form" && (
                    <>
                        <Terms ally={ally} />
                        {review && review.questions.length > 0 && (
                            <FormSection boxed>
                                <Questions
                                    {...{ review, draft, loading }}
                                    errors={form.errors}
                                    update={(next, key) => {
                                        form.clearFieldError(key);
                                        update(next);
                                    }}
                                />
                            </FormSection>
                        )}
                        <Delegation {...{ ally, review, draft, loading }} />
                        <FormSection boxed>
                            {quote}
                            {count > 0 && (
                                <Text variant="supporting">
                                    The delegation is free. Add the fighters now
                                    or later from the gang sheet.
                                </Text>
                            )}
                        </FormSection>
                    </>
                )}
                {(index !== undefined || step === "review") && (
                    <>
                        {review && !review.complete && forming && !loading && (
                            <Alert tone="warning" dismissible={false}>
                                <Stack spacing="compact">
                                    <Text variant="body">
                                        Complete the required choices before
                                        adding fighters.
                                    </Text>
                                    <Button onClick={() => go("form")}>
                                        Review alliance terms
                                    </Button>
                                </Stack>
                            </Alert>
                        )}
                        {step === "review" ? (
                            <>
                                <FormSection
                                    boxed
                                    title={
                                        count === 1
                                            ? "One fighter"
                                            : `${count} fighters`
                                    }
                                    description={
                                        forming
                                            ? "Pay the tithe once to form the alliance and add the delegation."
                                            : "The tithe is paid. The delegation joins for free."
                                    }
                                >
                                    {quote}
                                </FormSection>
                                {review && (
                                    <Profiles
                                        fighters={ally.fighters}
                                        {...{ review, draft }}
                                        edit={(index) =>
                                            go(`fighter-${index + 1}`)
                                        }
                                    />
                                )}
                            </>
                        ) : (
                            index !== undefined && (
                                <FighterOptions
                                    fighter={ally.fighters[index]}
                                    profile={review?.profiles[index]}
                                    selected={draft.members[index].options}
                                    change={(options) => {
                                        form.clearFeedback();
                                        update({
                                            ...draft,
                                            members: draft.members.map(
                                                (member, i) =>
                                                    i === index
                                                        ? { ...member, options }
                                                        : member,
                                            ),
                                        });
                                    }}
                                />
                            )
                        )}
                    </>
                )}
            </Stack>
        </WorkflowPage>
    );
}

export function Alliances(props: Props) {
    const command = useCommand(props);
    const route = useRoute(
        props,
        command.form.frozen,
        command.form.clearFeedback,
    );
    const [filter, setFilter] = useState("");
    if (command.form.uncertain) return <Recovery {...{ command, props }} />;
    if (props.mode === "closed" || !route.ally)
        return (
            <WorkflowPage
                title="Alliance"
                breadcrumb={<Breadcrumb props={props} />}
                onSubmit={(event) => event.preventDefault()}
                footer={null}
            >
                <Card>
                    <Text variant="body">
                        {props.notice ||
                            "This campaign has no alliances available."}
                    </Text>
                </Card>
                {props.permissionHref && (
                    <ButtonLink href={props.permissionHref}>
                        Allow a new alliance
                    </ButtonLink>
                )}
                {props.settlementHref && (
                    <ButtonLink href={props.settlementHref} variant="primary">
                        Settle awakening
                    </ButtonLink>
                )}
                <InjuryHistory items={props.history} />
            </WorkflowPage>
        );
    return <Flow {...{ props, route, command, filter, setFilter }} />;
}
