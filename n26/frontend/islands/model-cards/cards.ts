import type { FormErrors } from "../../http/command";
import { isModelCard, type ModelCardData } from "../../ui";

export type Gear = { id: string; name: string };
export type EquipmentCard = Gear & {
    card: ModelCardData;
    selected: string[];
    revision: string;
    editHref: string;
    removeHref: string;
    warning: {
        label: string;
        paragraphs: string[];
        tone: "warning";
        cta: { label: string; href: string };
    } | null;
};
export type Task = {
    action: "" | "create" | "edit" | "remove";
    current: string;
};
export type Draft = {
    name: string;
    selected: string[];
    revision: string;
    errors: FormErrors;
};
export type CardsPage = Task & {
    href: string;
    createHref: string;
    viewer: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    gangName: string;
    gangHref: string;
    modelName: string;
    modelHref: string;
    equipmentRevision: string;
    equipment: Gear[];
    cards: EquipmentCard[];
    draft: Draft | null;
};

function local(value: unknown): value is string {
    return (
        typeof value === "string" &&
        value.startsWith("/") &&
        !value.startsWith("//") &&
        !value.includes("\\")
    );
}
function object(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}
function gear(value: unknown): value is Gear & Record<string, unknown> {
    return (
        object(value) &&
        typeof value.id === "string" &&
        typeof value.name === "string"
    );
}
function cardRow(
    value: unknown,
    index: number,
    page: CardsPage,
    ids: Set<string>,
) {
    if (!object(value) || !gear(value)) return false;
    const warning = value.warning;
    return (
        isModelCard(value.card) &&
        value.card.stored.id === "" &&
        typeof value.revision === "string" &&
        (index === 0
            ? value.id === "" &&
              value.editHref === "" &&
              value.removeHref === ""
            : !!value.id &&
              !!value.revision &&
              local(value.editHref) &&
              local(value.removeHref) &&
              value.editHref.startsWith(page.href) &&
              value.removeHref.startsWith(page.href)) &&
        Array.isArray(value.selected) &&
        value.selected.every((id) => typeof id === "string" && ids.has(id)) &&
        (warning === null ||
            (object(warning) &&
                warning.tone === "warning" &&
                typeof warning.label === "string" &&
                Array.isArray(warning.paragraphs) &&
                warning.paragraphs.every((line) => typeof line === "string") &&
                object(warning.cta) &&
                typeof warning.cta.label === "string" &&
                warning.cta.href === page.createHref))
    );
}

/** Only replace this model's cards with a complete response for the same owner. */
export function currentPage(
    value: unknown,
    page: CardsPage,
): value is CardsPage {
    if (
        !object(value) ||
        value.href !== page.href ||
        value.viewer !== page.viewer ||
        value.createHref !== page.createHref ||
        value.recoveryKey !== page.recoveryKey ||
        value.gangHref !== page.gangHref ||
        value.modelHref !== page.modelHref ||
        value.action !== "" ||
        value.current !== "" ||
        value.draft !== null ||
        typeof value.gangName !== "string" ||
        typeof value.modelName !== "string" ||
        typeof value.csrfToken !== "string" ||
        !value.csrfToken ||
        typeof value.requestKey !== "string" ||
        !value.requestKey ||
        typeof value.equipmentRevision !== "string" ||
        !value.equipmentRevision ||
        !Array.isArray(value.equipment) ||
        !value.equipment.every(gear)
    )
        return false;
    const ids = new Set(value.equipment.map((item) => item.id));
    return (
        Array.isArray(value.cards) &&
        value.cards.length > 0 &&
        value.cards.every((card, index) => cardRow(card, index, page, ids)) &&
        new Set(value.cards.map((card) => card.id)).size === value.cards.length
    );
}
export function taskHref(page: CardsPage, task: Task) {
    if (task.action === "create") return page.createHref;
    const card = page.cards.find((item) => item.id === task.current);
    if (task.action === "edit" && card?.id) return card.editHref;
    if (task.action === "remove" && card?.id) return card.removeHref;
    return page.href;
}
export function pathTask(page: CardsPage): Task {
    const path = window.location.pathname;
    if (path === page.createHref) return { action: "create", current: "" };
    for (const card of page.cards) {
        if (card.editHref === path) return { action: "edit", current: card.id };
        if (card.removeHref === path)
            return { action: "remove", current: card.id };
    }
    return { action: "", current: "" };
}
export const selectionKey = (ids: string[]) => [...ids].sort().join(",");
export function selectionNames(
    selected: string[],
    gear: Gear[],
    stored?: URLSearchParams,
) {
    return (
        selected
            .map(
                (id) =>
                    stored?.get(id) ??
                    gear.find((item) => item.id === id)?.name ??
                    "Unavailable equipment",
            )
            .join(", ") || "No equipment selected"
    );
}
