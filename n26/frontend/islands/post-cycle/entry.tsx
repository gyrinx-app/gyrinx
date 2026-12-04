import { useEffect, useState } from "react";
import { postForm } from "../../http/command";
import { mount as mountRoot } from "../../runtime/mount";
import {
    Alert,
    Breadcrumbs,
    Button,
    Card,
    Link,
    NativeSelect,
    SectionHeading,
    Table,
    Text,
    WorkflowLayout,
} from "../../ui";

type Props = {
    gang: string;
    gangHref: string;
    campaign: string;
    campaignHref: string;
    cycle: string;
    arbitrator: boolean;
    phase: string;
    history: { href: string; name: string }[];
    fighters: {
        id: string;
        name: string;
        completedCount: number;
        actions: { id: string; name: string; key: string; earned: boolean }[];
    }[];
    records: {
        id: string;
        name: string;
        action: string;
        state: string;
        actor: string;
        outcome: string;
        href: string;
        inProgress: boolean;
    }[];
    otherDrafts: {
        id: string;
        name: string;
        action: string;
        state: string;
        href: string;
    }[];
    paid: boolean;
    collector: string;
    unlimited: boolean;
    quote: string;
    csrf: string;
    income: { amount: number; sources: { name: string; value: number }[] };
};

function showingRecordedActions() {
    return new URLSearchParams(location.search).get("actions") === "recorded";
}

