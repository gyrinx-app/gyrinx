import { mount as mountRoot } from "../../runtime/mount";
import { RecordedRoll, type RecordedRollProps } from "./RecordedRoll";

export function mount(element: HTMLElement, props: RecordedRollProps) {
    return mountRoot(element, RecordedRoll, props);
}
