import { mount as mountRoot } from "../../runtime/mount";
import { Gallery, type GalleryProps } from "./Gallery";

export function mount(element: HTMLElement, props: GalleryProps) {
    return mountRoot(element, Gallery, props);
}
