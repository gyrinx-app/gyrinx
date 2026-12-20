import { mount as mountRoot } from "../../runtime/mount";
import { registerCampaignDialogLifecycle } from "../../ui";
import { CampaignAsset, type CampaignAssetProps } from "./CampaignAsset";

export function mount(element: HTMLElement, props: CampaignAssetProps) {
    const releaseDialogs = registerCampaignDialogLifecycle();
    const dispose = mountRoot(element, CampaignAsset, props);
    return () => {
        releaseDialogs();
        dispose();
    };
}
