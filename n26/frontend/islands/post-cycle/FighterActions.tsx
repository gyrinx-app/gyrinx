import { useEffect, useState } from "react";
import { Button, Card, Icon, SectionHeading, Table, Text } from "../../ui";
import { ActionHistory } from "./ActionHistory";
import { FighterRows, type Controls } from "./FighterRows";
import { groupActions, type FighterGroup, type Roster } from "./actions";

// Reset only the picker whose participation changed.
function groupKey(group: FighterGroup) {
    return [
        group.fighter.id,
        ...group.results.map((r) => r.id),
        "drafts",
        ...group.drafts.map((r) => r.id),
        "selected",
        ...group.selected.map((r) => r.id),
    ].join("/");
}

function showingHistory() {
    return new URLSearchParams(location.search).get("actions") === "recorded";
}

export function FighterActions({
    roster,
    ...controls
}: Controls & { roster: Roster }) {
    const [historyOpen, setHistoryOpen] = useState(showingHistory);
    useEffect(() => {
        function restoreView() {
            setHistoryOpen(showingHistory());
        }
        window.addEventListener("popstate", restoreView);
        return () => window.removeEventListener("popstate", restoreView);
    }, []);

    function showHistory(open: boolean) {
        const url = new URL(location.href);
        if (open) url.searchParams.set("actions", "recorded");
        else url.searchParams.delete("actions");
        history.pushState(history.state, "", url);
        setHistoryOpen(open);
    }

    const { active, resting, idle } = groupActions(roster);
    const visible = [...active, ...resting];
    const results = visible.some(
        (group) => group.results.length || group.selected.length,
    );
    const complete = !visible.some(
        (group) => group.available.length || group.drafts.length,
    );

    return (
        <Card
            flush
            header={
                <div className="-mx-2 flex flex-wrap items-center justify-between gap-2">
                    <SectionHeading level={2} variant="compact">
                        Fighter actions
                    </SectionHeading>
                    <Button
                        id="open-action-history"
                        variant="ghost"
                        size="sm"
                        compact
                        disabled={controls.pending !== null}
                        busy={controls.pending === "refresh"}
                        onClick={() => showHistory(true)}
                    >
                        <Icon name="history" /> History
                    </Button>
                </div>
            }
        >
            {visible.length ? (
                <>
                    <Table hover={false} className="table-fixed max-sm:block">
                        <caption className="sr-only">Fighter actions</caption>
                        <colgroup className="max-sm:hidden">
                            <col className="w-[22%]" />
                            <col className="w-[31%]" />
                            <col />
                            <col className="w-25" />
                        </colgroup>
                        <thead className="max-sm:block">
                            <tr className="max-sm:grid max-sm:grid-cols-[30%_1fr]">
                                <th scope="col">Fighter</th>
                                <th
                                    scope="col"
                                    colSpan={results ? 1 : 2}
                                    className="px-2!"
                                >
                                    Action
                                    {results && (
                                        <span className="sm:hidden">
                                            {" "}
                                            and result
                                        </span>
                                    )}
                                </th>
                                {results && (
                                    <th
                                        scope="col"
                                        className="px-2! max-sm:sr-only"
                                    >
                                        Result
                                    </th>
                                )}
                                <th scope="col" className="max-sm:sr-only">
                                    <span className="sr-only">Controls</span>
                                </th>
                            </tr>
                        </thead>
                        {active.map((group) => (
                            <FighterRows
                                key={groupKey(group)}
                                group={group}
                                {...controls}
                            />
                        ))}
                        {resting.length > 0 && (
                            <tbody className="border-t border-box-border bg-ink-50 max-sm:block dark:bg-ink-800">
                                <tr>
                                    <th colSpan={4} scope="rowgroup">
                                        <Text as="span" variant="summary">
                                            Out of action
                                        </Text>
                                    </th>
                                </tr>
                            </tbody>
                        )}
                        {resting.map((group) => (
                            <FighterRows
                                key={groupKey(group)}
                                group={group}
                                {...controls}
                            />
                        ))}
                    </Table>
                    {complete && (
                        <div className="flex items-center gap-2 border-t border-box-border px-3 py-3">
                            <Icon name="check" tone="muted" />
                            <Text variant="supporting">
                                No available actions left for {roster.cycle}.
                            </Text>
                        </div>
                    )}
                    {idle.length > 0 && (
                        <details className="border-t border-box-border px-4 py-3">
                            <summary className="cursor-pointer">
                                <Text as="span" variant="supporting">
                                    {idle.length}{" "}
                                    {idle.length === 1 ? "fighter" : "fighters"}{" "}
                                    with no actions to start
                                </Text>
                            </summary>
                            <div className="mt-2">
                                <Text variant="small">{idle.join(", ")}</Text>
                            </div>
                        </details>
                    )}
                </>
            ) : (
                <div className="px-4 py-3">
                    <Text variant="supporting">
                        {roster.fighters.length
                            ? "No fighter actions are available to start."
                            : "This gang has no fighters."}
                    </Text>
                </div>
            )}
            {historyOpen && (
                <ActionHistory
                    roster={roster}
                    openLink={controls.openLink}
                    close={() => showHistory(false)}
                />
            )}
        </Card>
    );
}
