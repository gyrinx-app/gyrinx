import { mount as mountRoot } from "../../runtime/mount";
import { SideJobDemo } from "./SideJobDemo";

export function mount(element: HTMLElement, props: Record<string, never>) {
    return mountRoot(element, SideJobDemo, props);
}
