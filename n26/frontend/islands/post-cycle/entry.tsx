import { type ReactNode, useEffect, useState } from "react";
import { postForm } from "../../http/command";
import { mount as mountRoot } from "../../runtime/mount";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    InlineGroup,
    Link,
    NativeSelect,
    SectionHeading,
    Table,
    Text,
    WorkflowLayout,
} from "../../ui";

type FighterLabel = { name: string; profile: string };

type Props = {
    gang: string;
    gangHref: string;
    campaign: string;
    campaignHref: string;
    cycle: string;
    arbitrator: boolean;
    phase: string;
    history: { href: string; name: string }[];
    fighters: (FighterLabel & {
        id: string;
        completedActions: string[];
        selectedFor: string[];
        hasAvailableAction: boolean;
        outOfAction?: string;
        actions: { id: string; name: string; key: string }[];
    })[];
    records: (FighterLabel & {
        id: string;
        action: string;
        state: string;
        participation: string[];
        actor: string;
        outcome: string;
        href: string;
        inProgress: boolean;
    })[];
    otherDrafts: (FighterLabel & {
        id: string;
        action: string;
        state: string;
        href: string;
    })[];
    paid: boolean;
    collector: string;
    unlimited: boolean;
    quote: string;
    csrf: string;
    income: { amount: number; sources: { name: string; value: number }[] };
};

type IncomeReceipt = Pick<Props, "collector" | "income">;

function isIncomeReceipt(value: unknown): value is IncomeReceipt {
    if (
        !value ||
        typeof value !== "object" ||
        !("collector" in value) ||
        typeof value.collector !== "string" ||
        !("income" in value)
    )
        return false;
    const income = value.income;
    return (
        !!income &&
        typeof income === "object" &&
        "amount" in income &&
        Number.isSafeInteger(income.amount) &&
        "sources" in income &&
        Array.isArray(income.sources) &&
        income.sources.every(
            (source) =>
                source &&
                typeof source.name === "string" &&
                Number.isSafeInteger(source.value),
        )
    );
}

function showingRecordedActions() {
    return new URLSearchParams(location.search).get("actions") === "recorded";
}

function FighterName({ name, profile }: FighterLabel) {
    return (
        <>
            <strong className="whitespace-normal wrap-anywhere">{name}</strong>
            {profile && profile !== name && (
                <Text
                    as="div"
                    variant="supporting"
                    className="whitespace-normal wrap-anywhere"
                >
                    {profile}
                </Text>
            )}
        </>
    );
}

function FighterActionControls({
    detail,
    children,
}: {
    detail: ReactNode;
    children: ReactNode;
}) {
    return (
        <div className="max-w-92">
            <InlineGroup>
                <div className="min-w-0 flex-1 basis-28">{detail}</div>
                <div className="ml-auto w-18">{children}</div>
            </InlineGroup>
        </div>
    );
}

function FighterActionPicker({
    fighter,
    pending,
    submit,
}: {
    fighter: Props["fighters"][number];
    pending: string | null;
    submit: (key: string, fields: Record<string, string>) => void;
}) {
    const [selectedId, setSelectedId] = useState(() => {
        const requested = new URLSearchParams(location.search).get("action");
        return (
            fighter.actions.find((action) => action.id === requested)?.id ??
            (fighter.actions.length === 1 ? fighter.actions[0].id : "")
        );
    });
    const selectedAction = fighter.actions.find(
        (action) => action.id === selectedId,
    );

    return (
        <FighterActionControls
            detail={
                <NativeSelect
                    aria-label={`Action for ${fighter.name}`}
                    controlSize="sm"
                    value={selectedId}
                    disabled={pending !== null}
                    onChange={(event) =>
                        setSelectedId(event.currentTarget.value)
                    }
                >
                    {fighter.actions.length > 1 && (
                        <option value="" disabled>
                            Select action
                        </option>
                    )}
                    {fighter.actions.map((action) => (
                        <option key={action.id} value={action.id}>
                            {action.name}
                        </option>
                    ))}
                </NativeSelect>
            }
        >
            <Button
                size="sm"
                variant={
                    fighter.hasAvailableAction && !fighter.outOfAction
                        ? "primary"
                        : "default"
                }
                className="w-full"
                aria-label={`Start ${selectedAction?.name ?? "action"} for ${fighter.name}`}
                disabled={!selectedAction || pending !== null}
                busy={pending !== null && pending === selectedAction?.key}
                onClick={() => {
                    if (!selectedAction) return;
                    submit(selectedAction.key, {
                        command: "start",
                        fighter: fighter.id,
                        action: selectedAction.id,
                        key: selectedAction.key,
                    });
                }}
            >
                Start
            </Button>
        </FighterActionControls>
    );
}

