import { mount as mountRoot } from "../../runtime/mount";
import { openCampaignDialog, registerCampaignDialogLifecycle } from "../../ui";
import { CampaignAssets } from "./CampaignAssets";
import type { CampaignAssetsProps } from "./table";

export function mount(element: HTMLElement, props: CampaignAssetsProps) {
    const source = element.closest<HTMLElement>("#n26-campaign-assets");
    const releaseDialogs = registerCampaignDialogLifecycle();
    const dispose = mountRoot(element, CampaignAssets, {
        ...props,
        refresh: () => {
            const url = new URL(location.href);
            url.searchParams.set("ownership_summary", "1");
            return openCampaignDialog(source, url.pathname + url.search);
        },
    });
    return () => {
        releaseDialogs();
        dispose();
    };
}
