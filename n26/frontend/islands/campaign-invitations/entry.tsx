import { mount as mountRoot } from "../../runtime/mount";
import {
    CampaignInvitations,
    type InvitationPanel,
} from "../../ui/CampaignInvitations";

export function mount(element: HTMLElement, props: InvitationPanel) {
    return mountRoot(element, CampaignInvitations, props);
}
