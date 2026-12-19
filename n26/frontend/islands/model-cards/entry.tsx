import { mount as mountRoot } from "../../runtime/mount";
import { ModelCards } from "./ModelCards";
import type { CardsPage } from "./cards";

export function mount(element: HTMLElement, props: CardsPage) {
    return mountRoot(element, ModelCards, props);
}
