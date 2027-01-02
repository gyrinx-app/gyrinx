import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringOptionAdd,
    type AuthoringOptionAddProps,
} from "./AuthoringOptionAdd";

export function mount(element: HTMLElement, props: AuthoringOptionAddProps) {
    return mountRoot(element, AuthoringOptionAdd, props);
}
