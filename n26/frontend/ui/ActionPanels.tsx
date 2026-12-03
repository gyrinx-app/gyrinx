import cotton from "../generated/cotton.json";
import { ActionMenu, type ActionMenuItem } from "./ActionMenu";
import { ButtonLink, Icon } from "./index";

export type ActionPanelData = {
    key: string;
    name: string;
    timing: string;
    flagged: boolean;
    menu: ActionMenuItem[];
    startHref: string;
    prices: Array<{ label: string; price: string }>;
    availableUses: number | null;
    thresholds: string[];
    problem: string;
    drafts: Array<{
        key: string;
        href: string;
        label: string;
        variant: "default" | "primary";
        problem: string;
        threshold: string;
        when: string;
        whenLabel: string;
    }>;
};

export function ActionPanels({
    panels,
    menuWidth,
}: {
    panels: ActionPanelData[];
    menuWidth?: string;
}) {
    if (!panels.length) return null;
    return (
        <div className={cotton.modelCard.panels}>
            <div className="divide-y divide-box-border">
                {panels.map((panel) => (
                    <section key={panel.key} aria-label={panel.name}>
                        <div
                            className={`flex flex-wrap items-center gap-x-3 gap-y-1 px-4 py-3 ${panel.flagged ? "border-b border-box-border bg-blue-50 dark:bg-blue-950/20" : ""}`}
                        >
                            <div className="flex items-center gap-1.5">
                                {panel.flagged && (
                                    <Icon
                                        name="circle-fading-arrow-up"
                                        className="size-4 text-blue-600 dark:text-blue-400"
                                        label="Waiting"
                                    />
                                )}
                                <h3 className="font-semibold">{panel.name}</h3>
                            </div>
                            <div className="ml-auto flex items-center gap-1">
                                <ActionMenu
                                    items={panel.menu}
                                    label={`More for ${panel.name}`}
                                    variant="ghost"
                                    minWidth={menuWidth}
                                />
                                {panel.startHref && (
                                    <ButtonLink
                                        href={panel.startHref}
                                        variant="primary"
                                        size="sm"
                                        aria-label={`Start ${panel.name} flow`}
                                    >
                                        Start →
                                    </ButtonLink>
                                )}
                                {panel.drafts.length === 1 && (
                                    <ButtonLink
                                        href={panel.drafts[0].href}
                                        variant={panel.drafts[0].variant}
                                        size="sm"
                                        aria-label={panel.drafts[0].label}
                                    >
                                        {panel.drafts[0].problem
                                            ? "View"
                                            : "Resume"}{" "}
                                        →
                                    </ButtonLink>
                                )}
                            </div>
                        </div>
                        <div className="space-y-2 px-4 pb-4 pt-3 text-sm">
                            <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-muted">
                                <span>{panel.timing}</span>
                                {panel.prices.map((price, index) => (
                                    <span key={index}>
                                        Price{" "}
                                        <strong className="text-ink-900 tabular-nums dark:text-ink-100">
                                            {price.price}
                                        </strong>
                                        {price.label && ` ${price.label}`}
                                    </span>
                                ))}
                            </p>
                            {!!panel.availableUses && (
                                <div className="space-y-1">
                                    <p className="font-medium">
                                        {panel.availableUses}{" "}
                                        {panel.availableUses === 1
                                            ? "use"
                                            : "uses"}{" "}
                                        available
                                    </p>
                                    {!!panel.thresholds.length && (
                                        <p className="text-muted">
                                            Earned at{" "}
                                            {panel.thresholds.join(", ")}.
                                            {panel.thresholds.length > 1 &&
                                                ` The next use was earned at ${panel.thresholds[0]}.`}
                                        </p>
                                    )}
                                </div>
                            )}
                            {panel.drafts.length === 1 && (
                                <div className="space-y-1 border-t border-box-border pt-3">
                                    <p className="font-medium">
                                        {panel.drafts[0].problem
                                            ? "On hold"
                                            : "In progress"}
                                    </p>
                                    {panel.drafts[0].threshold && (
                                        <p className="text-muted">
                                            Earned at{" "}
                                            {panel.drafts[0].threshold}.
                                        </p>
                                    )}
                                    {panel.drafts[0].problem && (
                                        <p className="text-muted">
                                            {panel.drafts[0].problem}
                                        </p>
                                    )}
                                </div>
                            )}
                            {panel.problem && (
                                <p className="text-muted">{panel.problem}</p>
                            )}
                            {panel.drafts.length > 1 && (
                                <div className="space-y-2">
                                    {panel.drafts.map((draft, index) => (
                                        <div
                                            key={draft.key}
                                            className="flex flex-wrap items-center justify-between gap-2"
                                        >
                                            <time
                                                dateTime={draft.when}
                                                className="text-muted"
                                            >
                                                Started {draft.whenLabel}
                                            </time>
                                            {draft.threshold && (
                                                <span className="text-muted">
                                                    Earned at {draft.threshold}.
                                                </span>
                                            )}
                                            {draft.problem && (
                                                <p className="text-muted">
                                                    {draft.problem}
                                                </p>
                                            )}
                                            <ButtonLink
                                                href={draft.href}
                                                variant={draft.variant}
                                                size="sm"
                                                aria-label={`${draft.label} ${index + 1}`}
                                            >
                                                {draft.problem
                                                    ? "View"
                                                    : "Resume"}{" "}
                                                {index + 1} →
                                            </ButtonLink>
                                        </div>
                                    ))}
                                </div>
                            )}
                        </div>
                    </section>
                ))}
            </div>
        </div>
    );
}
