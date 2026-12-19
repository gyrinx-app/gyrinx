import { mount as mountRoot } from "../../runtime/mount";
import { Share, type ShareProps } from "../../ui/Share";

export function mount(element: HTMLElement, props: ShareProps) {
    return mountRoot(element, Share, props);
}
