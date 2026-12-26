import { mount as mountRoot } from "../../runtime/mount";
import { Injury, type InjuryProps } from "./Injury";

export function mount(element: HTMLElement, props: InjuryProps) {
    return mountRoot(element, Injury, props);
}
