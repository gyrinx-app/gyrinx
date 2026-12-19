import type { ComponentProps } from "react";
import {
    UndoApplied,
    type Mark,
    type ActivityControls,
} from "./ActivityChanges";
import {
    Stack,
    Alert,
    Button,
    ButtonLink,
    Card,
    FieldErrors,
    Link,
    SectionHeading,
    Tally,
    Text,
    InlineGroup,
} from "../../ui";
import { ActionPanels, type ActionPanelData } from "../../ui/ActionPanels";
import { FoundingMark } from "../../ui/ModelCard";

type DateLabel = { iso: string; relative: string; absolute: string };
type RankSummary = {
    id: string;
    table: string;
    counter: string;
    value: number | null;
    title: string;
    nextThreshold: number | null;
    nextTitle: string;
    remaining: number | null;
};
type HireTime = {
    act: "start" | "reopen" | "finish";
    activityId: string;
    url: string;
    title: string;
    about: string;
    revision: string;
    requestKey: string;
    remaining: number;
    label: string;
    facts: ComponentProps<typeof Tally>["facts"];
    equipHref: string;
};

export type FighterActivityData = {
    gangId: string;
    marks: Mark[];
    commandHref: string;
    hireTime: HireTime | null;
    panels: ActionPanelData[];
    missingCounters: { id: string; name: string }[];
    rankSummaries: RankSummary[];
    rankHistory: {
        tableId: string;
        table: string;
        counter: string;
        threshold: number;
        title: string;
        state: string;
        action: string;
        result: string;
        receiptHref: string;
    }[];
    actionHistory: {
        id: string;
        name: string;
        results: {
            id: string;
            label: string;
            href: string;
            detail: string;
            time: DateLabel | null;
            threshold: string;
            reportHref: string;
            appliedByHand: boolean;
            reopenHref: string;
            commandKey: string;
            revision: number;
            undoHref: string;
        }[];
    }[];
    results: {
        name: string;
        kind: string;
        removed: boolean;
        time: DateLabel | null;
    }[];
};

function HistoryDate({ time }: { time: DateLabel }) {
    return (
        <Text
            as="time"
            variant="caption"
            dateTime={time.iso}
            title={time.absolute}
            className="shrink-0"
        >
            {time.relative}
        </Text>
    );
}

function HireTimeCard({
    card,
    controls,
}: {
    card: HireTime;
    controls: ActivityControls;
}) {
    const open = card.act === "finish";
    const problem = controls.problem(card.requestKey);
    return (
        <div
            id="n26-hire-time"
            tabIndex={-1}
            className="scroll-mt-20 scroll-mb-32"
        >
            <Card
                header={
                    <SectionHeading
                        level={2}
                        className="flex items-center gap-2"
                    >
                        {open && <FoundingMark className="size-5" />}
                        {card.title}
                    </SectionHeading>
                }
            >
                <Stack spacing="roomy">
                    <Text variant="supporting">{card.about}</Text>
                    <Tally facts={card.facts} />
                    <div className="border-t border-box-border pt-4">
                        <InlineGroup variant="roomy">
                            {card.equipHref && !problem && (
                                <ButtonLink
                                    href={card.equipHref}
                                    size="sm"
                                    variant="primary"
                                >
                                    Equip model
                                </ButtonLink>
                            )}
                            <Button
                                size="sm"
                                type="button"
                                variant={
                                    open && !problem ? "default" : "primary"
                                }
                                busy={
                                    controls.pending ===
                                    "activity:" + card.requestKey
                                }
                                disabled={controls.blocked}
                                onClick={
                                    problem
                                        ? controls.review
                                        : () => controls.hire(card)
                                }
                            >
                                {problem ? "Refresh actions" : card.label}
                            </Button>
                        </InlineGroup>
                        {problem && <FieldErrors errors={[problem]} />}
                    </div>
                </Stack>
            </Card>
        </div>
    );
}

