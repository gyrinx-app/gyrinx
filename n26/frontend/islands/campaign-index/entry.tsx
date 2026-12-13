import { mount as mountRoot } from "../../runtime/mount";
import { CampaignIndex, type CampaignIndexProps } from "./CampaignIndex";

export function mount(element: HTMLElement, props: CampaignIndexProps) {
    return mountRoot(element, CampaignIndex, props);
}
