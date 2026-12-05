import { mount as mountRoot } from "../../runtime/mount";
import { InviteUser, type InviteUserProps } from "./InviteUser";

export function mount(element: HTMLElement, props: InviteUserProps) {
    return mountRoot(element, InviteUser, props);
}
