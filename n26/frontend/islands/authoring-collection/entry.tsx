import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringCollection,
    type AuthoringCollectionProps,
} from "./AuthoringCollection";

export function mount(element: HTMLElement, props: AuthoringCollectionProps) {
    return mountRoot(element, AuthoringCollection, props);
}
