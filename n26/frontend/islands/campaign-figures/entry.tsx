import { mount as mountRoot } from "../../runtime/mount";
import { CampaignFigures, type CampaignFiguresProps } from "./CampaignFigures";

export function mount(element: HTMLElement, props: CampaignFiguresProps) {
    return mountRoot(element, CampaignFigures, props);
}