function RankProgress({ rank }: { rank: RankSummary }) {
    return (
        <section className="py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <div>
                    <Text variant="emphasis">{rank.title || rank.table}</Text>
                    {rank.title && (
                        <Text variant="supporting">{rank.table}</Text>
                    )}
                </div>
                {rank.value !== null && (
                    <Text variant="small" className="tabular-nums">
                        {rank.value} {rank.counter}
                    </Text>
                )}
            </div>
            {rank.value === null && (
                <Text variant="supporting" className="mt-2">
                    {rank.counter} is not being tracked yet.
                </Text>
            )}
            {rank.value !== null && rank.nextThreshold === null && (
                <Text variant="supporting" className="mt-2">
                    Highest rank reached.
                </Text>
            )}
            {rank.value !== null && rank.nextThreshold !== null && (
                <>
                    <Text variant="supporting" className="mt-2">
                        Next rank at {rank.nextThreshold} {rank.counter} (
                        {rank.remaining} to go).
                    </Text>
                    {rank.nextTitle && rank.nextTitle !== rank.title && (
                        <Text variant="caption">
                            Next title is {rank.nextTitle}.
                        </Text>
                    )}
                </>
            )}
        </section>
    );
}

export function FighterActivity({
    activity,
    csrfToken,
    actionUrl,
    controls,
    pendingCounter,
    onTrackProgression,
}: {
    activity: FighterActivityData;
    csrfToken: string;
    actionUrl: string;
    controls: ActivityControls;
    pendingCounter?: string;
    onTrackProgression?: (counterId: string) => void;
}) {
    const latest = activity.actionHistory.find((panel) =>
        panel.results.some(
            (row) => row.appliedByHand && row.id === controls.recent,
        ),
    );
    const applied = latest?.results.find((row) => row.id === controls.recent);
    return (
        <div id="actions" tabIndex={-1} className="space-y-4 scroll-mt-20">
            {activity.hireTime && (
                <HireTimeCard card={activity.hireTime} controls={controls} />
            )}
            {!!activity.rankSummaries.length && (
                <div id="n26-progression-status">
                    <Card header="Progression">
                        <div className="divide-y divide-box-border">
                            {activity.rankSummaries.map((rank) => (
                                <RankProgress key={rank.id} rank={rank} />
                            ))}
                        </div>
                    </Card>
                </div>
            )}
            {latest && applied && (
                <Alert
                    id="n26-recent-activity"
                    className="scroll-mt-20 scroll-mb-32"
                    tabIndex={-1}
                    tone="success"
                    dismissible={false}
                    title={latest.name}
                >
                    Applied by hand
                    {applied.threshold ? " · " + applied.threshold : ""}
                    <UndoApplied
                        controls={controls}
                        name={latest.name}
                        result={applied}
                    />
                </Alert>
            )}
            {!!activity.panels.length && (
                <div
                    id="n26-action-panels"
                    className="scroll-mt-20 scroll-mb-32"
                    tabIndex={-1}
                >
                    <ActionPanels panels={activity.panels} menuWidth="10rem" />
                </div>
            )}
            {!!activity.missingCounters.length && (
                <Card header="Track progression">
                    <Text variant="supporting" className="mb-3">
                        Start a counter at 0, then record increases as this
                        model earns them.
                    </Text>
                    {activity.missingCounters.map((counter) => (
                        <form
                            key={counter.id}
                            method="post"
                            action={actionUrl}
                            data-busy={onTrackProgression ? "off" : undefined}
                            onSubmit={(event) => {
                                if (onTrackProgression) {
                                    event.preventDefault();
                                    if (!pendingCounter)
                                        onTrackProgression(counter.id);
                                }
                            }}
                        >
                            <input
                                type="hidden"
                                name="csrfmiddlewaretoken"
                                value={csrfToken}
                            />
                            <input
                                type="hidden"
                                name="act"
                                value="track-progression"
                            />
                            <input
                                type="hidden"
                                name="counter"
                                value={counter.id}
                            />
                            <Button
                                type="submit"
                                variant="success"
                                size="sm"
                                disabled={controls.blocked || !!pendingCounter}
                                busy={pendingCounter === counter.id}
                            >
                                Track {counter.name}
                            </Button>
                        </form>
                    ))}
                </Card>
            )}
        </div>
    );
}

