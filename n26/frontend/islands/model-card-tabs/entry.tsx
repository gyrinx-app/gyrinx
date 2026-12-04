import { mount as mountRoot } from "../../runtime/mount";
import { ModelCardTabs, type ModelCardTabsProps } from "./ModelCardTabs";

export function mount(element: HTMLElement, props: ModelCardTabsProps) {
    return mountRoot(element, ModelCardTabs, props);
}
