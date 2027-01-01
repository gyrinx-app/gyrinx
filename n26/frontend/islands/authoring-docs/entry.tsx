import { mount as mountRoot } from "../../runtime/mount";
import { AuthoringDocs, type AuthoringDocsProps } from "./AuthoringDocs";

export function mount(element: HTMLElement, props: AuthoringDocsProps) {
    return mountRoot(element, AuthoringDocs, props);
}
