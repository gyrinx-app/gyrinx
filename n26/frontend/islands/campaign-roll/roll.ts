import type { FormErrors } from "../../http/command";

type RollField = { label: string; helpText: string; value: string };
export type Table = {
    value: string;
    label: string;
    die: string;
    lowest: number;
    highest: number;
    availableCount?: number;
    revision: string;
    faces: Record<string, { name: string; available: boolean } | null>;
};
export type Prompt = {
    kind: "pool" | "starting";
    title: string;
    lead: string;
    href: string;
    action: string;
    assetType: string;
    gangId: string;
    inputId: string;
    table: string;
    tables: Table[];
    count: RollField | null;
    rolled: RollField;
    allocating: boolean;
    avoidDuplicates: {
        label: string;
        helpText: string;
        checked: boolean;
    } | null;
    errors: FormErrors;
    requestKey: string;
    cancelUrl: string;
    poolHref: string;
    focused?: string;
};
export type RollResult = {
    assetType: string;
    gangId: string;
    gangName: string;
    table: string;
    die: string;
    allocating: boolean;
    manual: boolean;
    draws: { name: string; face: number }[];
    href: string;
    nextGang: { label: string; href: string } | null;
    again: string;
};
export type CampaignRollProps = {
    href: string;
    csrfToken: string;
    recoveryKey: string;
    action: string;
    prompt: Prompt | null;
    result: RollResult | null;
    unavailable: string;
};

export function validPrompt(value: unknown): value is Prompt {
    const prompt = value as Prompt | null;
    return (
        !!prompt?.requestKey &&
        !!prompt.assetType &&
        !!prompt.action &&
        !!prompt.rolled &&
        Array.isArray(prompt.tables) &&
        prompt.tables.some((t) => t?.value === prompt.table) &&
        prompt.tables.every((t) => t?.revision && t?.faces && t.value)
    );
}

export function validResult(value: unknown): value is RollResult {
    const result = value as RollResult | null;
    return (
        !!result?.assetType &&
        !!result.href &&
        !!result.table &&
        Array.isArray(result.draws) &&
        result.draws.length > 0 &&
        result.draws.every(
            (draw) =>
                Number.isInteger(draw?.face) && typeof draw?.name === "string",
        )
    );
}

/** Use the original (campaign-scoped) Django read to resolve the retry URL,
 * including when the saved gang has already lost its starting action. */
export function recoveryHref(props: CampaignRollProps) {
    try {
        const data = new URLSearchParams(
            sessionStorage.getItem(props.recoveryKey) ?? "",
        );
        const type = data.get("type");
        const gang = data.get("gang");
        if (
            !type ||
            gang === null ||
            !data.get("request_key") ||
            !data.get("revision") ||
            !["table", "count", "rolled", "avoid_duplicates"].every((field) =>
                data.has(field),
            )
        )
            return "";
        const query = gang
            ? new URLSearchParams({ starting: gang, type })
            : new URLSearchParams({ roll: type });
        return props.href + "?" + query.toString();
    } catch {
        return "";
    }
}
