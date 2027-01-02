import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringBuiltInProfiles,
    type AuthoringBuiltInProfilesProps,
} from "./AuthoringBuiltInProfiles";

export function mount(
    element: HTMLElement,
    props: AuthoringBuiltInProfilesProps,
) {
    return mountRoot(element, AuthoringBuiltInProfiles, props);
}
