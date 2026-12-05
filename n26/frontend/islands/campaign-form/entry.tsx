import { mount as mountRoot } from "../../runtime/mount";
import { CampaignForm, type CampaignFormProps } from "./CampaignForm";

export function mount(element: HTMLElement, props: CampaignFormProps) {
    return mountRoot(element, CampaignForm, props);
}
