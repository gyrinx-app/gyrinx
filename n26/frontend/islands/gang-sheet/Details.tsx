import { Fragment } from "react";
import {
    SectionHeading,
    Spinner,
    Text,
    Button,
    ButtonLink,
    Card,
    ChoiceDismiss,
    HelpPopover,
    Icon,
    IncomeTooltip,
    Link,
    NameList,
    Tooltip,
} from "../../ui";
import type {
    Campaign,
    Detail,
    Part,
    Sequence,
    SheetChoice,
    SheetCounter,
} from "./sheet";
import type { MouseEvent } from "react";

export type DetailActions = {
    onEdit: (
        event: MouseEvent<HTMLAnchorElement>,
        kind: "label" | "counter",
    ) => void;
    step: (counter: SheetCounter, change: number) => void;
    busy: string;
    saving?: string;
    waiting: number;
};

function Choice({
    part,
    gang,
    controls,
}: {
    part: SheetChoice;
    gang: boolean;
    controls: DetailActions;
}) {
    const choice = part.control;
    const display = part.dismissed ? "Dismissed" : part.value || "—";
    const edit = `Edit ${choice.label}${part.holding ? " for " + part.holding : ""}`;
    return (
        <span className="inline-flex min-w-0 max-w-full items-center align-baseline">
            {gang && choice.href ? (
                <ButtonLink
                    href={choice.href}
                    size="xs"
                    variant="ghost"
                    className="max-w-full whitespace-normal! text-left"
                >
                    {choice.resolved
                        ? part.value
                        : choice.followsStatus
                          ? "Resolve →"
                          : "Choose"}
                </ButtonLink>
            ) : (
                <span className="min-w-0 break-words">{display}</span>
            )}
            <ChoiceDismiss choice={choice} />
            {!gang && choice.href && (
                <ButtonLink
                    size="xs"
                    variant="text"
                    href={choice.href}
                    aria-label={edit}
                    className="n26-edit-link"
                    busy={controls.busy === choice.href}
                    onClick={
                        part.holding
                            ? undefined
                            : (event) => controls.onEdit(event, "label")
                    }
                >
                    <Icon name="pencil" className="" />
                </ButtonLink>
            )}
        </span>
    );
}

function Counter({
    part,
    controls,
}: {
    part: SheetCounter;
    controls: DetailActions;
}) {
    const saving = !!controls.saving && part.assignment === controls.saving;
    return (
        <span
            id={part.assignment ? `n26-counter-${part.assignment}` : undefined}
        >
            {part.income ? (
                <IncomeTooltip {...part.income} />
            ) : (
                <span data-counter-value>{part.value}</span>
            )}
            {part.href && (
                <span className="ms-1 inline-flex items-center gap-1 align-middle">
                    {[-1, 1].map((change) => (
                        <Button
                            key={change}
                            size="xs"
                            variant="default"
                            className="py-0!"
                            disabled={
                                (!!controls.saving && !saving) ||
                                (change < 0 && !part.tallied)
                            }
                            aria-label={
                                change < 0
                                    ? `Take one off ${part.name}`
                                    : `Add one to ${part.name}`
                            }
                            onClick={() => controls.step(part, change)}
                        >
                            <span aria-hidden="true">
                                {change < 0 ? "−" : "+"}
                            </span>
                        </Button>
                    ))}
                </span>
            )}
            {part.href && (
                <span className="ms-1 inline-flex size-3 shrink-0 align-middle">
                    {saving && (
                        <Spinner
                            label={
                                controls.waiting
                                    ? `Saving ${controls.waiting + 1} changes to ${part.name}`
                                    : `Saving ${part.name}`
                            }
                        />
                    )}
                </span>
            )}
            {part.adjustHref && (
                <ButtonLink
                    size="xs"
                    variant="text"
                    href={part.adjustHref}
                    onClick={(event) => controls.onEdit(event, "counter")}
                    busy={controls.busy === part.adjustHref}
                    aria-label={`Edit ${part.name}`}
                    className="n26-edit-link"
                >
                    <Icon name="pencil" className="" />
                </ButtonLink>
            )}
        </span>
    );
}

