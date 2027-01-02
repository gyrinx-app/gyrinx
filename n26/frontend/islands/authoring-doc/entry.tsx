import { mount as mountRoot } from "../../runtime/mount";
import { AuthoringDoc, type AuthoringDocProps } from "./AuthoringDoc";

export function mount(element: HTMLElement, props: AuthoringDocProps) {
    return mountRoot(element, AuthoringDoc, props);
}
