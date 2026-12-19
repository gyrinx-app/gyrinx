import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignLog,
    RecentActivity,
    type CampaignLogProps,
    type RecentProps,
} from "./CampaignLog";

export function mount(
    element: HTMLElement,
    props: CampaignLogProps | RecentProps,
) {
    if ("recent" in props) return mountRoot(element, RecentActivity, props);
    return mountRoot(element, CampaignLog, props);
}
