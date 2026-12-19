import { mount as mountRoot } from "../../runtime/mount";
import {
    applyCampaignChanges,
    registerCampaignDialogLifecycle,
} from "../../ui";
import { CampaignAssets } from "./CampaignAssets";
import type { CampaignAssetsProps } from "./table";

export function mount(element: HTMLElement, props: CampaignAssetsProps) {
    const releaseDialogs = registerCampaignDialogLifecycle();
    const dispose = mountRoot(element, CampaignAssets, {
        ...props,
        refresh: async () => {
            const url = new URL(location.href);
            url.searchParams.set("ownership_summary", "1");
            const response = await fetch(url.pathname + url.search, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
            });
            if (!response.ok || !applyCampaignChanges(await response.json()))
                throw new Error("Could not refresh the campaign");
        },
    });
    return () => {
        releaseDialogs();
        dispose();
    };
}
