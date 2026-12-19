import { mount as mountRoot } from "../../runtime/mount";
import { EditAssetType, type EditAssetTypeProps } from "./EditAssetType";
import { CampaignTypes } from "./CampaignTypes";
import type { AssetTypeSettings } from "./settings";

export function mount(
    element: HTMLElement,
    props: EditAssetTypeProps | AssetTypeSettings,
) {
    if ("types" in props) return mountRoot(element, CampaignTypes, props);
    return mountRoot(element, EditAssetType, props);
}
