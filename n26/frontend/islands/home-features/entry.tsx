import { mount as mountRoot } from "../../runtime/mount";
import { FeatureControls, type Props } from "./FeatureControls";

export function mount(element: HTMLElement, props: Props) {
    return mountRoot(element, FeatureControls, props);
}
