import { mount as mountRoot } from "../../runtime/mount";
import { CampaignLog, type CampaignLogProps } from "./CampaignLog";

export function mount(element: HTMLElement, props: CampaignLogProps) {
    return mountRoot(element, CampaignLog, props);
}
