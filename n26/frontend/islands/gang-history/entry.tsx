import { mount as mountRoot } from "../../runtime/mount";
import { GangHistory, type GangHistoryProps } from "./GangHistory";

export function mount(element: HTMLElement, props: GangHistoryProps) {
    return mountRoot(element, GangHistory, props);
}
