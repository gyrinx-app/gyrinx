import { mount as mountRoot } from "../../runtime/mount";
import { ModelCardTabs, type ModelCardTabsProps } from "./ModelCardTabs";

export function mount(element: HTMLElement, props: ModelCardTabsProps) {
    const checked = element.querySelector<HTMLInputElement>(
        '.n26-model-card-fallback input[type="radio"]:checked',
    )?.value;
    const initialPanel =
        checked === "lore" || checked === "notes" ? checked : "card";
    return mountRoot(element, ModelCardTabs, { ...props, initialPanel });
}
