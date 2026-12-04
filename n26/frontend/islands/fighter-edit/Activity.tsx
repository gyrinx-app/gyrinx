import type { ComponentProps } from "react";
import {
    Stack,
    Button,
    ButtonLink,
    Card,
    Icon,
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
    help: string;
    label: string;
    facts: ComponentProps<typeof Tally>["facts"];
    marked: boolean;
    equipHref: string;
};

export type FighterActivityData = {
    gangId: string;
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
    csrfToken,
}: {
    card: HireTime;
    csrfToken: string;
}) {
    const open = card.act === "finish";
    const form = (
        <form method="post" action={card.url}>
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="act" value={card.act} />
            <input type="hidden" name="activity" value={card.activityId} />
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <Button
                    size="sm"
                    variant={open ? "default" : "primary"}
                    type="submit"
                >
                    <span className="flex items-center gap-1.5">
                        {open && <Icon name="check" strokeWidth={2.5} />}
                        {card.label}
                    </span>
                </Button>
                {card.help && !card.equipHref && (
                    <Text variant="supporting">{card.help}</Text>
                )}
            </div>
        </form>
    );
    if (!open) {
        return (
            <Card header={card.title}>
                <Text variant="supporting" className="mb-3">
                    {card.about}
                </Text>
                {form}
            </Card>
        );
    }
    return (
        <Card
            header={
                <>
                    <Text variant="eyebrow">Action</Text>
                    <SectionHeading
                        level={2}
                        className="flex items-center gap-2"
                    >
                        {card.marked && <FoundingMark className="size-5" />}
                        {card.title}
                    </SectionHeading>
                    {card.about && (
                        <Text variant="supporting" className="mt-1">
                            {card.about}
                        </Text>
                    )}
                </>
            }
        >
            <Stack spacing="roomy">
                {!!card.facts.length && <Tally facts={card.facts} />}
                {card.equipHref && card.help && (
                    <Text variant="supporting">{card.help}</Text>
                )}
                <InlineGroup variant="roomy">
                    {card.equipHref && (
                        <ButtonLink
                            href={card.equipHref}
                            size="sm"
                            variant="primary"
                        >
                            Equip model
                        </ButtonLink>
                    )}
                    {form}
                </InlineGroup>
            </Stack>
        </Card>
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
    pendingCounter,
    onTrackProgression,
}: {
    activity: FighterActivityData;
    csrfToken: string;
    actionUrl: string;
    pendingCounter?: string;
    onTrackProgression?: (counterId: string) => void;
}) {
    return (
        <div id="actions" className="space-y-4 scroll-mt-20">
            {activity.hireTime && (
                <HireTimeCard card={activity.hireTime} csrfToken={csrfToken} />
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
            {!!activity.panels.length && (
                <div id="n26-action-panels">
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
                                disabled={!!pendingCounter}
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
    gangId,
    csrfToken,
}: {
    result: ActionHistoryPanel["results"][number];
    actionName: string;
    gangId: string;
    csrfToken: string;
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
                <form
                    method="post"
                    action={result.reopenHref}
                    className="mt-0.5"
                >
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={csrfToken}
                    />
                    <input
                        type="hidden"
                        name="command_key"
                        value={result.commandKey}
                    />
                    <input type="hidden" name="gang_id" value={gangId} />
                    <input
                        type="hidden"
                        name="revision"
                        value={result.revision}
                    />
                    <Button
                        type="submit"
                        variant="ghost"
                        size="xs"
                        aria-label={`Undo marking ${actionName} as applied by hand`}
                    >
                        Undo
                    </Button>
                </form>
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
    csrfToken,
}: {
    activity: FighterActivityData;
    csrfToken: string;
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
                                                gangId={activity.gangId}
                                                csrfToken={csrfToken}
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
