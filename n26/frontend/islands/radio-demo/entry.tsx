import { mount as mountRoot } from "../../runtime/mount";
import { RadioDemo, type RadioDemoProps } from "./RadioDemo";

export function mount(element: HTMLElement, props: RadioDemoProps) {
    return mountRoot(element, RadioDemo, props);
}
