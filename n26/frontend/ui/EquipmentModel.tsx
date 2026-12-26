import type { ComponentProps } from "react";
import type { ModelScreenTab } from "./ModelScreenTabs";
import { ButtonLink, Tally, type QuickSwitcherProps } from "./index";
import { ActionPanels, type ActionPanelData } from "./ActionPanels";
import {
    ModelCard,
    isModelCard,
    FoundingMark,
    type ModelCardData,
} from "./ModelCard";

export type EquipmentModelData = {
    name: string;
    role: string;
    card: ModelCardData;
    tabs: ModelScreenTab[];
    switcher: QuickSwitcherProps;
    budget: {
        activity: string;
        title: string;
        actionLabel: string;
        facts: ComponentProps<typeof Tally>["facts"];
    } | null;
    visitLeft: number | null;
    panels: ActionPanelData[];
};
export function EquipmentModel({
    model,
    cardHidden = false,
    csrfToken,
    frozen,
    countersFrozen,
    pendingTally,
    pendingChoice,
    onTally,
    onChoiceVisibility,
}: {
    model: EquipmentModelData;
    cardHidden?: boolean;
    csrfToken: string;
    frozen: boolean;
    countersFrozen: boolean;
    pendingTally?: string;
    pendingChoice?: string;
    onTally: (assignment: string, change: number, name: string) => void;
    onChoiceVisibility?: ComponentProps<typeof ModelCard>["onChoiceVisibility"];
}) {
    return (
        <div
            className="n26-model-overview xl:sticky xl:top-[calc(var(--n26-sticky-top,3.5rem)+0.75rem)] xl:z-10 xl:max-h-[calc(100dvh-var(--n26-sticky-top,3.5rem)-1.5rem)] xl:overflow-y-auto xl:overscroll-contain xl:has-[[aria-expanded=true]]:z-50 xl:has-[[aria-expanded=true]]:overflow-visible"
            hidden={cardHidden && !model.panels.length}
        >
            <div hidden={cardHidden} className="contents">
                <ModelCard
                    card={model.card}
                    csrfToken={csrfToken}
                    frozen={frozen}
                    countersFrozen={countersFrozen}
                    pendingTally={pendingTally}
                    pendingChoice={pendingChoice}
                    onTally={onTally}
                    onChoiceVisibility={onChoiceVisibility}
                />
            </div>
            {!!model.panels.length && <ActionPanels panels={model.panels} />}
        </div>
    );
}
export function EquipmentBudget({
    model,
    tradePointsHref,
}: {
    model: EquipmentModelData;
    tradePointsHref: string;
}) {
    if (!model.budget) return null;
    return (
        <>
            <div className="w-full min-w-0 rounded-box border border-box-border p-3">
                <p className="flex items-start gap-1.5 text-sm font-medium">
                    <FoundingMark />
                    {model.budget.title}
                </p>
                <p className="mt-0.5 text-xs text-muted">
                    {model.name} can spend these trade points at the Trading
                    Post while the {model.budget.actionLabel} action is open.
                    Equipment list purchases do not spend trade points.
                </p>
                <div className="mt-2 text-sm">
                    <Tally facts={model.budget.facts} />
                </div>
            </div>
            {model.visitLeft !== null && (
                <div className="w-full min-w-0 rounded-box border border-box-border p-3">
                    <p className="text-sm font-medium">Trading Post visit</p>
                    <p className="mt-0.5 text-xs text-muted">
                        The visit is open with{" "}
                        <strong>{model.visitLeft} TP</strong> left. Purchases
                        that spend trade points use {model.name}'s personal
                        allowance while the {model.budget.actionLabel} action is
                        open.
                    </p>
                    <ButtonLink
                        href={tradePointsHref}
                        size="xs"
                        className="mt-2"
                    >
                        Manage visit
                    </ButtonLink>
                </div>
            )}
        </>
    );
}

const object = (value: unknown): value is Record<string, unknown> =>
    !!value && typeof value === "object" && !Array.isArray(value);
const texts = (value: Record<string, unknown>, names: string[]) =>
    names.every((name) => typeof value[name] === "string");
const list = (value: unknown, valid: (value: unknown) => boolean): boolean =>
    Array.isArray(value) && value.every(valid);
const href = (value: unknown) => {
    try {
        return (
            typeof value === "string" &&
            new URL(value, window.location.href).origin ===
                window.location.origin
        );
    } catch {
        return false;
    }
};

/** Equip and Options read the same fighter header, switcher and card. */
export function isModelScreen(
    value: unknown,
): value is Record<string, unknown> &
    Pick<EquipmentModelData, "name" | "role" | "card" | "tabs" | "switcher"> {
    if (
        !object(value) ||
        !texts(value, ["name", "role"]) ||
        !isModelCard(value.card) ||
        !object(value.switcher)
    )
        return false;
    const switcher = value.switcher;
    return (
        list(
            value.tabs,
            (tab) =>
                object(tab) &&
                texts(tab, ["label", "href"]) &&
                href(tab.href) &&
                typeof tab.current === "boolean",
        ) &&
        texts(switcher, [
            "heading",
            "menuLabel",
            "placeholder",
            "empty",
            "source",
        ]) &&
        href(switcher.source) &&
        (switcher.next === null || typeof switcher.next === "number") &&
        list(
            switcher.items,
            (item) =>
                object(item) &&
                texts(item, ["label", "href"]) &&
                href(item.href),
        )
    );
}

export function isEquipmentModel(value: unknown): value is EquipmentModelData {
    const fact = (value: unknown) =>
        object(value) &&
        texts(value, ["label", "value", "sub"]) &&
        typeof value.ruled === "boolean" &&
        typeof value.strong === "boolean";
    return (
        isModelScreen(value) &&
        (value.visitLeft === null || typeof value.visitLeft === "number") &&
        (value.budget === null ||
            (object(value.budget) &&
                texts(value.budget, ["activity", "title", "actionLabel"]) &&
                list(value.budget.facts, fact))) &&
        list(
            value.panels,
            (panel) =>
                object(panel) &&
                texts(panel, [
                    "key",
                    "name",
                    "timing",
                    "startHref",
                    "problem",
                ]) &&
                href(panel.startHref) &&
                typeof panel.flagged === "boolean" &&
                (panel.availableUses === null ||
                    typeof panel.availableUses === "number") &&
                list(panel.thresholds, (item) => typeof item === "string") &&
                list(
                    panel.menu,
                    (item) =>
                        object(item) &&
                        texts(item, ["label", "href", "tone"]) &&
                        href(item.href) &&
                        ["default", "danger"].includes(String(item.tone)) &&
                        typeof item.separatorBefore === "boolean",
                ) &&
                list(
                    panel.prices,
                    (price) =>
                        object(price) && texts(price, ["label", "price"]),
                ) &&
                list(
                    panel.drafts,
                    (draft) =>
                        object(draft) &&
                        texts(draft, [
                            "key",
                            "href",
                            "label",
                            "variant",
                            "problem",
                            "threshold",
                            "when",
                            "whenLabel",
                        ]) &&
                        href(draft.href) &&
                        ["default", "primary"].includes(String(draft.variant)),
                ),
        )
    );
}
