import { mount as mountRoot } from "../../runtime/mount";
import { Changelog, type ChangelogProps } from "./Changelog";

export function mount(element: HTMLElement, props: ChangelogProps) {
    return mountRoot(element, Changelog, props);
}
