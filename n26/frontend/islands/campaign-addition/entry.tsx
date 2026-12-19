import { mount as mountRoot } from "../../runtime/mount";
import {
    AdditionWorkflow,
    type CampaignAdditionProps,
} from "./CampaignAddition";
import { CampaignSettings, type Settings } from "./CampaignSettings";

export function mount(
    element: HTMLElement,
    props: CampaignAdditionProps | Settings,
) {
    return props.kind === "settings"
        ? mountRoot(element, CampaignSettings, props)
        : mountRoot(element, AdditionWorkflow, props);
}
