import type { ReactNode } from "react";
import { AllianceRules } from "../../alliances/Rules";
import {
    HelpPopover,
    InlineGroup,
    Text,
    SectionHeading,
    ActionLinks,
    ActionMenu,
    Button,
    ButtonLink,
    Card,
    Link,
    Tooltip,
} from "../../ui";
import { FoundingMark } from "../../ui/ModelCard";
import type { Activities, AllianceSummary, Sheet } from "./sheet";
import type { Actions } from "./useSheet";

function ActivityCard({
    title,
    history,
    children,
}: {
    title: string;
    history?: ReactNode;
    children: ReactNode;
}) {
    return (
        <Card
            flush
            header={
                <Text as="div" variant="small" className="n26-sheet-heading">
                    <ActionLinks>
                        <SectionHeading level={2} variant="card">
                            {title}
                        </SectionHeading>
                        {history}
                    </ActionLinks>
                </Text>
            }
        >
            <div className="mx-4 divide-y divide-box-border">{children}</div>
        </Card>
    );
}

const activityRow = "n26-activity-row py-3";

export function AlliancePanel({ alliance }: { alliance: AllianceSummary }) {
    const {
        title,
        description,
        action,
        href,
        historyHref,
        benefits,
        drawbacks,
    } = alliance;
    return (
        <section id="roster-alliance" tabIndex={-1} aria-label="Alliance">
            <ActivityCard
                title={title}
                history={
                    historyHref && <Link href={historyHref}>View injuries</Link>
                }
            >
                <Text as="div" variant="fine" className={activityRow}>
                    <span>{description}</span>
                    {href && action && (
                        <ButtonLink size="xs" href={href}>
                            {action}
                        </ButtonLink>
                    )}
                </Text>
                <AllianceRules
                    compact
                    benefits={benefits}
                    drawbacks={drawbacks}
                />
            </ActivityCard>
        </section>
    );
}

function RosterActions({
    square,
    controls,
}: {
    square: Activities;
    controls: Actions;
}) {
    const { founding, visit, steps, startFounding } = square;
    return (
        <section id="roster-activities" tabIndex={-1} aria-label="Actions">
            <ActivityCard
                title="Actions"
                history={<Link href={square.historyHref}>History</Link>}
            >
                {founding && (
                    <div className="n26-founding-row py-3">
                        <div className="flex min-w-0 items-center">
                            <SectionHeading
                                level={3}
                                variant="compact"
                                className="flex items-center gap-1"
                            >
                                <FoundingMark />
                                {founding.title}
                            </SectionHeading>
                            <HelpPopover
                                label={`About ${founding.title}`}
                                clampHeight
                            >
                                <p>{founding.about}</p>
                                <p>{founding.help}</p>
                            </HelpPopover>
                        </div>
                        <Button
                            size="xs"
                            variant="success"
                            busy={controls.pending === "founding"}
                            onClick={() => controls.decide("founding")}
                        >
                            {founding.button_label}
                        </Button>
                    </div>
                )}
                {visit && (
                    <Text as="div" variant="fine" className={activityRow}>
                        <span>
                            Trading Post visit open — {visit.trade_points_left}{" "}
                            TP left
                        </span>
                        <ButtonLink
                            href={visit.href}
                            size="xs"
                            variant="default"
                        >
                            Manage visit
                        </ButtonLink>
                    </Text>
                )}
                {!founding && !visit && !steps.length && (
                    <Text as="p" variant="caption" className="py-3">
                        No action is open.
                    </Text>
                )}
                {steps.map((step) => (
                    <Text
                        as="div"
                        variant="fine"
                        key={step.post || step.href}
                        className={activityRow}
                    >
                        <span>{step.told}</span>
                        {step.post ? (
                            <Button
                                size="xs"
                                variant="default"
                                busy={controls.pending === "clean"}
                                onClick={() => controls.decide("clean")}
                            >
                                {step.verb}
                            </Button>
                        ) : (
                            <ButtonLink
                                size="xs"
                                variant="default"
                                href={step.href}
                                busy={controls.pending === step.href}
                                onClick={
                                    step.href.includes("?ransom=")
                                        ? controls.openStatus
                                        : undefined
                                }
                            >
                                {step.verb}
                            </ButtonLink>
                        )}
                    </Text>
                ))}
                {startFounding && (
                    <Text as="div" variant="fine" className={activityRow}>
                        <span>Equip the gang using founding Trade Points.</span>
                        <Button
                            size="xs"
                            variant="default"
                            onClick={() => controls.decide("founding")}
                            busy={controls.pending === "founding"}
                        >
                            <span className="inline-flex items-center gap-1.5">
                                <FoundingMark /> Spend founding TP
                            </span>
                        </Button>
                    </Text>
                )}
            </ActivityCard>
        </section>
    );
}

