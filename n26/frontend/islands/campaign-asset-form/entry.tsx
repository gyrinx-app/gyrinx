import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignAssetForm,
    type CampaignAssetFormProps,
} from "./CampaignAssetForm";

export function mount(element: HTMLElement, props: CampaignAssetFormProps) {
    return mountRoot(element, CampaignAssetForm, props);
}
