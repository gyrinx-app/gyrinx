import { mount as mountRoot } from "../../runtime/mount";
import { CrewScreens, type CrewPage } from "./CrewScreens";

export function mount(element: HTMLElement, props: CrewPage) {
    return mountRoot(element, CrewScreens, props);
}
