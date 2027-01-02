import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignCycleSummary,
    type CampaignCycleSummaryProps,
} from "./CampaignCycleSummary";

export function mount(element: HTMLElement, props: CampaignCycleSummaryProps) {
    return mountRoot(element, CampaignCycleSummary, props);
}
