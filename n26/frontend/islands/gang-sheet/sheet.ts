import type { ComponentProps } from "react";
import type { Rule } from "../../alliances/Rules";
import type { StashConfirmation } from "./stash";
import {
    isModelCard,
    type CardChoiceControl,
    type ActionMenuProps,
    type CountedName,
    type GangFiguresData,
    type Member,
    type QuickSwitcherProps,
    type SvgNode,
    type UserLink,
} from "../../ui";
import { isCardChoice } from "../../ui/ModelCard";
import type { StatusDialogData } from "../../ui/StatusDialog";
import type { IncomeTooltipProps } from "../../ui/IncomeTooltip";

export type { Member } from "../../ui";
export type SheetChoice = {
    kind: "choice";
    control: CardChoiceControl;
    value: string;
    holding: string;
    dismissed: boolean;
};
export type SheetCounter = {
    kind: "counter";
    name: string;
    value: number;
    href: string;
    adjustHref: string;
    back: string;
    assignment: string;
    tallied: number;
    income: IncomeTooltipProps | null;
};
export type Part =
    | SheetChoice
    | SheetCounter
    | { kind: "assets"; names: CountedName[]; label: string; href: string }
    | { kind: "asset"; name: string; income: number }
    | { kind: "names"; lines: { text: string; explanation: string }[] };
export type Detail = { label: string; parts: Part[]; grouped: boolean };

export type Budget = {
    title: string;
    lead: string;
    variant: "warning" | "info";
    amount: number | null;
    remaining: number | null;
    revision: string;
    signature: string;
    useHref: string;
    customHref: string;
    dismissHref: string;
};
export type Activities = {
    historyHref: string;
    visit: { trade_points_left: number; href: string } | null;
    founding: {
        title: string;
        action: string;
        about: string;
        help: string;
        button_label: string;
        activity_id: string;
    } | null;
    startFounding: string;
    steps: { told: string; verb: string; href: string; post: string }[];
    recovery: { names: string[]; revision: string } | null;
};
export type Sequence = {
    name: string;
    href: string;
    cycle: string;
    visit_action: string | null;
    collected: boolean;
    unlimited: boolean;
    started: string | null;
    started_count: number;
    available_count: number | null;
    award: number | null;
    receipt: {
        label: string;
        triggerContent: string;
        paragraphs: string[];
        cta?: { label: string; href: string } | null;
    } | null;
    receipt_href: string;
    pending: boolean;
};
export type Campaign = {
    name: string;
    href: string;
    cycle: { phase: string; name: string; href: string } | null;
    rows: Detail[];
    boons: {
        key: string;
        name: string;
        showLabels: boolean;
        rows: Detail[];
        effects: { name: string; text: string }[];
    }[];
    sequence: Sequence | null;
};
export type Confirmation = {
    data: StatusDialogData;
    csrfToken: string;
    cancelUrl: string;
};
export type RenameDialogData = {
    name: string;
    value: string;
    errors: string[];
    actionUrl: string;
    review: string;
    cancelUrl: string;
    csrfToken: string;
};
export type AllianceSummary = {
    title: string;
    historyHref?: string;
    description: string;
    href: string;
    action: string;
    benefits: Rule[];
    drawbacks: Rule[];
};
export type Layout = Partial<import("./cardLayout").Arrangement> & {
    masked?: string[];
    deadStart?: string;
    defaultGroups?: import("./cardLayout").Group[];
    groupVersion?: number;
    previewHref?: string;
    refundable?: string[];
    protected?: string[];
    href: string;
    revision: string;
    custom: boolean;
    roots: Record<string, string>;
    order: string[];
    default: string[];
};

