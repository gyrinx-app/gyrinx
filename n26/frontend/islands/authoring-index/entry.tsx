import { mount as mountRoot } from "../../runtime/mount";
import { AuthoringIndex, type AuthoringIndexProps } from "./AuthoringIndex";

export function mount(element: HTMLElement, props: AuthoringIndexProps) {
    return mountRoot(element, AuthoringIndex, props);
}
