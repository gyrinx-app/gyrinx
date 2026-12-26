import { mount as mountRoot } from "../../runtime/mount";
import { PageDirectory, type DirectoryProps } from "./PageDirectory";

export function mount(element: HTMLElement, props: DirectoryProps) {
    return mountRoot(element, PageDirectory, props);
}
