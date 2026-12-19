import { useState } from "react";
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
import type { Roster } from "./actions";

type Props = Roster & {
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

function Sequence(p: Props) {
    const [receipt, setReceipt] = useState<IncomeReceipt | null>(
        p.paid ? { collector: p.collector, income: p.income } : null,
    );
    const income = receipt?.income ?? p.income;
    const [error, setError] = useState("");
    const [pending, setPending] = useState<string | null>(null);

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
                showSuccessToast(data.message);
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
                    <FighterActions
                        roster={p}
                        pending={pending}
                        submit={submit}
                    />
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
                            <HelpPopover
                                label={`${income.amount}¢ received`}
                                triggerContent={`${income.amount}¢ received`}
                                placement="top"
                            >
                                <Text variant="small">
                                    {receipt.collector
                                        ? `Collected by ${receipt.collector}.`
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
