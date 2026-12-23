import { mount as mountRoot } from "../../runtime/mount";
import { CardLab, type CardLabProps } from "./CardLab";

export function mount(element: HTMLElement, props: CardLabProps) {
    return mountRoot(element, CardLab, props);
}
