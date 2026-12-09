import { mount as mountRoot } from "../../runtime/mount";
import {
    TerritoryBoonChoices,
    type TerritoryBoonChoicesProps,
} from "./TerritoryBoonChoices";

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
        onRefresh: () => loadChoices(props, controller.signal),
    });
    return () => {
        controller.abort();
        dispose();
    };
}
