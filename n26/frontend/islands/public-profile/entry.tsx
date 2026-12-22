import { mount as mountRoot } from "../../runtime/mount";
import { PublicProfile, type PublicProfileProps } from "./PublicProfile";

export function mount(element: HTMLElement, props: PublicProfileProps) {
    return mountRoot(element, PublicProfile, props);
}
