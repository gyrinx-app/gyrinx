import { mount as mountRoot } from "../../runtime/mount";
import {
    RecordCampaignRoll,
    type RecordCampaignRollProps,
} from "./RecordCampaignRoll";

export function mount(element: HTMLElement, props: RecordCampaignRollProps) {
    return mountRoot(element, RecordCampaignRoll, props);
}