function FighterRows({
    title,
    fighters,
    pending,
    submit,
}: {
    title: string;
    fighters: Props["fighters"];
    pending: string | null;
    submit: (key: string, fields: Record<string, string>) => void;
}) {
    if (!fighters.length) return null;
    return (
        <tbody>
            {title && (
                <tr className="bg-ink-50 dark:bg-ink-800">
                    <th colSpan={2} scope="rowgroup">
                        <Text as="div" variant="strong">
                            {title}
                        </Text>
                        <Text
                            as="div"
                            variant="supporting"
                            className="whitespace-normal"
                        >
                            Only start an action here if a rule allows it.
                        </Text>
                    </th>
                </tr>
            )}
            {fighters.map((fighter) => (
                <tr key={fighter.id} className="align-top">
                    <th scope="row">
                        <FighterName
                            name={fighter.name}
                            profile={fighter.profile}
                        />
                        {fighter.outOfAction && (
                            <Text
                                as="div"
                                variant="supporting"
                                className="whitespace-normal"
                            >
                                {fighter.outOfAction}
                            </Text>
                        )}
                    </th>
                    <td>
                        <FighterActionPicker
                            fighter={fighter}
                            pending={pending}
                            submit={submit}
                        />
                        {fighter.completedActions.length > 0 && (
                            <Text
                                as="div"
                                variant="supporting"
                                className="mt-1 wrap-anywhere whitespace-normal"
                            >
                                Completed {fighter.completedActions.join(", ")}
                            </Text>
                        )}
                        {fighter.selectedFor.length > 0 && (
                            <Text
                                as="div"
                                variant="supporting"
                                className="wrap-anywhere whitespace-normal"
                            >
                                Action used for {fighter.selectedFor.join(", ")}
                            </Text>
                        )}
                    </td>
                </tr>
            ))}
        </tbody>
    );
}

function Sequence(p: Props) {
    const [receipt, setReceipt] = useState<IncomeReceipt | null>(
        p.paid ? { collector: p.collector, income: p.income } : null,
    );
    const income = receipt?.income ?? p.income;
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
            if (status !== 200) {
                throw new Error(
                    typeof data.error === "string"
                        ? data.error
                        : "Reload to check the sequence.",
                );
            }
            if (fields.command === "income") {
                if (
                    !isIncomeReceipt(data.receipt) ||
                    typeof data.message !== "string"
                )
                    throw new Error(
                        "Try collecting again to check whether the gang received its income.",
                    );
                setReceipt(data.receipt);
                setPending(null);
                window.dispatchEvent(
                    new CustomEvent("toast", {
                        detail: {
                            message: data.message,
                            variant: "success",
                            duration: 4000,
                        },
                    }),
                );
            } else if (typeof data.href === "string") {
                location.assign(data.href);
            } else {
                throw new Error("Reload to check the sequence.");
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

    const available = p.fighters.filter((fighter) => fighter.actions.length);
    const groups = [
        { title: "", fighters: available.filter((f) => !f.outOfAction) },
        {
            title: "Out of action",
            fighters: available.filter((f) => f.outOfAction),
        },
    ];
    const idle = p.fighters.filter((fighter) => !fighter.actions.length);
    const records = p.records;
    const inProgress = [
        ...records
            .filter((record) => record.inProgress && record.href)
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
                                                    <FighterName
                                                        name={record.name}
                                                        profile={record.profile}
                                                    />
                                                </th>
                                                <td className="wrap-anywhere">
                                                    {record.action}
                                                    {record.participation.map(
                                                        (detail) => (
                                                            <Text
                                                                as="div"
                                                                variant="supporting"
                                                                key={detail}
                                                            >
                                                                {detail}
                                                            </Text>
                                                        ),
                                                    )}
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
                                                            {record.inProgress
                                                                ? "Started"
                                                                : "Recorded"}{" "}
                                                            by {record.actor}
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
                                        <th scope="col" className="w-1/3">
                                            Fighter
                                        </th>
                                        <th scope="col">Actions</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {inProgress.map((record) => (
                                        <tr key={record.id}>
                                            <th scope="row">
                                                <FighterName
                                                    name={record.name}
                                                    profile={record.profile}
                                                />
                                            </th>
                                            <td className="wrap-anywhere">
                                                <FighterActionControls
                                                    detail={
                                                        <>
                                                            {record.action}
                                                            <Text
                                                                as="div"
                                                                variant="supporting"
                                                            >
                                                                {record.state}
                                                            </Text>
                                                        </>
                                                    }
                                                >
                                                    <ButtonLink
                                                        href={record.href}
                                                        size="sm"
                                                        variant="default"
                                                        className="w-full"
                                                        aria-label={`Resume ${record.action} for ${record.name}`}
                                                    >
                                                        Resume
                                                    </ButtonLink>
                                                </FighterActionControls>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                                {groups.map((group) => (
                                    <FighterRows
                                        key={group.title}
                                        {...group}
                                        pending={pending}
                                        submit={submit}
                                    />
                                ))}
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
                            {income.sources.map((source, index) => (
                                <tr key={index}>
                                    <td className="wrap-anywhere">
                                        {source.name}
                                    </td>
                                    <td className="whitespace-nowrap text-right tabular-nums">
                                        {source.value}¢
                                    </td>
                                </tr>
                            ))}
                            {income.sources.length === 0 && (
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
                                    <strong>{income.amount}¢</strong>
                                </td>
                            </tr>
                        </tfoot>
                    </Table>
                    <div className="flex justify-end border-t border-box-border px-4 py-3">
                        {receipt ? (
                            <Text variant="supporting">
                                {receipt.collector
                                    ? `Collected by ${receipt.collector}.`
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
