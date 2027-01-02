import { mount as mountRoot } from "../../runtime/mount";
import { ChangelogLibrary, type LibraryProps } from "./ChangelogLibrary";

export function mount(element: HTMLElement, props: LibraryProps) {
    return mountRoot(element, ChangelogLibrary, props);
}
