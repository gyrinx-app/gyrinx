import { mount as mountRoot } from "../../runtime/mount";
import { ModelScreens, type ModelPage } from "./ModelScreens";

export function mount(element: HTMLElement, props: ModelPage) {
    return mountRoot<ModelPage>(element, ModelScreens, props);
}
