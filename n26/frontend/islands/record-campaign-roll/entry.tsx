import { mount as mountRoot } from "../../runtime/mount";
import { CampaignDice } from "./CampaignDice";
import type { DicePage } from "./dice";

export function mount(element: HTMLElement, props: DicePage) {
    return mountRoot(element, CampaignDice, props);
}
