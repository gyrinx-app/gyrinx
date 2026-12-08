import { mount as mountRoot } from "../../runtime/mount";
import {
    TerritoryBoonChoices,
    BoonRefreshRequired,
    type TerritoryBoonChoicesProps,
} from "./TerritoryBoonChoices";

export async function saveTerritoryBoons(
    props: TerritoryBoonChoicesProps,
    values: Record<string, string>,
    signal?: AbortSignal,
) {
    const body = new URLSearchParams({ snapshot: props.snapshot });
    for (const [key, value] of Object.entries(values))
        body.set(`choice_${key}`, value);
    let response: Response;
    try {
        response = await fetch(props.saveUrl, {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "X-CSRFToken": props.csrfToken,
                Accept: "application/json",
            },
            body,
            signal,
        });
    } catch {
        throw new BoonRefreshRequired(
            "Load the latest choices to check whether your boons were saved.",
        );
    }
    if (
        response.redirected ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error("Could not save boons. Reload the page and try again.");
    const result = await response.json();
    if (response.status === 409) throw new BoonRefreshRequired(result.error);
    if (!response.ok)
        throw new Error(result.error || "Could not save boons. Try again.");
    if (!result.editor?.snapshot || !Array.isArray(result.editor.groups))
        throw new Error(
            "Load the latest choices to check whether your boons were saved.",
        );
    signal?.throwIfAborted();
    return result as { editor: TerritoryBoonChoicesProps; message: string };
}

async function loadChoices(
    props: TerritoryBoonChoicesProps,
    signal: AbortSignal,
) {
    const response = await fetch(props.detailUrl, {
        headers: { Accept: "application/json" },
        signal,
    });
    if (
        !response.ok ||
        response.redirected ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error(
            "Reopen the territory to check which choices are available.",
        );
    const { editor } = await response.json();
    if (!editor?.snapshot)
        throw new Error("Reopen the territory to see the current boons.");
    return editor as TerritoryBoonChoicesProps;
}

export function mount(element: HTMLElement, props: TerritoryBoonChoicesProps) {
    const controller = new AbortController();
    const dispose = mountRoot(element, TerritoryBoonChoices, {
        ...props,
        onSave: (
            values: Record<string, string>,
            current: TerritoryBoonChoicesProps,
        ) => saveTerritoryBoons(current, values, controller.signal),
        onRefresh: () => loadChoices(props, controller.signal),
    });
    return () => {
        controller.abort();
        dispose();
    };
}
