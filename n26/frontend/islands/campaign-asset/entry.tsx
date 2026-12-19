import { mount as mountRoot } from "../../runtime/mount";
import { registerCampaignDialogLifecycle } from "../../ui";
import { CampaignAsset, type CampaignAssetProps } from "./CampaignAsset";
import type { TerritoryBoonChoicesProps } from "./TerritoryBoonChoices";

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

export function mount(element: HTMLElement, props: CampaignAssetProps) {
    const releaseDialogs = registerCampaignDialogLifecycle();
    const controller = new AbortController();
    const dispose = mountRoot(element, CampaignAsset, {
        ...props,
        onRefreshEditor: (editor: TerritoryBoonChoicesProps) =>
            loadChoices(editor, controller.signal),
    });
    return () => {
        controller.abort();
        releaseDialogs();
        dispose();
    };
}
