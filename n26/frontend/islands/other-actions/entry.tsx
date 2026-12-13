import { mount as mountRoot } from "../../runtime/mount";
import { OtherActions, type OtherActionsProps } from "./OtherActions";

export function mount(element: HTMLElement, props: OtherActionsProps) {
    return mountRoot(element, OtherActions, props);
}
