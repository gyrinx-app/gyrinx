import { mount as mountRoot } from "../../runtime/mount";
import { CampaignTables, type CampaignTablesProps } from "./CampaignTables";

export function mount(element: HTMLElement, props: CampaignTablesProps) {
    return mountRoot(element, CampaignTables, props);
}
