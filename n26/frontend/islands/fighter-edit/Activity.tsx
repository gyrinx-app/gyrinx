import type { ComponentProps } from "react";
import { Button, ButtonLink, Card, Icon, Link, Tally } from "../../ui";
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
        <time
            dateTime={time.iso}
            title={time.absolute}
            className="shrink-0 text-xs text-muted"
        >
            {time.relative}
        </time>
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
                    <p className="text-sm text-muted">{card.help}</p>
                )}
            </div>
        </form>
    );
    if (!open) {
        return (
            <Card header={card.title}>
                <p className="mb-3 text-sm text-muted">{card.about}</p>
                {form}
            </Card>
        );
    }
    return (
        <Card
            header={
                <>
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted">
                        Action
                    </p>
                    <h2 className="flex items-center gap-2 text-lg font-semibold text-ink-900 dark:text-ink-100">
                        {card.marked && <FoundingMark className="size-5" />}
                        {card.title}
                    </h2>
                    {card.about && (
                        <p className="mt-1 text-sm text-muted">{card.about}</p>
                    )}
                </>
            }
        >
            <div className="space-y-4">
                {!!card.facts.length && <Tally facts={card.facts} />}
                {card.equipHref && card.help && (
                    <p className="text-sm text-muted">{card.help}</p>
                )}
                <div className="flex flex-wrap items-center gap-3">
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
                </div>
            </div>
        </Card>
    );
}

function RankProgress({ rank }: { rank: RankSummary }) {
    return (
        <section className="py-3 first:pt-0 last:pb-0">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <div>
                    <p className="font-semibold text-ink-900 dark:text-ink-100">
                        {rank.title || rank.table}
                    </p>
                    {rank.title && (
                        <p className="text-sm text-muted">{rank.table}</p>
                    )}
                </div>
                {rank.value !== null && (
                    <p className="text-sm tabular-nums">
                        {rank.value} {rank.counter}
                    </p>
                )}
            </div>
            {rank.value === null && (
                <p className="mt-2 text-sm text-muted">
                    {rank.counter} is not being tracked yet.
                </p>
            )}
            {rank.value !== null && rank.nextThreshold === null && (
                <p className="mt-2 text-sm text-muted">Highest rank reached.</p>
            )}
            {rank.value !== null && rank.nextThreshold !== null && (
                <>
                    <p className="mt-2 text-sm text-muted">
                        Next rank at {rank.nextThreshold} {rank.counter} (
                        {rank.remaining} to go).
                    </p>
                    {rank.nextTitle && rank.nextTitle !== rank.title && (
                        <p className="text-xs text-muted">
                            Next title is {rank.nextTitle}.
                        </p>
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
                    <p className="mb-3 text-sm text-muted">
                        Start a counter at 0, then record increases as this
                        model earns them.
                    </p>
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
                    <span className="font-medium">{result.label}</span>
                ) : (
                    <Link href={result.href} className="font-medium">
                        {result.label}
                    </Link>
                )}
                {result.time && <HistoryDate time={result.time} />}
            </div>
            {result.threshold && (
                <p className="mt-0.5 text-muted">
                    Earned at {result.threshold}.
                </p>
            )}
            {result.reportHref && (
                <Link href={result.reportHref} className="text-xs">
                    Originating battle report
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
                    <p className="mt-0.5 text-muted">{result.detail}</p>
                )
            )}
            {result.undoHref && (
                <Link
                    href={result.undoHref}
                    className="mt-0.5 inline-block text-xs"
                >
                    Undo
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
                                    <h3 className="font-semibold text-ink-900 dark:text-ink-100">
                                        {panel.name}
                                    </h3>
                                    <ul className="mt-2 space-y-2 text-sm">
                                        {panel.results.map((result) => (
                                            <ActionHistoryRow
                                                key={result.id}
                                                result={result}
                                                actionName={panel.name}
                                                gangId={activity.gangId}
                                                csrfToken={csrfToken}
                                            />
                                        ))}
                                    </ul>
                                </section>
                            ))}
                        </div>
                    </Card>
                </div>
            )}
            {!!activity.results.length && (
                <div id="n26-result-history">
                    <Card header="Result history">
                        <ul className="divide-y divide-box-border text-sm">
                            {activity.results.map((result, index) => (
                                <li
                                    key={`${result.time?.iso ?? result.name}-${index}`}
                                    className="py-3 first:pt-0 last:pb-0"
                                >
                                    <div className="flex items-baseline justify-between gap-3">
                                        <span className="font-medium">
                                            {result.name}
                                        </span>
                                        {result.time && (
                                            <HistoryDate time={result.time} />
                                        )}
                                    </div>
                                    <p className="mt-0.5 text-muted">
                                        {result.kind}
                                        {result.removed && " · Removed"}
                                    </p>
                                </li>
                            ))}
                        </ul>
                    </Card>
                </div>
            )}
            {!!activity.rankHistory.length && (
                <div id="n26-progression-history">
                    <Card
                        header={
                            <>
                                <span className="font-semibold">
                                    Rank history
                                </span>
                                {activity.rankSummaries.map(
                                    (rank) =>
                                        rank.title && (
                                            <span
                                                key={rank.id}
                                                className="ml-2 text-sm text-muted"
                                            >
                                                {rank.title}
                                            </span>
                                        ),
                                )}
                            </>
                        }
                    >
                        <ol className="divide-y divide-box-border text-sm">
                            {activity.rankHistory.map(
                                (rank, index, history) => (
                                    <li
                                        key={`${rank.tableId}-${index}`}
                                        className="py-3 first:pt-0 last:pb-0"
                                    >
                                        {rank.tableId !==
                                            history[index - 1]?.tableId && (
                                            <p className="mb-1 text-xs text-muted">
                                                {rank.table}
                                            </p>
                                        )}
                                        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                                            <p className="font-medium text-ink-900 dark:text-ink-100">
                                                {rank.threshold} {rank.counter}
                                                {rank.title &&
                                                    ` · ${rank.title}`}
                                            </p>
                                            <span className="text-muted">
                                                {rank.state}
                                            </span>
                                        </div>
                                        <p className="text-muted">
                                            {rank.action}
                                            {rank.result && ` · ${rank.result}`}
                                        </p>
                                        {rank.receiptHref && (
                                            <Link href={rank.receiptHref}>
                                                View receipt
                                            </Link>
                                        )}
                                    </li>
                                ),
                            )}
                        </ol>
                    </Card>
                </div>
            )}
        </>
    );
}