function Visit({ sheet }: { sheet: Sheet }) {
    const trade = sheet.links.trade;
    const post = sheet.campaign?.sequence;
    if (!trade || sheet.activities?.visit) return null;
    const blocked =
        "Only one action can be open at a time. Complete Spend founding TP first.";
    return (
        <div className="n26-activity-row border-b border-box-border px-4 py-3">
            <Text as="span" variant="caption">
                {post?.visit_action && !sheet.foundingBlocksVisit
                    ? `Record a Trading Post visit for ${post.cycle}.`
                    : "Not tracking TP"}
            </Text>
            {sheet.foundingBlocksVisit ? (
                <>
                    <Tooltip size="sm" label={blocked}>
                        <span className="inline-block cursor-not-allowed">
                            <Button
                                size="xs"
                                variant="subtle"
                                disabled
                                className="pointer-events-none"
                                aria-describedby="blocked-visit"
                            >
                                Set up Trading Post visit →
                            </Button>
                        </span>
                    </Tooltip>
                    <span className="sr-only" id="blocked-visit">
                        {blocked}
                    </span>
                </>
            ) : post?.visit_action ? (
                <InlineGroup>
                    <ButtonLink
                        size="xs"
                        variant="primary"
                        href={
                            post.href +
                            "?action=" +
                            encodeURIComponent(post.visit_action)
                        }
                    >
                        Choose a fighter
                    </ButtonLink>
                    <ButtonLink
                        size="xs"
                        variant="ghost"
                        href={trade + "?manual=1"}
                    >
                        Set up a manual visit
                    </ButtonLink>
                </InlineGroup>
            ) : (
                <ButtonLink size="xs" variant="default" href={trade}>
                    Set up Trading Post visit →
                </ButtonLink>
            )}
        </div>
    );
}

function Stash({ sheet, controls }: { sheet: Sheet; controls: Actions }) {
    const { links, credits, stash, stashRating } = sheet;
    const manage = links.credits && (
        <Link href={links.credits}>Manage credits</Link>
    );
    return (
        <Card
            flush
            header={
                <Text
                    as="div"
                    variant="small"
                    className="n26-sheet-heading flex flex-col gap-2"
                >
                    <ActionLinks>
                        <SectionHeading level={2} variant="card">
                            Stash
                        </SectionHeading>
                        {links.equip && <Link href={links.equip}>Equip</Link>}
                    </ActionLinks>
                    <dl className="flex flex-col gap-1">
                        {credits !== null && (
                            <div className="flex items-baseline gap-1">
                                <Text as="dt" variant="muted">
                                    Credits
                                </Text>
                                <dd className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                                    <span className="tabular-nums">
                                        {credits}¢
                                    </span>
                                    {manage}
                                </dd>
                            </div>
                        )}
                        <div className="flex flex-wrap items-baseline gap-1">
                            <Text as="dt" variant="muted">
                                Equipment value
                            </Text>
                            <dd className="tabular-nums">{stashRating}¢</dd>
                        </div>
                    </dl>
                    {credits === null && manage}
                </Text>
            }
        >
            <Visit sheet={sheet} />
            {stash.length ? (
                <dl className="flex max-h-80 flex-col gap-1 overflow-y-auto overscroll-contain px-4 py-3 scrollbar-thin">
                    {stash.map((group) => (
                        <Text
                            as="div"
                            variant="fine"
                            key={group.kind}
                            className="flex items-baseline gap-1.5"
                        >
                            <Text
                                as="dt"
                                variant="muted"
                                className="whitespace-nowrap"
                            >
                                {group.kind}
                            </Text>
                            <dd className="min-w-0 flex-1">
                                <ul
                                    className={
                                        group.lines[0]?.menu
                                            ? "flex flex-col gap-1"
                                            : ""
                                    }
                                >
                                    {group.lines.map((line, i) => {
                                        const name = (
                                            <>
                                                {line.text}
                                                {line.rating !== 0 && (
                                                    <span className="tabular-nums">
                                                        {" "}
                                                        {line.rating}¢
                                                    </span>
                                                )}
                                            </>
                                        );
                                        return (
                                            <li
                                                key={line.id || i}
                                                className={
                                                    line.menu
                                                        ? "flex min-h-7 items-center gap-2"
                                                        : "inline"
                                                }
                                            >
                                                <span className="min-w-0 flex-1 break-words">
                                                    {!line.menu &&
                                                        i > 0 &&
                                                        ", "}
                                                    {line.explanation ? (
                                                        <Tooltip
                                                            size="sm"
                                                            label={
                                                                line.explanation
                                                            }
                                                        >
                                                            <span
                                                                tabIndex={0}
                                                                className="underline decoration-dotted underline-offset-2"
                                                            >
                                                                {name}
                                                            </span>
                                                        </Tooltip>
                                                    ) : (
                                                        name
                                                    )}
                                                </span>
                                                {line.menu && (
                                                    <ActionMenu
                                                        {...line.menu}
                                                        onFollow={
                                                            controls.openStash
                                                        }
                                                        busy={line.menu.items.some(
                                                            (item) =>
                                                                item.href ===
                                                                controls.pending,
                                                        )}
                                                    />
                                                )}
                                            </li>
                                        );
                                    })}
                                </ul>
                            </dd>
                        </Text>
                    ))}
                </dl>
            ) : (
                <Text as="p" variant="caption" className="px-4 py-3">
                    Nothing in the stash yet.
                </Text>
            )}
        </Card>
    );
}

export function Sidebar({
    sheet,
    controls,
    panel,
}: {
    sheet: Sheet;
    controls: Actions;
    panel: "actions" | "stash";
}) {
    if (panel === "actions")
        return sheet.activities ? (
            <RosterActions square={sheet.activities} controls={controls} />
        ) : null;
    return (
        <section id="roster-stash" aria-label="Stash" tabIndex={-1}>
            <Stash sheet={sheet} controls={controls} />
        </section>
    );
}
