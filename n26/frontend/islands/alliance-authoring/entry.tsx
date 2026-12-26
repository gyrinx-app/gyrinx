import { mount as mountRoot } from "../../runtime/mount";
import {
    AllianceAuthoring,
    type AllianceAuthoringProps,
} from "./AllianceAuthoring";

export function mount(element: HTMLElement, props: AllianceAuthoringProps) {
    return mountRoot(element, AllianceAuthoring, props);
}