function Value({
    part,
    gang,
    controls,
}: {
    part: Part;
    gang: boolean;
    controls: DetailActions;
}) {
    switch (part.kind) {
        case "choice":
            return <Choice part={part} gang={gang} controls={controls} />;
        case "counter":
            return <Counter part={part} controls={controls} />;
        case "assets": {
            if (!part.names.length) return <>None</>;
            const names = <NameList label={part.label} names={part.names} />;
            return part.href ? (
                <Link href={part.href} tone="current">
                    {names}
                </Link>
            ) : (
                names
            );
        }
        case "asset":
            return (
                <>
                    {part.name}
                    {!!part.income && (
                        <Text as="span" variant="muted">
                            {" "}
                            · income {part.income}¢
                        </Text>
                    )}
                </>
            );
        case "names":
            return (
                <>
                    {part.lines.map((line, i) => (
                        <Fragment key={i}>
                            {i > 0 && ", "}
                            {line.explanation ? (
                                <Tooltip label={line.explanation} size="sm">
                                    <span
                                        tabIndex={0}
                                        className="underline decoration-dotted underline-offset-2"
                                    >
                                        {line.text}
                                    </span>
                                </Tooltip>
                            ) : (
                                line.text
                            )}
                        </Fragment>
                    ))}
                </>
            );
    }
}

function Parts({
    row,
    gang = false,
    controls,
}: {
    row: Detail;
    gang?: boolean;
    controls: DetailActions;
}) {
    return (
        <>
            {row.parts.map((part, index) => (
                <Fragment
                    key={
                        part.kind === "choice"
                            ? part.control.key
                            : part.kind === "counter"
                              ? part.assignment || index
                              : index
                    }
                >
                    {index > 0 && ", "}
                    <Value part={part} gang={gang} controls={controls} />
                </Fragment>
            ))}
        </>
    );
}

export function Details({
    rows,
    controls,
}: {
    rows: Detail[];
    controls: DetailActions;
}) {
    if (!rows.length) return null;
    return (
        <section
            id="gang-details"
            tabIndex={-1}
            role="region"
            aria-label="Gang details"
        >
            <Card
                flush
                header={
                    <SectionHeading
                        level={2}
                        variant="compact"
                        className="n26-sheet-heading"
                    >
                        Gang details
                    </SectionHeading>
                }
            >
                <Text
                    as="dl"
                    variant="small"
                    className="divide-y divide-box-border px-4"
                >
                    {rows.map((row, i) => (
                        <div
                            key={i}
                            className="grid grid-cols-2 items-baseline gap-3 py-2.5"
                        >
                            <Text
                                as="dt"
                                variant="muted"
                                className="min-w-0 wrap-anywhere"
                            >
                                {row.label}
                            </Text>
                            <dd className="min-w-0 text-right wrap-anywhere">
                                <Parts row={row} controls={controls} gang />
                            </dd>
                        </div>
                    ))}
                </Text>
            </Card>
        </section>
    );
}

function PostCycle({ sequence: s }: { sequence: Sequence }) {
    const receipt = s.receipt;
    return (
        <section
            id="post-cycle"
            tabIndex={-1}
            className="mx-4 mb-4 mt-1 rounded-box bg-ink-500/5 p-3"
        >
            <Text as="div" variant="small" className="space-y-2">
                <SectionHeading
                    level={3}
                    variant="compact"
                    className="flex flex-wrap items-center gap-2"
                >
                    Post-cycle sequence{" "}
                    <Text as="span" variant="muted">
                        {s.cycle}
                    </Text>
                    <HelpPopover label="About the post-cycle sequence">
                        Collect cycle income and resolve fighter actions for the
                        cycle that just ended. Check entry credits for the new
                        phase.
                    </HelpPopover>
                </SectionHeading>
                <dl className="divide-y divide-box-border">
                    <div className="grid grid-cols-2 gap-3 py-2">
                        <Text as="dt" variant="muted">
                            Cycle income
                        </Text>
                        <dd className="text-right">
                            {s.collected
                                ? "Collected"
                                : s.unlimited
                                  ? "Unlimited credits"
                                  : "Ready to collect"}
                        </dd>
                    </div>
                    <div className="grid grid-cols-2 gap-3 py-2">
                        <Text as="dt" variant="muted">
                            Fighter actions
                        </Text>
                        <dd className="break-words text-right">
                            {s.started_count > 1
                                ? `${s.started_count} actions in progress`
                                : s.started
                                  ? `${s.started} in progress`
                                  : s.available_count === null
                                    ? "Check sequence"
                                    : s.available_count === 0
                                      ? "None available"
                                      : null}
                            {!!s.available_count && (
                                <span className="block">
                                    {s.available_count}{" "}
                                    {s.available_count === 1
                                        ? "fighter"
                                        : "fighters"}{" "}
                                    with actions
                                </span>
                            )}
                        </dd>
                    </div>
                    <div className="grid grid-cols-2 gap-3 py-2">
                        <Text as="dt" variant="muted">
                            Phase entry credits
                        </Text>
                        <dd className="break-words text-right">
                            {receipt ? (
                                <HelpPopover
                                    label={receipt.label}
                                    triggerContent={receipt.triggerContent}
                                    cta={receipt.cta ?? undefined}
                                    clampHeight
                                >
                                    {receipt.paragraphs.map((row, i) => (
                                        <p key={i}>{row}</p>
                                    ))}
                                </HelpPopover>
                            ) : s.pending ? (
                                <>
                                    <span className="block">
                                        Payment pending
                                    </span>
                                    <Link href={s.receipt_href}>
                                        Collect phase credits
                                        <span className="sr-only">
                                            {" "}
                                            for {s.name}
                                        </span>
                                    </Link>
                                </>
                            ) : s.unlimited ? (
                                "Unlimited credits"
                            ) : (
                                "No automatic payment"
                            )}
                        </dd>
                    </div>
                </dl>
                <div className="border-t border-box-border pt-2 text-right">
                    <Link href={s.href}>
                        {s.started ? "Resume sequence" : "View sequence"}
                    </Link>
                </div>
            </Text>
        </section>
    );
}

