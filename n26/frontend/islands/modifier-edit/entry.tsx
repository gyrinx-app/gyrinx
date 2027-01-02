import { mount as mountRoot } from "../../runtime/mount";
import { ModifierEdit, type ModifierEditProps } from "./ModifierEdit";

export function mount(element: HTMLElement, props: ModifierEditProps) {
    return mountRoot(element, ModifierEdit, props);
}
