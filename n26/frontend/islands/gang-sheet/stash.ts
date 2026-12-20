import type { SaleOptions } from "../../ui/EquipmentDecisions";
import { object } from "./sheet";

export const stashActions = ["sell", "reassign", "refund", "remove"] as const;
type Kind = (typeof stashActions)[number];

export type StashConfirmation = {
    kind: Kind;
    assignment: string;
    title: string;
    lead: string;
    submit: string;
    revision: string;
    requestKey: string;
    attached: string[];
    destination: "model" | "weapon" | "";
    choices: { pk: string; label: string; status: string; dead: boolean }[];
    sale: SaleOptions | null;
};

export function stashTarget(url: URL) {
    for (const kind of stashActions) {
        const assignment = url.searchParams.get(kind);
        if (assignment) return { kind, assignment };
    }
    return null;
}

const text = (value: unknown) => typeof value === "string" && value.length > 0;

export function validStash(value: unknown): value is StashConfirmation {
    if (!object(value) || !stashActions.some((kind) => kind === value.kind))
        return false;
    const { sale, destination, choices, kind } = value;
    return (
        text(value.assignment) &&
        text(value.revision) &&
        text(value.requestKey) &&
        text(value.title) &&
        text(value.lead) &&
        Array.isArray(value.attached) &&
        value.attached.every(text) &&
        Array.isArray(choices) &&
        choices.every(
            (choice) =>
                text(choice?.pk) &&
                text(choice.label) &&
                typeof choice.status === "string" &&
                typeof choice.dead === "boolean",
        ) &&
        (kind === "reassign"
            ? (destination === "weapon" || destination === "model") &&
              (choices.length ? text(value.submit) : value.submit === "")
            : !choices.length && destination === "" && text(value.submit)) &&
        (sale === null ||
            (kind === "sell" &&
                object(sale) &&
                [
                    sale.keepable,
                    sale.keep_label,
                    sale.keep_detail,
                    sale.sell_all_label,
                    sale.sell_all_detail,
                ].every(text)))
    );
}
