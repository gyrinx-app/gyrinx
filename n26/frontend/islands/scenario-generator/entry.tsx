import { mount as mountRoot } from "../../runtime/mount";
import { ScenarioGenerator, type ScenarioPage } from "./ScenarioGenerator";

export function mount(element: HTMLElement, props: ScenarioPage) {
    return mountRoot(element, ScenarioGenerator, props);
}
