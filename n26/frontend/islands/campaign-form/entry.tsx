import { mount as mountRoot } from "../../runtime/mount";
import { CampaignPage, type CampaignPageProps } from "./CampaignPage";

export function mount(element: HTMLElement, props: CampaignPageProps) {
    return mountRoot(element, CampaignPage, props);
}