function Sequence(p: Props) {
    const [showRecorded, setShowRecorded] = useState(showingRecordedActions);
    const [error, setError] = useState("");
    const [pending, setPending] = useState<string | null>(null);

    useEffect(() => {
        function restoreView() {
            setShowRecorded(showingRecordedActions());
        }
        window.addEventListener("popstate", restoreView);
        return () => window.removeEventListener("popstate", restoreView);
    }, []);

    function selectView(recorded: boolean) {
        const url = new URL(location.href);
        if (recorded) {
            url.searchParams.set("actions", "recorded");
        } else {
            url.searchParams.delete("actions");
        }
        history.pushState(history.state, "", url);
        setShowRecorded(recorded);
    }

    async function submit(key: string, fields: Record<string, string>) {
        setPending(key);
        setError("");
        try {
            const { status, data } = await postForm(
                location.pathname,
                new URLSearchParams(fields),
                p.csrf,
            );
            if (status !== 200 || typeof data.href !== "string") {
                throw new Error(
                    typeof data.error === "string"
                        ? data.error
                        : "Reload to check the sequence.",
                );
            }
            if (fields.command === "income") {
                location.reload();
            } else {
                location.assign(data.href);
            }
        } catch (e) {
            setError(
                e instanceof Error
                    ? e.message
                    : "Reload to check the sequence.",
            );
            setPending(null);
        }
    }

    const available = p.fighters
        .filter((fighter) => fighter.actions.length)
        .sort(
            (a, b) =>
                Number(a.completedCount > 0) - Number(b.completedCount > 0),
        );
    const idle = p.fighters.filter((fighter) => !fighter.actions.length);
    const records = p.records;
    const inProgress = [
        ...records
            .filter((record) => record.inProgress)
            .map((record) => ({ ...record, state: "In progress" })),
        ...p.otherDrafts,
    ];
    const hasWork = available.length > 0 || inProgress.length > 0;
    const cycleSelect = p.history.length > 1;
    const context = [
        p.phase,
        cycleSelect ? "" : p.cycle,
        p.arbitrator ? "Managing as arbitrator" : "",
    ].filter(Boolean);

    return (
        <WorkflowLayout
            fullWidth
            title="Post-cycle sequence"
            lead={context.join(" · ")}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { href: p.campaignHref, label: p.campaign },
                        { href: p.gangHref, label: p.gang },
                    ]}
                />
            }
            actions={
                cycleSelect && (
                    <label className="flex min-w-0 items-center gap-2">
                        <span className="shrink-0">
                            <Text as="span" variant="supporting">
                                Ended cycle
                            </Text>
                        </span>
                        <NativeSelect
                            className="min-w-0"
                            controlSize="sm"
                            value={location.pathname}
                            disabled={pending !== null}
                            onChange={(event) => {
                                const cycle =
                                    p.history[
                                        event.currentTarget.selectedIndex
                                    ];
                                if (cycle) location.assign(cycle.href);
                            }}
                        >
                            {p.history.map((cycle) => (
                                <option key={cycle.href} value={cycle.href}>
                                    {cycle.name}
                                </option>
                            ))}
                        </NativeSelect>
                    </label>
                )
            }
            footer={null}
        >
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
            <div className="grid min-w-0 grid-cols-1 items-start gap-4 lg:grid-cols-3">
                <div className="grid min-w-0 grid-cols-1 gap-4 lg:col-span-2">
                    <Card
                        flush
                        header={
                            <div className="-mx-2 flex flex-wrap items-center justify-between gap-2">
                                <SectionHeading level={2} variant="compact">
                                    Fighter actions
                                </SectionHeading>
                                <NativeSelect
                                    aria-label="Fighter actions view"
                                    className="w-auto! max-w-full"
                                    controlSize="sm"
                                    value={showRecorded ? "recorded" : "todo"}
                                    disabled={pending !== null}
                                    onChange={(event) =>
                                        selectView(
                                            event.target.value === "recorded",
                                        )
                                    }
                                >
                                    <option value="todo">
                                        Available actions
                                    </option>
                                    <option value="recorded">
                                        Recorded actions
                                    </option>
                                </NativeSelect>
                            </div>
                        }
                    >
                        {showRecorded ? (
                            records.length > 0 ? (
                                <Table hover={false} className="relative">
                                    <caption className="sr-only">
                                        Recorded fighter actions
                                    </caption>
                                    <thead>
                                        <tr>
                                            <th scope="col" className="w-1/4">
                                                Fighter
                                            </th>
                                            <th scope="col">Action</th>
                                            <th scope="col">Result</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {records.map((record) => (
                                            <tr
                                                key={record.id}
                                                className="align-top"
                                            >
                                                <th scope="row">
                                                    <strong className="whitespace-normal wrap-anywhere">
                                                        {record.name}
                                                    </strong>
                                                </th>
                                                <td className="wrap-anywhere">
                                                    {record.action}
                                                </td>
                                                <td className="wrap-anywhere">
                                                    <div>
                                                        {record.inProgress
                                                            ? "In progress"
                                                            : record.state ===
                                                                "Completed"
                                                              ? record.outcome ||
                                                                record.state
                                                              : record.state}
                                                    </div>
                                                    {record.actor && (
                                                        <Text
                                                            as="div"
                                                            variant="supporting"
                                                        >
                                                            {record.actor}
                                                        </Text>
                                                    )}
                                                    {record.href && (
                                                        <Link
                                                            href={record.href}
                                                            aria-label={`${record.inProgress ? "Resume" : "View result for"} ${record.action} for ${record.name}`}
                                                        >
                                                            {record.inProgress
                                                                ? "Resume"
                                                                : "View result"}
                                                        </Link>
                                                    )}
                                                </td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </Table>
                            ) : (
                                <div className="px-4 py-3">
                                    <Text variant="supporting">
                                        No fighter actions have been recorded
                                        for this cycle.
                                    </Text>
                                </div>
                            )
                        ) : hasWork ? (
                            <Table
                                hover={false}
                                className="relative table-fixed"
                            >
                                <caption className="sr-only">
                                    Available fighter actions
                                </caption>
                                <thead>
                                    <tr>
                                        <th scope="col" className="w-2/5">
                                            Fighter
                                        </th>
                                        <th scope="col">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {inProgress.map((record) => (
                                        <tr key={record.id}>
                                            <th scope="row">
                                                <strong className="whitespace-normal wrap-anywhere">
                                                    {record.name}
                                                </strong>
                                            </th>
                                            <td className="wrap-anywhere">
                                                <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
                                                    <div>
                                                        {record.action}
                                                        <Text
                                                            as="div"
                                                            variant="supporting"
                                                        >
                                                            {record.state}
                                                        </Text>
                                                    </div>
                                                    <Link
                                                        href={record.href}
                                                        aria-label={`Resume ${record.action} for ${record.name}`}
                                                    >
                                                        Resume
                                                    </Link>
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                    {available.map((fighter) => (
                                        <tr
                                            key={fighter.id}
                                            className="align-top"
                                        >
                                            <th scope="row">
                                                <strong className="whitespace-normal wrap-anywhere">
                                                    {fighter.name}
                                                </strong>
                                                {fighter.completedCount > 0 && (
                                                    <Text
                                                        as="div"
                                                        variant="supporting"
                                                        className="whitespace-normal"
                                                    >
                                                        {fighter.completedCount}{" "}
                                                        {fighter.completedCount ===
                                                        1
                                                            ? "action"
                                                            : "actions"}{" "}
                                                        recorded
                                                    </Text>
                                                )}
                                            </th>
                                            <td>
                                                <div className="flex flex-wrap gap-2">
                                                    {fighter.actions.map(
                                                        (action) => (
                                                            <Button
                                                                key={action.key}
                                                                size="sm"
                                                                className="max-w-full"
                                                                variant={
                                                                    action.earned ||
                                                                    !fighter.completedCount
                                                                        ? "primary"
                                                                        : "default"
                                                                }
                                                                aria-label={`Start ${action.name} for ${fighter.name}`}
                                                                disabled={
                                                                    pending !==
                                                                    null
                                                                }
                                                                busy={
                                                                    pending ===
                                                                    action.key
                                                                }
                                                                onClick={() =>
                                                                    submit(
                                                                        action.key,
                                                                        {
                                                                            command:
                                                                                "start",
                                                                            fighter:
                                                                                fighter.id,
                                                                            action: action.id,
                                                                            key: action.key,
                                                                        },
                                                                    )
                                                                }
                                                            >
                                                                <span className="whitespace-normal wrap-anywhere">
                                                                    {
                                                                        action.name
                                                                    }
                                                                </span>
                                                            </Button>
                                                        ),
                                                    )}
                                                </div>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                        ) : (
                            <div className="px-4 py-3">
                                <Text variant="supporting">
                                    {p.fighters.length
                                        ? "No fighter actions are available to start."
                                        : "This gang has no fighters."}
                                </Text>
                            </div>
                        )}
                        {!showRecorded && idle.length > 0 && hasWork && (
                            <details className="border-t border-box-border px-4 py-3">
                                <summary className="cursor-pointer">
                                    <Text as="span" variant="supporting">
                                        {idle.length}{" "}
                                        {idle.length === 1
                                            ? "fighter"
                                            : "fighters"}{" "}
                                        with no actions to start
                                    </Text>
                                </summary>
                                <div className="mt-2">
                                    <Text variant="small">
                                        {idle
                                            .map((fighter) => fighter.name)
                                            .join(", ")}
                                    </Text>
                                </div>
                            </details>
                        )}
                    </Card>
                </div>
                <Card
                    flush
                    header={
                        <div className="-mx-2">
                            <SectionHeading level={2} variant="compact">
                                Cycle income
                            </SectionHeading>
                        </div>
                    }
                >
                    <Table hover={false} className="relative">
                        <caption className="sr-only">
                            Cycle income breakdown
                        </caption>
                        <thead>
                            <tr>
                                <th scope="col">Source</th>
                                <th scope="col" className="text-right">
                                    Credits
                                </th>
                            </tr>
                        </thead>
                        <tbody>
                            {p.income.sources.map((source, index) => (
                                <tr key={index}>
                                    <td className="wrap-anywhere">
                                        {source.name}
                                    </td>
                                    <td className="whitespace-nowrap text-right tabular-nums">
                                        {source.value}¢
                                    </td>
                                </tr>
                            ))}
                            {p.income.sources.length === 0 && (
                                <tr>
                                    <td colSpan={2}>No income sources.</td>
                                </tr>
                            )}
                        </tbody>
                        <tfoot className="border-t border-box-border">
                            <tr>
                                <th scope="row">
                                    <strong>Total</strong>
                                </th>
                                <td className="text-right tabular-nums">
                                    <strong>{p.income.amount}¢</strong>
                                </td>
                            </tr>
                        </tfoot>
                    </Table>
                    <div className="flex justify-end border-t border-box-border px-4 py-3">
                        {p.paid ? (
                            <Text variant="supporting">
                                {p.collector
                                    ? `Collected by ${p.collector}.`
                                    : "Income collected."}
                            </Text>
                        ) : p.unlimited ? (
                            <Text variant="supporting">
                                This gang has unlimited credits.
                            </Text>
                        ) : (
                            <Button
                                size="sm"
                                variant="primary"
                                disabled={pending !== null}
                                busy={pending === "income"}
                                onClick={() =>
                                    submit("income", {
                                        command: "income",
                                        quote: p.quote,
                                    })
                                }
                            >
                                Collect income
                            </Button>
                        )}
                    </div>
                </Card>
            </div>
        </WorkflowLayout>
    );
}

export function mount(element: HTMLElement, props: Props) {
    return mountRoot(element, Sequence, props);
}
