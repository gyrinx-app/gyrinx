import { mount as mountRoot } from "../../runtime/mount";
import { AddPlayer, type AddPlayerProps } from "./AddPlayer";

export function mount(element: HTMLElement, props: AddPlayerProps) {
    return mountRoot(element, AddPlayer, props);
}
