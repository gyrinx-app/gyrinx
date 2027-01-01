import { mount as mountRoot } from "../../runtime/mount";
import { CampaignPlayers, type CampaignPlayersProps } from "./CampaignPlayers";

export function mount(element: HTMLElement, props: CampaignPlayersProps) {
    return mountRoot(element, CampaignPlayers, props);
}
