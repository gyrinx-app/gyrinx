import { mount as mountRoot } from "../../runtime/mount";
import { GangWriting, type GangWritingProps } from "./GangWriting";

export function mount(element: HTMLElement, props: GangWritingProps) {
    return mountRoot(element, GangWriting, props);
}
