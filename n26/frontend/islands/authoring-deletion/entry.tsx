import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringDeletion,
    type AuthoringDeletionProps,
} from "./AuthoringDeletion";

export function mount(element: HTMLElement, props: AuthoringDeletionProps) {
    return mountRoot(element, AuthoringDeletion, props);
}
