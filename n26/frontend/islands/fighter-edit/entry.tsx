import { mount as mountRoot } from "../../runtime/mount";
import { FighterEdit } from "./FighterEdit";
import type { FighterEditProps } from "./types";

export function mount(element: HTMLElement, props: FighterEditProps) {
    return mountRoot(element, FighterEdit, props);
}
