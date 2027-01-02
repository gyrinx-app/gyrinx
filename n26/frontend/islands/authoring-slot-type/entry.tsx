import { mount as mountRoot } from "../../runtime/mount";
import {
    AuthoringSlotType,
    type AuthoringSlotTypeProps,
} from "./AuthoringSlotType";

export function mount(element: HTMLElement, props: AuthoringSlotTypeProps) {
    return mountRoot(element, AuthoringSlotType, props);
}
