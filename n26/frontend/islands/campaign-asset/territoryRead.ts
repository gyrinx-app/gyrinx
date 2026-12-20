import { localUrl, SignInRequired } from "../../choices/choicePage";
import type { CampaignAssetProps, BoonChoice } from "./CampaignAsset";

export type ChoiceContext = {
    key: string;
    scope: string;
    detailUrl: string;
    saveUrl: string;
    recoveryKey: string;
    gangHref: string;
    signInHref: string;
    csrfToken: string;
    dismissals: Record<string, string>;
};

export type TerritoryRead = Pick<
    CampaignAssetProps,
    "details" | "editor" | "boons"
> & {
    choiceContext: ChoiceContext;
};

function hasChoices(row: { choices: BoonChoice[] }) {
    return (
        Array.isArray(row.choices) &&
        row.choices.every(
            (choice) =>
                typeof choice.key === "string" &&
                typeof choice.label === "string" &&
                [choice.href, choice.restoreHref, choice.dismissHref].every(
                    (href) =>
                        typeof href === "string" && (!href || localUrl(href)),
                ),
        )
    );
}

// A retry can return the latest choices, including a different set of groups.
// It must still be the same holder in the same period of ownership.
export function territoryRead(
    value: unknown,
    current: ChoiceContext,
): TerritoryRead {
    const read = value as TerritoryRead;
    const { choiceContext: next, editor, details, boons } = read;
    if (
        !next?.csrfToken ||
        next.key !== current.key ||
        next.scope !== current.scope ||
        next.gangHref !== current.gangHref ||
        next.recoveryKey !== current.recoveryKey ||
        localUrl(next.saveUrl).pathname !==
            localUrl(current.saveUrl).pathname ||
        !next.dismissals ||
        localUrl(next.detailUrl).pathname !==
            localUrl(current.detailUrl).pathname ||
        !localUrl(next.signInHref) ||
        details?.holderHref !== next.gangHref ||
        typeof details.income?.value !== "number" ||
        !Array.isArray(boons) ||
        !boons.every((row) => hasChoices(row) && Array.isArray(row.effects)) ||
        (editor !== null &&
            (!editor?.snapshot ||
                !editor.revision ||
                !editor.requestKey ||
                editor.recoveryKey !== next.recoveryKey ||
                editor.saveUrl !== next.saveUrl ||
                !editor.csrfToken ||
                !Array.isArray(editor.groups) ||
                !editor.groups.length ||
                !editor.groups.every(
                    (group) =>
                        group.key &&
                        typeof group.selected === "string" &&
                        Array.isArray(group.options) &&
                        group.options.every(
                            (option) =>
                                typeof option.label === "string" &&
                                typeof option.value === "string",
                        ),
                ) ||
                !Array.isArray(editor.effects) ||
                !Array.isArray(editor.otherChoices) ||
                !editor.otherChoices.every(hasChoices)))
    )
        throw new Error();
    return { details, editor, boons, choiceContext: next };
}

export async function readTerritory(
    current: ChoiceContext,
    signal?: AbortSignal,
) {
    const response = await fetch(current.detailUrl, {
        headers: { Accept: "application/json" },
        signal,
        credentials: "same-origin",
        cache: "no-store",
        redirect: "manual",
    });
    if (response.type === "opaqueredirect" || response.status === 401)
        throw new SignInRequired();
    if (
        response.status !== 200 ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error();
    return territoryRead(await response.json(), current);
}
