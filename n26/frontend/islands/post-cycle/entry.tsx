import { useEffect, useRef, useState } from "react";
import { postForm } from "../../http/command";
import { mount as mountRoot } from "../../runtime/mount";
import {
    Alert,
    Breadcrumbs,
    Button,
    Card,
    HelpPopover,
    showSuccessToast,
    NativeSelect,
    SectionHeading,
    Table,
    Text,
    WorkflowLayout,
} from "../../ui";

import { FighterActions } from "./FighterActions";
import { useActionDialog } from "./ActionDialog";
import type { Roster } from "./actions";
import { BeforeActions, type Checks } from "./BeforeActions";

type Props = Roster & {
    checks?: Checks;
    gangHref: string;
    campaign: string;
    campaignHref: string;
    arbitrator: boolean;
    phase: string;
    history: { href: string; name: string }[];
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

function Sequence(initial: Props) {
    const [p, setSequence] = useState(initial);
    const [home] = useState(() => location.pathname);
    const { income } = p;
    const [error, setError] = useState("");
    const feedback = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (error) feedback.current?.focus();
    }, [error]);
    const [pending, setPending] = useState<string | null>(null);
    const latest = useRef<AbortController | null>(null);
    const { dialog, open, openLink } = useActionDialog(
        refresh,
        pending !== null,
    );

    async function refresh() {
        latest.current?.abort();
        const request = new AbortController();
        latest.current = request;
        setPending("refresh");
        setError("");
        try {
            const response = await fetch(home, {
                signal: request.signal,
                headers: { Accept: "application/json" },
                credentials: "same-origin",
                redirect: "error",
            });
            const { props } = await response.json();
            if (
                !response.ok ||
                !isIncomeReceipt(props) ||
                !("fighters" in props) ||
                !Array.isArray(props.fighters) ||
                !("records" in props) ||
                !Array.isArray(props.records) ||
                !("otherDrafts" in props) ||
                !Array.isArray(props.otherDrafts) ||
                !("history" in props) ||
                !Array.isArray(props.history)
            )
                throw new Error();
            if (request.signal.aborted) return;
            setSequence(props as Props);
            setPending(null);
        } catch {
            if (!request.signal.aborted)
                setError(
                    "Could not refresh the sequence. Reload to check the latest actions.",
                );
        }
    }

    async function submit(key: string, fields: Record<string, string>) {
        setPending(key);
        setError("");
        try {
            const { status, data } = await postForm(
                home,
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
            if (fields.command === "decide" && data.resolved === true) {
                await refresh();
            } else if (fields.command === "income") {
                if (
                    !isIncomeReceipt(data.receipt) ||
                    typeof data.message !== "string"
                )
                    throw new Error(
                        "Try collecting again to check whether the gang received its income.",
                    );
                const { collector, income } = data.receipt;
                setSequence({ ...p, collector, income, paid: true });
                setPending(null);
                showSuccessToast(data.message);
            } else if (typeof data.href === "string" && data.href) {
                open(data.href, fields.fighter, true);
                setPending(null);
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
                            value={home}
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
            {dialog}
            {error && (
                <Alert
                    tone="error"
                    dismissible={false}
                    tabIndex={-1}
                    ref={feedback}
                    className="scroll-mt-20"
                >
                    {error}
                    {pending === "refresh" && (
                        <Button size="sm" onClick={refresh}>
                            Retry refresh
                        </Button>
                    )}
                </Alert>
            )}
            <div className="grid min-w-0 grid-cols-1 items-start gap-4 lg:grid-cols-3">
                <div className="grid min-w-0 grid-cols-1 gap-4 lg:col-span-2">
                    {p.checks && (
                        <BeforeActions
                            checks={p.checks}
                            pending={pending}
                            submit={submit}
                        />
                    )}
                    {!p.checks?.pending.length && (
                        <FighterActions
                            roster={p}
                            openLink={openLink}
                            pending={pending}
                            submit={submit}
                        />
                    )}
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
                        {p.paid ? (
                            <HelpPopover
                                label={`${income.amount}¢ received`}
                                triggerContent={`${income.amount}¢ received`}
                                placement="top"
                            >
                                <Text variant="small">
                                    {p.collector
                                        ? `Collected by ${p.collector}.`
                                        : "Income collected."}
                                </Text>
                            </HelpPopover>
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
