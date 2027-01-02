import { mount as mountRoot } from "../../runtime/mount";
import { ThingMerge, type ThingMergeProps } from "./ThingMerge";

export function mount(element: HTMLElement, props: ThingMergeProps) {
    return mountRoot(element, ThingMerge, props);
}
