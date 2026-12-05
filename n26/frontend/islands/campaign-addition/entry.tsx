import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignAddition,
    type CampaignAdditionProps,
} from "./CampaignAddition";

export function mount(element: HTMLElement, props: CampaignAdditionProps) {
    return mountRoot(element, CampaignAddition, props);
}
