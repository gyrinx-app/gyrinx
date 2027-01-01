import { mount as mountRoot } from "../../runtime/mount";
import { ModifierCreate, type ModifierCreateProps } from "./ModifierCreate";

export function mount(element: HTMLElement, props: ModifierCreateProps) {
    return mountRoot(element, ModifierCreate, props);
}
