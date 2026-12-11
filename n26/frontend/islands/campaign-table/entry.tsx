import { mount as mountRoot } from "../../runtime/mount";
import { CampaignTable, type CampaignTableProps } from "./CampaignTable";

export function mount(element: HTMLElement, props: CampaignTableProps) {
    return mountRoot(element, CampaignTable, props);
}
