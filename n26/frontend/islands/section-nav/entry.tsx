import { mount as mountRoot } from "../../runtime/mount";
import { SectionNav, type SectionNavProps } from "../../ui";

export function mount(element: HTMLElement, props: SectionNavProps) {
    return mountRoot(element, SectionNav, props);
}