export type Sheet = {
    layout?: Layout;
    gangId: string;
    href: string;
    readHref: string;
    viewer: string;
    csrfToken: string;
    name: string;
    colour: string;
    gangType: string;
    artwork: SvgNode | null;
    owner: ComponentProps<typeof UserLink> | null;
    switcher: QuickSwitcherProps | null;
    figures: GangFiguresData;
    links: Record<
        | "print"
        | "edit"
        | "hire"
        | "equip"
        | "notes"
        | "lore"
        | "tactics"
        | "credits"
        | "trade",
        string
    >;
    menu: ActionMenuProps | null;
    details: Detail[];
    alliance?: AllianceSummary | null;
    budget: Budget | null;
    tactics: string;
    campaign: Campaign | null;
    activities: Activities | null;
    foundingBlocksVisit: boolean;
    credits: number | null;
    stashRating: number;
    stash: {
        kind: string;
        lines: {
            id: string;
            text: string;
            rating: number;
            explanation: string;
            menu: ActionMenuProps | null;
        }[];
    }[];
    members: Member[];
    commands: Record<"budget" | "clean" | "founding" | "stash", string> | null;
    stashConfirmation: StashConfirmation | null;
    signInHref: string;
    confirmation: Confirmation | null;
    renameDialog: RenameDialogData | null;
};

export function object(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}

export function localHref(href: unknown) {
    if (typeof href !== "string") return false;
    try {
        return new URL(href, location.href).origin === location.origin;
    } catch {
        return false;
    }
}

function menu(value: unknown) {
    return (
        value === null ||
        (object(value) &&
            Array.isArray(value.items) &&
            value.items.every(
                (item) =>
                    typeof item?.label === "string" && localHref(item.href),
            ))
    );
}

function validPart(part: unknown): boolean {
    if (!object(part)) return false;
    switch (part.kind) {
        case "choice":
            return isCardChoice(part.control);
        case "counter":
            return (
                Number.isInteger(part.value) &&
                Number.isInteger(part.tallied) &&
                localHref(part.href) &&
                localHref(part.adjustHref) &&
                (!part.href || !!part.assignment) &&
                (!part.income ||
                    (object(part.income) &&
                        (part.income.sources === undefined ||
                            (Array.isArray(part.income.sources) &&
                                part.income.sources.every((s) =>
                                    Array.isArray(s?.parts),
                                )))))
            );
        case "names":
            return (
                Array.isArray(part.lines) &&
                part.lines.every((line) => typeof line?.text === "string")
            );
        case "assets":
            return (
                localHref(part.href) &&
                Array.isArray(part.names) &&
                part.names.every((item) => typeof item?.name === "string")
            );
        case "asset":
            return typeof part.name === "string";
        default:
            return false;
    }
}

function details(value: unknown) {
    return (
        Array.isArray(value) &&
        value.every(
            (row) =>
                typeof row?.label === "string" &&
                Array.isArray(row.parts) &&
                row.parts.every(validPart),
        )
    );
}

function campaign(value: unknown) {
    return (
        value === null ||
        (object(value) &&
            localHref(value.href) &&
            details(value.rows) &&
            Array.isArray(value.boons) &&
            value.boons.every(
                (b) => details(b?.rows) && Array.isArray(b.effects),
            ) &&
            (!value.sequence ||
                (object(value.sequence) && localHref(value.sequence.href))))
    );
}

function management(value: Record<string, unknown>, prior: Sheet) {
    const { commands, activities, budget } = value;
    if (!prior.commands)
        return commands === null && activities === null && budget === null;
    return (
        !!value.csrfToken &&
        object(commands) &&
        commands.clean === prior.commands.clean &&
        commands.stash === prior.commands.stash &&
        value.signInHref === prior.signInHref &&
        commands.founding === prior.commands.founding &&
        commands.budget === prior.commands.budget &&
        object(activities) &&
        Array.isArray(activities.steps) &&
        activities.steps.every(
            (step) => localHref(step?.href) && localHref(step.post),
        ) &&
        (activities.recovery === null ||
            (object(activities.recovery) &&
                Array.isArray(activities.recovery.names) &&
                typeof activities.recovery.revision === "string")) &&
        (budget === null ||
            (object(budget) &&
                typeof budget.revision === "string" &&
                typeof budget.signature === "string" &&
                localHref(budget.dismissHref) &&
                localHref(budget.customHref) &&
                localHref(budget.useHref)))
    );
}