export function CampaignBlock({
    campaign: c,
    controls,
}: {
    campaign: Campaign;
    controls: DetailActions;
}) {
    return (
        <div id="n26-campaign-state" tabIndex={-1} className="min-w-0">
            <Card
                flush
                header={
                    <SectionHeading
                        level={2}
                        variant="compact"
                        className="n26-sheet-heading break-words"
                    >
                        Campaign{" "}
                        <Text as="span" variant="muted" aria-hidden="true">
                            ·
                        </Text>{" "}
                        {c.href ? (
                            <Link
                                href={c.href}
                                underline="always"
                                trailing={
                                    <Icon
                                        name="arrow-right"
                                        className="size-3.5 shrink-0"
                                    />
                                }
                                className="inline-flex max-w-full items-center gap-1.5"
                            >
                                {c.name}
                            </Link>
                        ) : (
                            c.name
                        )}
                    </SectionHeading>
                }
            >
                <Text
                    as="dl"
                    variant="small"
                    className="divide-y divide-box-border px-4"
                >
                    {c.cycle && (
                        <div className="grid grid-cols-2 items-baseline gap-3 py-2.5">
                            <Text
                                as="dt"
                                variant="muted"
                                className="break-words"
                            >
                                Phase and cycle
                            </Text>
                            <dd className="break-words text-right">
                                <span className="block">{c.cycle.phase}</span>
                                <Link href={c.cycle.href}>{c.cycle.name}</Link>
                            </dd>
                        </div>
                    )}
                    {c.rows.map((row, i) => (
                        <div
                            key={i}
                            className={`grid items-baseline py-2.5 ${row.grouped ? "grid-cols-1 gap-1 sm:grid-cols-[minmax(0,1fr)_minmax(0,2fr)] sm:gap-3" : "grid-cols-2 gap-3"}`}
                        >
                            <Text
                                as="dt"
                                variant="muted"
                                className="min-w-0 break-words"
                            >
                                {row.label}
                            </Text>
                            <dd className="min-w-0 break-words text-right">
                                <Parts row={row} controls={controls} />
                            </dd>
                        </div>
                    ))}
                </Text>
                {c.boons.length > 0 && (
                    <section className="border-t border-box-border px-4 pb-2.5 pt-4">
                        <SectionHeading level={3} variant="compact">
                            Boons
                        </SectionHeading>
                        <Text
                            as="dl"
                            variant="small"
                            className="divide-y divide-box-border"
                        >
                            {c.boons.map((boon) =>
                                (boon.rows.length ? boon.rows : [null]).map(
                                    (row, i) => (
                                        <div
                                            key={boon.key + "-" + i}
                                            className="grid grid-cols-2 items-baseline gap-3 py-2.5"
                                        >
                                            <dt className="min-w-0 break-words">
                                                {boon.name}
                                                {row && boon.showLabels && (
                                                    <Text
                                                        as="span"
                                                        variant="caption"
                                                        className="block"
                                                    >
                                                        {row.label}
                                                    </Text>
                                                )}
                                            </dt>
                                            <dd className="min-w-0 break-words text-right">
                                                {row && (
                                                    <Parts
                                                        row={row}
                                                        controls={controls}
                                                    />
                                                )}
                                                {i === 0 &&
                                                    boon.effects.map(
                                                        (effect, index) => (
                                                            <p key={index}>
                                                                <Text
                                                                    as="span"
                                                                    variant="muted"
                                                                >
                                                                    {
                                                                        effect.name
                                                                    }
                                                                </Text>{" "}
                                                                {effect.text}
                                                            </p>
                                                        ),
                                                    )}
                                            </dd>
                                        </div>
                                    ),
                                ),
                            )}
                        </Text>
                    </section>
                )}
                {c.sequence && <PostCycle sequence={c.sequence} />}
            </Card>
        </div>
    );
}
