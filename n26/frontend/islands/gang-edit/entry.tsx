import { mount as mountRoot } from "../../runtime/mount";
import { GangEdit, type GangEditProps } from "./GangEdit";

export function mount(element: HTMLElement, props: GangEditProps) {
    return mountRoot(element, GangEdit, props);
}
