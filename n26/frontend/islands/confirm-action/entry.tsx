import { mount as mountRoot } from "../../runtime/mount";
import { ConfirmAction, type ConfirmActionProps } from "./ConfirmAction";

export function mount(element: HTMLElement, props: ConfirmActionProps) {
    return mountRoot(element, ConfirmAction, props);
}
