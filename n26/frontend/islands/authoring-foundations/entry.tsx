import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringFoundations,
    type AuthoringFoundationsProps,
} from "./AuthoringFoundations";

export function mount(element: HTMLElement, props: AuthoringFoundationsProps) {
    return mountRoot(element, AuthoringFoundations, props);
}
