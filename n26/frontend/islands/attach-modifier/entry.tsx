import { mount as mountRoot } from "../../runtime/mount";
import { AttachModifier, type AttachModifierProps } from "./AttachModifier";

export function mount(element: HTMLElement, props: AttachModifierProps) {
    return mountRoot(element, AttachModifier, props);
}
