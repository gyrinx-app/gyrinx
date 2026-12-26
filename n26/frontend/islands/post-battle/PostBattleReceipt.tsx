import { useEffect, useRef, useState, type Ref } from "react";
import { CommandError, postForm } from "../../http/command";
import { followReportLink } from "./readReport";
import {
    InlineGroup,
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Link,
    PageFrame,
    SectionHeading,
    Stack,
    Text,
} from "../../ui";

type Crumb = { label: string; href?: string };

type CounterLine = {
    name: string;
    before: number;
    after: number;
    parts?: string;
};

type ReceiptModel = {
    name: string;
    participated: boolean;
    awards: string[];
    xpChanged: boolean;
    xpChange: number;
    xpBefore: number | null;
    xpAfter: number | null;
    counters: CounterLine[];
    effects: string[];
    statusChanged: boolean;
    statusBefore: string;
    statusBeforeColour: "amber" | "ink" | "red" | "green" | "orange";
    statusAfter: string;
    statusAfterColour: "amber" | "ink" | "red" | "green" | "orange";
    equipmentChanged: boolean;
    equipmentDisposition: string;
    equipmentNames: string[];
    equipmentExclusions: string[];
    note: string;
};

export type PostBattleReceiptProps = {
    reportId: string;
    pageTitle: string;
    receiptHref: string;
    recoveryKey: string;
    editorHref: string;
    csrfToken: string;
    sequence: number;
    latestSequence: number;
    title: string;
    lead: string;
    gangHref: string;
    recorded: string;
    breadcrumbs: Crumb[];
    mission: {
        totalText: string;
        changeText: string;
        balanceText: string;
        reason: string;
        creditLines: { reason: string; amountText: string }[];
        actions?: { id: string; label: string; value: string }[];
        gangCounters: { name: string; before: number; after: number }[];
    };
    stake: {
        label: string;
        name: string;
        outcome: string;
        note: string;
    } | null;
    models: ReceiptModel[];
    revisions: { sequence: number; href: string; current: boolean }[];
    correction: {
        kind: "continue" | "correct";
        href: string;
        generation: string;
    } | null;
};

function xpPrefix(change: number) {
    if (!change) return "";
    return `${change > 0 ? "+" : ""}${change} XP · `;
}

