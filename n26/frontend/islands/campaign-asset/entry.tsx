import { mount as mountRoot } from "../../runtime/mount";
import { openCampaignDialog, registerCampaignDialogLifecycle } from "../../ui";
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
    const source =
        element.closest<HTMLElement>("#n26-campaign-asset-detail") ?? element;
    const releaseDialogs = registerCampaignDialogLifecycle();
    const controller = new AbortController();
    const dispose = mountRoot(element, CampaignAsset, {
        ...props,
        onOpenDialog: (href: string) => openCampaignDialog(source, href),
        onRefreshEditor: () => {
            if (!props.editor)
                return Promise.reject(new Error("No boon editor"));
            return loadChoices(props.editor, controller.signal);
        },
    });
    return () => {
        controller.abort();
        releaseDialogs();
        dispose();
    };
}
