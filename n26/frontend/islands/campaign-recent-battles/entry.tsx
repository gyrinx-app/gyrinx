import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignRecentBattles,
    type CampaignRecentBattlesProps,
} from "./CampaignRecentBattles";

export function mount(element: HTMLElement, props: CampaignRecentBattlesProps) {
    return mountRoot(element, CampaignRecentBattles, props);
}
