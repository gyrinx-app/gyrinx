import { mount as mountRoot } from "../../runtime/mount";
import { Wrapped, type WrappedProps } from "./Wrapped";

export function mount(element: HTMLElement, props: WrappedProps) {
    return mountRoot(element, Wrapped, props);
}
