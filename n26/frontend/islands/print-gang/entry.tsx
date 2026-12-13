import { mount as mountRoot } from "../../runtime/mount";
import { PrintGang, type PrintGangProps } from "./PrintGang";

export function mount(element: HTMLElement, props: PrintGangProps) {
    return mountRoot(element, PrintGang, props);
}
