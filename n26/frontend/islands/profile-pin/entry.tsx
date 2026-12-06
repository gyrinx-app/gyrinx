import { mount as mountRoot } from "../../runtime/mount";
import { ProfilePin, type ProfilePinProps } from "./ProfilePin";
export function mount(element: HTMLElement, props: ProfilePinProps) {
    return mountRoot(element, ProfilePin, props);
}
