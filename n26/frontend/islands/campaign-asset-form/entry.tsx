import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignAssetWorkflow,
    type CampaignAssetFormProps,
} from "./CampaignAssetForm";

export function mount(element: HTMLElement, props: CampaignAssetFormProps) {
    return mountRoot(element, CampaignAssetWorkflow, props);
}
