import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignGrouping,
    type CampaignGroupingProps,
} from "./CampaignGrouping";

export function mount(element: HTMLElement, props: CampaignGroupingProps) {
    return mountRoot(element, CampaignGrouping, props);
}
