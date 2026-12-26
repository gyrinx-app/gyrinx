import { type FormEvent, useEffect, useState } from "react";
import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    Field,
    FieldErrorSummary,
    FlowProgress,
    FormActions,
    FormSection,
    GangFigures,
    InlineGroup,
    NativeSelect,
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
    Quote,
    Terms,
} from "./Terms";
import { type Props, useCommand } from "./command";
import { address, stepsFor, useRoute, type Stage } from "./navigation";
import { choiceNames, money, useDraft, useReview } from "./workflow";

type Command = ReturnType<typeof useCommand>;
type Route = ReturnType<typeof useRoute>;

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
            <FormSection title={summary?.get("title") || "Alliance"}>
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
    ready,
    frozen,
}: {
    props: Props;
    route: Route;
    labels: string[];
    ready: boolean;
    frozen: boolean;
}) {
    const { ally, step } = route;
    const steps = stepsFor(ally, !props.active);
    const current = steps.findIndex((item) => item.step === step);
    const links = steps.map((item, index) => ({
        ...item,
        current: index === current,
        complete: item.step === "form" ? ready : index < current,
        href:
            index !== current && (item.step === "form" || ready)
                ? address(props.href, ally.key, item.step)
                : "",
    }));
    return (
        <Stack>
            <Stack spacing="tight">
                <Text variant="strong">{ally.name}</Text>
                {ally.strong && <Badge color="green">Strong alliance</Badge>}
                <Text variant="supporting">
                    {props.active ? "Tithe paid" : money(ally.tithe) + " due"}
                </Text>
                {labels.map((name, i) => (
                    <Text key={i} variant="small">
                        {name}
                    </Text>
                ))}
            </Stack>
            <FlowProgress
                steps={links}
                layout="sidebar"
                label="Alliance progress"
                className="hidden @3xl:block"
                onNavigate={route.visit}
                disabled={frozen}
            />
            <div className="@3xl:hidden">
                <Field label="Go to step" htmlFor="alliance-step">
                    <NativeSelect
                        id="alliance-step"
                        value={step}
                        disabled={frozen}
                        onChange={(event) => {
                            const item = links.find(
                                (link) => link.step === event.target.value,
                            );
                            if (item?.href) route.visit(item.href);
                        }}
                    >
                        {links.map(({ step, label, current, href }, index) => (
                            <option
                                key={step}
                                value={step}
                                disabled={!current && !href}
                            >
                                {index + 1}/{links.length} · {label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            </div>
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
    const { ally, step, headingRef } = route;
    const { form } = command;
    const { draft, update } = useDraft(props, ally);
    const forming = !active;
    const inFlow = step !== "offer" && step !== "manage" && step !== "break";
    const { review, loading, retry, error } = useReview(
        props.href,
        ally,
        draft,
        canEdit && (inFlow || step === "offer"),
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
    const index = current - Number(forming);
    const fighter = ally.fighters[index];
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
    const start = () => go("fighter-1");
    const quote = (
        <Quote
            {...{ amount, rating, credits, leaving }}
            recruiting={!forming && !leaving}
        />
    );
    function go(step: Stage) {
        form.clearFeedback();
        route.go(step);
    }
    function cancel() {
        if (form.frozen) return;
        update(null);
        command.navigate(props.gangHref);
    }
    function save(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (form.frozen || !canEdit || !affordable) return;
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
            if (step === "review" && (forming || active?.canRecruit))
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
    const navigation = (
        <FormActions
            issueCount={
                inline.filter((field) => form.errors[field]?.length).length
            }
        >
            {inFlow || leaving ? (
                <>
                    <Button onClick={() => go(previous)} disabled={form.frozen}>
                        {step === "form" ? "All allies" : "Back"}
                    </Button>
                    <Button
                        variant="ghost"
                        onClick={cancel}
                        disabled={form.frozen}
                    >
                        Cancel
                    </Button>
                </>
            ) : (
                <ButtonLink href={props.gangHref} variant="ghost">
                    Gang sheet
                </ButtonLink>
            )}
            {fighter && next && (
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
                    disabled={!ready || form.frozen}
                    className="whitespace-normal"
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
            headingRef={headingRef}
            title={title}
            breadcrumb={<Breadcrumb props={props} frozen={form.frozen} />}
            progress={
                inFlow &&
                steps.length > 1 && (
                    <Progress
                        {...{ props, route, labels, ready }}
                        frozen={form.frozen}
                    />
                )
            }
            actions={navigation}
            onSubmit={save}
            aria-busy={form.pending || loading}
            footer={
                leaving ? (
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
                ) : null
            }
        >
            {(form.notice || errors.length > 0) && (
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
            {error && (
                <Alert tone="warning" dismissible={false}>
                    <Stack spacing="compact">
                        <Text variant="body">{error}</Text>
                        <InlineGroup>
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
                        </InlineGroup>
                    </Stack>
                </Alert>
            )}
            <Stack as="fieldset" spacing="roomy" disabled={form.frozen}>
                {step === "offer" && (
                    <>
                        <GangFigures data={props.figures} />
                        <InjuryHistory items={props.history} />
                        <Offers
                            allies={props.allies}
                            chosen={ally}
                            select={route.select}
                            {...{ filter, setFilter }}
                        >
                            <Terms ally={ally} />
                            {canEdit && (
                                <Button
                                    variant="primary"
                                    onClick={() => go("form")}
                                >
                                    Review alliance
                                </Button>
                            )}
                            <Delegation {...{ ally, review, draft }} />
                        </Offers>
                    </>
                )}
                {step === "manage" && active && (
                    <>
                        <GangFigures data={props.figures} />
                        <Manage
                            {...{ active, ally, canEdit }}
                            recruit={start}
                            leave={() => go("break")}
                        />
                        <InjuryHistory items={props.history} />
                    </>
                )}
                {leaving && active && (
                    <>
                        <SectionHeading level={2}>{ally.name}</SectionHeading>
                        <BreakAlliance active={active} />
                        {quote}
                    </>
                )}
                {step === "form" && (
                    <>
                        <Terms ally={ally} />
                        {review && (
                            <Questions
                                {...{ review, draft, loading }}
                                errors={form.errors}
                                update={(next, key) => {
                                    form.clearFieldError(key);
                                    update(next);
                                }}
                            />
                        )}
                        {quote}
                        <FormAlliance
                            ally={ally}
                            choose={start}
                            disabled={!ready || form.frozen}
                            pending={form.pending}
                        />
                        <Delegation {...{ ally, review, draft }} />
                    </>
                )}
                {inFlow && step !== "form" && review && (
                    <>
                        {!review.complete && forming && !loading && (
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
                                <Profiles
                                    fighters={ally.fighters}
                                    {...{ review, draft }}
                                    edit={(index) => go(`fighter-${index + 1}`)}
                                />
                            </>
                        ) : (
                            fighter && (
                                <FighterOptions
                                    fighter={fighter}
                                    profile={review.profiles[index]}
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
    const route = useRoute(props, command.form.frozen);
    const [filter, setFilter] = useState("");
    if (command.form.uncertain) return <Recovery {...{ command, props }} />;
    if (props.mode === "closed" || !route.ally)
        return (
            <WorkflowPage
                title="Alliance"
                breadcrumb={<Breadcrumb props={props} />}
                onSubmit={(event) => event.preventDefault()}
                footer={
                    <ButtonLink href={props.gangHref}>Gang sheet</ButtonLink>
                }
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
    return (
        <Flow
            key={route.ally.key}
            {...{ props, route, command, filter, setFilter }}
        />
    );
}