function rules(values: unknown) {
    return (
        Array.isArray(values) &&
        values.every(
            (rule) =>
                object(rule) &&
                typeof rule.title === "string" &&
                typeof rule.summary === "string" &&
                typeof rule.timing === "string",
        )
    );
}

function alliance(value: unknown) {
    return (
        value == null ||
        (object(value) &&
            typeof value.title === "string" &&
            typeof value.description === "string" &&
            localHref(value.href) &&
            (value.historyHref === undefined || localHref(value.historyHref)) &&
            typeof value.action === "string" &&
            rules(value.benefits) &&
            rules(value.drawbacks))
    );
}

export function isSheetForSameGangAndViewer(
    value: unknown,
    prior: Sheet,
): value is Sheet {
    if (
        !object(value) ||
        value.gangId !== prior.gangId ||
        value.viewer !== prior.viewer ||
        value.href !== prior.href ||
        value.readHref !== prior.readHref
    )
        return false;
    const { links, figures, stash, members, switcher, layout } = value;
    if (
        prior.layout &&
        (!object(layout) ||
            layout.href !== prior.layout.href ||
            layout.previewHref !== prior.layout.previewHref ||
            (layout.refundable !== undefined &&
                !Array.isArray(layout.refundable)) ||
            (layout.protected !== undefined &&
                !Array.isArray(layout.protected)) ||
            typeof layout.revision !== "string" ||
            typeof layout.custom !== "boolean" ||
            !object(layout.roots) ||
            (layout.groupVersion !== undefined &&
                !Number.isSafeInteger(layout.groupVersion)) ||
            (layout.groups !== undefined &&
                (!Array.isArray(layout.groups) ||
                    !layout.groups.every(
                        (g) =>
                            object(g) &&
                            typeof g.name === "string" &&
                            typeof g.colour === "string" &&
                            Array.isArray(g.ids) &&
                            g.ids.every(
                                (id: unknown) => typeof id === "string",
                            ),
                    ))) ||
            (layout.panels !== undefined &&
                (!Array.isArray(layout.panels) ||
                    !layout.panels.every((id) =>
                        ["campaign", "stash", "actions"].includes(id),
                    ))) ||
            (layout.hidden !== undefined && !Array.isArray(layout.hidden)) ||
            (layout.masked !== undefined && !Array.isArray(layout.masked)) ||
            (layout.pins !== undefined && !object(layout.pins)) ||
            !Array.isArray(layout.order) ||
            !Array.isArray(layout.default) ||
            !Array.isArray(members) ||
            ![...layout.order, ...layout.default].every(
                (id) =>
                    typeof id === "string" &&
                    members.some((member) => member?.card?.stored?.id === id),
            ))
    )
        return false;
    return (
        typeof value.name === "string" &&
        typeof value.csrfToken === "string" &&
        object(links) &&
        links.edit === prior.links.edit &&
        Object.keys(prior.links).every((k) => localHref(links[k])) &&
        menu(value.menu) &&
        (switcher === null ||
            (object(switcher) && Array.isArray(switcher.items))) &&
        management(value, prior) &&
        object(figures) &&
        Array.isArray(figures.items) &&
        object(figures.roster) &&
        Array.isArray(figures.roster.groups) &&
        Array.isArray(figures.roster.models) &&
        details(value.details) &&
        alliance(value.alliance) &&
        campaign(value.campaign) &&
        Array.isArray(stash) &&
        stash.every(
            (group) =>
                Array.isArray(group?.lines) &&
                group.lines.every(
                    (line: unknown) => object(line) && menu(line.menu),
                ),
        ) &&
        Array.isArray(members) &&
        members.every(
            (row) =>
                isModelCard(row?.card) &&
                localHref(row.editHref) &&
                localHref(row.equipHref) &&
                Array.isArray(row.actions) &&
                menu(row.menu) &&
                Array.isArray(row.lore?.content) &&
                Array.isArray(row.notes?.content),
        )
    );
}
