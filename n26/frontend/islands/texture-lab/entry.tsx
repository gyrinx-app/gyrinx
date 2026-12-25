import { mount as mountRoot } from "../../runtime/mount";
import { TextureLab, type TextureLabProps } from "./TextureLab";

export function mount(element: HTMLElement, props: TextureLabProps) {
    return mountRoot(element, TextureLab, props);
}
