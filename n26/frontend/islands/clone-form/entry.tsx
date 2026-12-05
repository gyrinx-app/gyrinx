import { mount as mountRoot } from "../../runtime/mount";
import { CloneForm, type CloneFormProps } from "./CloneForm";

export function mount(element: HTMLElement, props: CloneFormProps) {
    return mountRoot(element, CloneForm, props);
}
