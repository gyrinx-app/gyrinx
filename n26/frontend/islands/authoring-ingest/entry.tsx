import { mount as mountRoot } from "../../runtime/mount";
import { AuthoringIngest, type AuthoringIngestProps } from "./AuthoringIngest";

export function mount(element: HTMLElement, props: AuthoringIngestProps) {
    return mountRoot(element, AuthoringIngest, props);
}
