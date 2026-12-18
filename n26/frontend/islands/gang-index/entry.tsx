import { mount as mountRoot } from "../../runtime/mount";
import { GangIndex, type GangIndexProps } from "./GangIndex";

export function mount(element: HTMLElement, props: GangIndexProps) {
    return mountRoot(element, GangIndex, props);
}
