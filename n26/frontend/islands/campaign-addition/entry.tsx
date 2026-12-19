import { mount as mountRoot } from "../../runtime/mount";
import {
    AdditionWorkflow,
    type CampaignAdditionProps,
} from "../../campaign-settings/CampaignAddition";

export function mount(element: HTMLElement, props: CampaignAdditionProps) {
    return mountRoot(element, AdditionWorkflow, props);
}