type ActionHistoryPanel = FighterActivityData["actionHistory"][number];
function ActionHistoryRow({
    result,
    actionName,
    controls,
}: {
    result: ActionHistoryPanel["results"][number];
    actionName: string;
    controls: ActivityControls;
}) {
    return (
        <li>
            <div className="flex items-baseline justify-between gap-3">
                {result.appliedByHand ? (
                    <Text as="span" variant="emphasis">
                        {result.label}
                    </Text>
                ) : (
                    <Link href={result.href}>
                        <Text as="span" variant="emphasis">
                            {result.label}
                        </Text>
                    </Link>
                )}
                {result.time && <HistoryDate time={result.time} />}
            </div>
            {result.threshold && (
                <Text variant="muted" className="mt-0.5">
                    Earned at {result.threshold}.
                </Text>
            )}
            {result.reportHref && (
                <Link href={result.reportHref}>
                    <Text as="span" variant="fine">
                        Originating battle report
                    </Text>
                </Link>
            )}
            {result.appliedByHand ? (
                <UndoApplied
                    controls={controls}
                    name={actionName}
                    result={result}
                />
            ) : (
                result.detail && (
                    <Text variant="muted" className="mt-0.5">
                        {result.detail}
                    </Text>
                )
            )}
            {result.undoHref && (
                <Link href={result.undoHref} className="mt-0.5 inline-block">
                    <Text as="span" variant="fine">
                        Undo
                    </Text>
                </Link>
            )}
        </li>
    );
}

export function FighterHistory({
    activity,
    controls,
}: {
    activity: FighterActivityData;
    controls: ActivityControls;
}) {
    return (
        <>
            {!!activity.actionHistory.length && (
                <div id="n26-action-history">
                    <Card header="Action history">
                        <div className="divide-y divide-box-border">
                            {activity.actionHistory.map((panel) => (
                                <section
                                    key={panel.id}
                                    className="py-4 first:pt-0 last:pb-0"
                                    aria-label={panel.name}
                                >
                                    <SectionHeading level={3} variant="card">
                                        {panel.name}
                                    </SectionHeading>
                                    <Text
                                        as="ul"
                                        variant="small"
                                        className="mt-2 space-y-2"
                                    >
                                        {panel.results.map((result) => (
                                            <ActionHistoryRow
                                                key={result.id}
                                                result={result}
                                                actionName={panel.name}
                                                controls={controls}
                                            />
                                        ))}
                                    </Text>
                                </section>
                            ))}
                        </div>
                    </Card>
                </div>
            )}
            {!!activity.results.length && (
                <div id="n26-result-history">
                    <Card header="Result history">
                        <Text
                            as="ul"
                            variant="small"
                            className="divide-y divide-box-border"
                        >
                            {activity.results.map((result, index) => (
                                <li
                                    key={`${result.time?.iso ?? result.name}-${index}`}
                                    className="py-3 first:pt-0 last:pb-0"
                                >
                                    <div className="flex items-baseline justify-between gap-3">
                                        <Text as="span" variant="emphasis">
                                            {result.name}
                                        </Text>
                                        {result.time && (
                                            <HistoryDate time={result.time} />
                                        )}
                                    </div>
                                    <Text variant="muted" className="mt-0.5">
                                        {result.kind}
                                        {result.removed && " · Removed"}
                                    </Text>
                                </li>
                            ))}
                        </Text>
                    </Card>
                </div>
            )}
            {!!activity.rankHistory.length && (
                <div id="n26-progression-history">
                    <Card
                        header={
                            <>
                                <Text as="span" variant="strong">
                                    Rank history
                                </Text>
                                {activity.rankSummaries.map(
                                    (rank) =>
                                        rank.title && (
                                            <Text
                                                as="span"
                                                key={rank.id}
                                                variant="supporting"
                                                className="ml-2"
                                            >
                                                {rank.title}
                                            </Text>
                                        ),
                                )}
                            </>
                        }
                    >
                        <Text
                            as="ol"
                            variant="small"
                            className="divide-y divide-box-border"
                        >
                            {activity.rankHistory.map(
                                (rank, index, history) => (
                                    <li
                                        key={`${rank.tableId}-${index}`}
                                        className="py-3 first:pt-0 last:pb-0"
                                    >
                                        {rank.tableId !==
                                            history[index - 1]?.tableId && (
                                            <Text
                                                variant="caption"
                                                className="mb-1"
                                            >
                                                {rank.table}
                                            </Text>
                                        )}
                                        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                                            <Text variant="emphasis">
                                                {rank.threshold} {rank.counter}
                                                {rank.title &&
                                                    ` · ${rank.title}`}
                                            </Text>
                                            <Text as="span" variant="muted">
                                                {rank.state}
                                            </Text>
                                        </div>
                                        <Text variant="muted">
                                            {rank.action}
                                            {rank.result && ` · ${rank.result}`}
                                        </Text>
                                        {rank.receiptHref && (
                                            <Link href={rank.receiptHref}>
                                                View receipt
                                            </Link>
                                        )}
                                    </li>
                                ),
                            )}
                        </Text>
                    </Card>
                </div>
            )}
        </>
    );
}
