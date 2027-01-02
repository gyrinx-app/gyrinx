import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignCycleSummary,
    type CampaignCycleSummaryProps,
} from "./CampaignCycleSummary";

export function mount(element: HTMLElement, props: CampaignCycleSummaryProps) {
    const restored = element
        .querySelector("#post-cycle")
        ?.closest("details")?.open;
    const postCycle = props.postCycle
        ? {
              ...props.postCycle,
              expanded: restored ?? props.postCycle.expanded,
          }
        : null;
    return mountRoot(element, CampaignCycleSummary, { ...props, postCycle });
}
