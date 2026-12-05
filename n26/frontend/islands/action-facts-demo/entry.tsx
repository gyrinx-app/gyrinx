import { mount as mountRoot } from "../../runtime/mount";
import { ActionFactsDemo } from "./ActionFactsDemo";

export function mount(element: HTMLElement, props: { undo?: boolean } | null) {
    return mountRoot(element, ActionFactsDemo, props ?? {});
}
