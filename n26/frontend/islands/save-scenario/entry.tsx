import { mount as mountRoot } from "../../runtime/mount";
import {
    SaveScenario,
    type SaveScenarioProps,
} from "../../scenarios/SaveScenario";

export function mount(element: HTMLElement, props: SaveScenarioProps) {
    return mountRoot(element, SaveScenario, props);
}
