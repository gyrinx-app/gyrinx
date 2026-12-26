import { mount as mountRoot } from "../../runtime/mount";
import { FlatpageEditor, type EditorProps } from "./FlatpageEditor";

export function mount(element: HTMLElement, props: EditorProps) {
    return mountRoot(element, FlatpageEditor, props);
}