export function PostBattleReceipt(
    props: PostBattleReceiptProps & {
        headingRef?: Ref<HTMLHeadingElement>;
        onRead?: (href: string, generation?: string) => void;
        onBlocked?: (busy: boolean) => void;
    },
) {
    const { mission, correction, onRead, onBlocked } = props;
    const current = props.sequence === props.latestSequence;
    const [pending, setPending] = useState(false);
    const [failure, setFailure] = useState<{
        message: string;
        retry: boolean;
    } | null>(null);
    const feedback = useRef<HTMLDivElement>(null);
    const inFlight = useRef(false);
    useEffect(() => {
        if (failure) feedback.current?.focus();
    }, [failure]);

    async function correct() {
        if (
            !current ||
            correction?.kind !== "correct" ||
            inFlight.current ||
            !onRead
        )
            return;
        inFlight.current = true;
        setPending(true);
        setFailure(null);
        onBlocked?.(true);
        try {
            const { status, data } = await postForm(
                correction.href,
                new URLSearchParams({
                    recovery_key: props.recoveryKey,
                    sequence: String(props.sequence),
                    generation: correction.generation,
                }),
                props.csrfToken,
            );
            if (
                (status === 409 || status === 422) &&
                typeof data.error === "string"
            ) {
                setFailure({ message: data.error, retry: false });
                return;
            }
            if (
                status !== 200 ||
                data.recoveryKey !== props.recoveryKey ||
                data.sequence !== props.sequence ||
                data.nextUrl !== props.editorHref ||
                typeof data.generation !== "string" ||
                !data.generation
            )
                throw new Error();
            onBlocked?.(false);
            onRead(props.editorHref, data.generation);
        } catch (error) {
            setFailure(
                error instanceof CommandError && error.outcome === "rejected"
                    ? { message: error.message, retry: false }
                    : {
                          message:
                              "The correction could not be confirmed. Try again to open the same draft.",
                          retry: true,
                      },
            );
        } finally {
            inFlight.current = false;
            setPending(false);
            onBlocked?.(false);
        }
    }
    return (
        <PageFrame
            className="flex w-full flex-col gap-6"
            title={props.title}
            headingRef={props.headingRef}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) => ({
                        label: crumb.label,
                        href: crumb.href,
                    }))}
                />
            }
            actions={
                <InlineGroup>
                    <ButtonLink href={props.gangHref}>View gang</ButtonLink>
                    {!current || failure?.retry === false ? (
                        <ButtonLink
                            href={props.receiptHref}
                            onClick={(event) => followReportLink(event, onRead)}
                        >
                            View latest results
                        </ButtonLink>
                    ) : correction?.kind === "continue" ? (
                        <ButtonLink
                            href={correction.href}
                            variant="primary"
                            onClick={(event) =>
                                followReportLink(
                                    event,
                                    onRead &&
                                        ((href) =>
                                            onRead(
                                                href,
                                                correction.generation,
                                            )),
                                )
                            }
                        >
                            Continue correction
                        </ButtonLink>
                    ) : correction?.kind === "correct" ? (
                        <Button
                            variant="primary"
                            busy={pending}
                            disabled={pending}
                            onClick={correct}
                        >
                            {failure ? "Retry correction" : "Correct results"}
                        </Button>
                    ) : null}
                </InlineGroup>
            }
        >
            {failure && (
                <Alert
                    tone="error"
                    dismissible={false}
                    tabIndex={-1}
                    ref={feedback}
                >
                    {failure.message}
                </Alert>
            )}
            <Stack spacing="compact">
                {props.revisions.length > 1 && (
                    <InlineGroup role="navigation" aria-label="Revisions">
                        {props.revisions.map((revision) =>
                            revision.current ? (
                                <Text
                                    key={revision.sequence}
                                    as="span"
                                    variant="small-emphasis"
                                    aria-current="page"
                                >
                                    Revision {revision.sequence}
                                </Text>
                            ) : (
                                <Link
                                    key={revision.sequence}
                                    href={revision.href}
                                    onClick={(event) =>
                                        followReportLink(event, onRead)
                                    }
                                >
                                    <Text as="span" variant="small">
                                        Revision {revision.sequence}
                                    </Text>
                                </Link>
                            ),
                        )}
                    </InlineGroup>
                )}
                <Alert tone={current ? "success" : "info"} dismissible={false}>
                    {!current &&
                        `Viewing revision ${props.sequence} of ${props.latestSequence}. `}
                    {props.recorded}
                </Alert>
            </Stack>
            <section className="flex flex-col gap-3">
                <SectionHeading level={2}>Mission results</SectionHeading>
                <dl className="grid gap-3 sm:grid-cols-2">
                    <div>
                        <Text as="dt" variant="supporting">
                            Credits from this battle
                        </Text>
                        <Text
                            as="dd"
                            variant="section"
                            className="mt-1 tabular-nums"
                        >
                            {mission.totalText}
                        </Text>
                    </div>
                    {mission.changeText ? (
                        <div>
                            <Text as="dt" variant="supporting">
                                Change from the last version
                            </Text>
                            <Text
                                as="dd"
                                variant="section"
                                className="mt-1 tabular-nums"
                            >
                                {mission.changeText}
                            </Text>
                        </div>
                    ) : null}
                    <div>
                        <Text as="dt" variant="supporting">
                            Credits balance after applying
                        </Text>
                        <Text
                            as="dd"
                            variant="section"
                            className="mt-1 tabular-nums"
                        >
                            {mission.balanceText}
                        </Text>
                    </div>
                    {mission.reason ? (
                        <div className="sm:col-span-2">
                            <Text as="dt" variant="supporting">
                                Reason
                            </Text>
                            <Text as="dd" variant="small" className="mt-1">
                                {mission.reason}
                            </Text>
                        </div>
                    ) : null}
                </dl>
                {mission.creditLines.length > 0 && (
                    <>
                        <SectionHeading
                            level={3}
                            className="mt-4"
                            variant="compact"
                        >
                            Lines of credits
                        </SectionHeading>
                        <div className="mt-2">
                            <Stack as="ul" spacing="tight">
                                {mission.creditLines.map((line) => (
                                    <li
                                        key={`${line.reason}-${line.amountText}`}
                                        className="flex justify-between gap-3"
                                    >
                                        <Text as="span" variant="small">
                                            {line.reason}
                                        </Text>
                                        <Text
                                            as="span"
                                            variant="small"
                                            className="tabular-nums"
                                        >
                                            {line.amountText}
                                        </Text>
                                    </li>
                                ))}
                            </Stack>
                        </div>
                    </>
                )}
                {mission.actions?.length ? (
                    <Stack spacing="tight">
                        <SectionHeading
                            level={3}
                            variant="compact"
                            className="mt-4"
                        >
                            Battle results
                        </SectionHeading>
                        {mission.actions.map((action) => (
                            <Text
                                key={action.id}
                                as="p"
                                variant="small"
                                className="wrap-anywhere whitespace-pre-wrap"
                            >
                                <Text as="span" variant="strong">
                                    {action.label}
                                </Text>
                                {" · "}
                                {action.value}
                            </Text>
                        ))}
                    </Stack>
                ) : null}
                {props.stake && (
                    <div className="mt-4">
                        <Stack spacing="tight" data-battle-stake>
                            <SectionHeading level={3} variant="group">
                                {props.stake.label}
                            </SectionHeading>
                            <Text as="p" variant="small">
                                <Text as="span" variant="strong">
                                    {props.stake.name}
                                </Text>
                                {` · ${props.stake.outcome}`}
                            </Text>
                            {props.stake.note ? (
                                <Text as="p" variant="supporting">
                                    {props.stake.note}
                                </Text>
                            ) : null}
                        </Stack>
                    </div>
                )}
                {mission.gangCounters.length > 0 && (
                    <>
                        <SectionHeading
                            level={3}
                            className="mt-4"
                            variant="compact"
                        >
                            Gang counters
                        </SectionHeading>
                        <div className="mt-2">
                            <Stack as="ul" spacing="tight">
                                {mission.gangCounters.map((change) => (
                                    <li
                                        key={change.name}
                                        className="flex justify-between gap-3"
                                    >
                                        <Text as="span" variant="small">
                                            {change.name}
                                        </Text>
                                        <Text
                                            as="span"
                                            variant="small"
                                            className="tabular-nums"
                                        >
                                            {change.before} → {change.after}
                                        </Text>
                                    </li>
                                ))}
                            </Stack>
                        </div>
                    </>
                )}
            </section>
            <section className="flex flex-col gap-3">
                <SectionHeading level={2}>Model results</SectionHeading>
                <ul className="divide-y divide-box-border">
                    {props.models.length === 0 && (
                        <li>
                            <Text as="span" variant="supporting">
                                No model updates.
                            </Text>
                        </li>
                    )}
                    {props.models.map((model) => (
                        <li key={model.name} className="space-y-2 py-4">
                            <div className="flex flex-wrap items-baseline justify-between gap-2">
                                <SectionHeading level={3} variant="card">
                                    {model.name}
                                </SectionHeading>
                                <Text as="span" variant="supporting">
                                    {model.participated
                                        ? "Took part"
                                        : "Did not take part"}
                                </Text>
                            </div>
                            {model.awards.map((award) => (
                                <Text key={award} as="p" variant="supporting">
                                    {award}
                                </Text>
                            ))}
                            {model.xpChanged && (
                                <Text as="p" variant="small">
                                    {xpPrefix(model.xpChange)}
                                    {model.xpBefore} → {model.xpAfter} XP
                                </Text>
                            )}
                            {model.counters.length > 0 && (
                                <Stack as="ul" spacing="tight">
                                    {model.counters.map((line) => (
                                        <li key={line.name}>
                                            <Text as="span" variant="small">
                                                {line.name}: {line.before} →{" "}
                                                {line.after}
                                                {line.parts ? (
                                                    <Text
                                                        as="span"
                                                        variant="supporting"
                                                    >{` (${line.parts})`}</Text>
                                                ) : null}
                                            </Text>
                                        </li>
                                    ))}
                                </Stack>
                            )}
                            {model.effects.length > 0 && (
                                <ul className="list-disc space-y-1 pl-5">
                                    {model.effects.map((effect) => (
                                        <li key={effect}>
                                            <Text as="span" variant="small">
                                                {effect}
                                            </Text>
                                        </li>
                                    ))}
                                </ul>
                            )}
                            {model.statusChanged && (
                                <p className="flex flex-wrap items-center gap-2">
                                    <Text as="span" variant="supporting">
                                        Status:
                                    </Text>
                                    <Badge color={model.statusBeforeColour}>
                                        {model.statusBefore}
                                    </Badge>
                                    <span aria-hidden="true">→</span>
                                    <span className="sr-only">to</span>
                                    <Badge color={model.statusAfterColour}>
                                        {model.statusAfter}
                                    </Badge>
                                </p>
                            )}
                            {model.equipmentChanged && (
                                <Text as="p" variant="small">
                                    {model.equipmentDisposition === "stash"
                                        ? "Moved to the stash"
                                        : "Marked lost"}
                                    :{" "}
                                    {model.equipmentNames.length
                                        ? model.equipmentNames.join(", ")
                                        : "No equipment"}
                                    .
                                </Text>
                            )}
                            {model.equipmentExclusions.length > 0 && (
                                <Text as="p" variant="supporting">
                                    Stayed with the model:{" "}
                                    {model.equipmentExclusions.join(", ")}.
                                </Text>
                            )}
                            {model.note && (
                                <div>
                                    <Text as="p" variant="supporting">
                                        {`Added to ${model.name}'s notes:`}
                                    </Text>
                                    <Text
                                        as="p"
                                        variant="small"
                                        className="whitespace-pre-line"
                                    >
                                        {model.note}
                                    </Text>
                                </div>
                            )}
                        </li>
                    ))}
                </ul>
            </section>
        </PageFrame>
    );
}
