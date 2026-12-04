import type { ReactNode } from "react";
import { SectionHeading, Text, HelpPopover } from "../../ui";
import type { Credits, Rewards } from "./types";
import { normalizeCredits, normalizeRewards } from "./rewardData";

export function creditsText(amount: Credits | undefined) {
    const normalized = normalizeCredits(amount);
    const dice = normalized.dice;
    const expression = dice
        ? `${dice.count}D${dice.sides}${dice.multiplier !== 1 ? ` × ${dice.multiplier}` : ""}`
        : "";
    return `${expression}${expression && normalized.fixed ? " + " : ""}${normalized.fixed || !expression ? normalized.fixed : ""}¢`;
}

function rewardsText(rewards: Rewards) {
    const summary: string[] = [];
    for (const outcome of ["win", "draw", "loss"] as const) {
        const reward = rewards[outcome];
        const amounts: string[] = [];
        if (reward.credits.fixed || reward.credits.dice)
            amounts.push(creditsText(reward.credits));
        if (reward.reputation) amounts.push(`${reward.reputation} reputation`);
        if (amounts.length)
            summary.push(
                `${{ win: "Win", draw: "Draw", loss: "Loss" }[outcome]}: ${amounts.join(", ")}`,
            );
    }
    const entry = rewards.entry_credits;
    if (entry.fixed || entry.dice)
        summary.push(`Phase entry: ${creditsText(entry)}`);
    return summary.join(" · ");
}

export function PhaseSummary({
    name,
    number,
    count,
    countLabel,
    description,
    effects,
    rewards,
    actions,
    showName = true,
    headingId,
    status,
}: {
    name: string;
    number?: number;
    count?: number;
    countLabel?: string;
    description?: string;
    effects?: string;
    rewards?: Rewards;
    actions?: ReactNode;
    showName?: boolean;
    headingId?: string;
    status?: ReactNode;
}) {
    const rewardSummary = rewardsText(normalizeRewards(rewards));
    const hasHeader = Boolean(
        showName ||
        count !== undefined ||
        rewardSummary ||
        effects ||
        actions ||
        status,
    );
    if (!hasHeader && !description) return null;
    return (
        <div className="min-w-0 w-full">
            {hasHeader && (
                <div className="flex items-start justify-between gap-3">
                    <div className="flex min-h-7 min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-1">
                        {showName && (
                            <SectionHeading
                                level={3}
                                variant="group"
                                id={headingId}
                                tabIndex={headingId ? -1 : undefined}
                                aria-label={
                                    number === undefined
                                        ? undefined
                                        : `Phase ${number}: ${name}`
                                }
                                className="scroll-mt-20 [overflow-wrap:anywhere]"
                            >
                                {number !== undefined && (
                                    <Text
                                        as="span"
                                        variant="muted"
                                        className="tabular-nums"
                                    >
                                        {String(number).padStart(2, "0")}{" "}
                                    </Text>
                                )}
                                {name}
                            </SectionHeading>
                        )}
                        {status}
                        {count !== undefined && (
                            <Text as="span" variant="caption">
                                {count}{" "}
                                {countLabel ??
                                    (count === 1 ? "cycle" : "cycles")}
                            </Text>
                        )}
                        {rewardSummary && (
                            <Text as="span" variant="caption">
                                {rewardSummary}
                            </Text>
                        )}
                    </div>
                    {(effects || actions) && (
                        <Text
                            as="div"
                            variant="caption"
                            className="flex min-h-7 shrink-0 items-center gap-2"
                        >
                            {effects && (
                                <HelpPopover
                                    label={`Phase notes for ${name}`}
                                    triggerContent="Phase notes"
                                    clampHeight
                                    placement="top"
                                >
                                    <p className="whitespace-pre-wrap [overflow-wrap:anywhere]">
                                        {effects}
                                    </p>
                                </HelpPopover>
                            )}
                            {actions}
                        </Text>
                    )}
                </div>
            )}
            {description && (
                <Text
                    variant="supporting"
                    className={`${hasHeader ? "mt-1 " : ""}whitespace-pre-wrap [overflow-wrap:anywhere]`}
                >
                    {description}
                </Text>
            )}
        </div>
    );
}
