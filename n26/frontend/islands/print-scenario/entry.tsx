import { mount as mountRoot } from "../../runtime/mount";
import { PrintScenario, type PrintScenarioProps } from "./PrintScenario";

export function mount(element: HTMLElement, props: PrintScenarioProps) {
    return mountRoot(element, PrintScenario, props);
}
