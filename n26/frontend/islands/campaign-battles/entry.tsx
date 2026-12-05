import { mount as mountRoot } from "../../runtime/mount";
import { CampaignBattles, type CampaignBattlesProps } from "./CampaignBattles";

export function mount(element: HTMLElement, props: CampaignBattlesProps) {
    return mountRoot(element, CampaignBattles, props);
}
