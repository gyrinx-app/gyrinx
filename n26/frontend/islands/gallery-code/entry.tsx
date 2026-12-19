import { mount as mountRoot } from "../../runtime/mount";
import { GalleryCode, type GalleryCodeProps } from "./GalleryCode";

export function mount(element: HTMLElement, props: GalleryCodeProps) {
    const panel = element.ownerDocument.getElementById(props.panelId);
    const code = panel?.querySelector("code.highlight");
    if (!panel || !code) throw new Error("Missing gallery source panel");

    return mountRoot(element, GalleryCode, {
        ...props,
        initiallyOpen: !panel.hidden,
        onToggle: (open) => {
            panel.hidden = !open;
        },
        readCode: () => code.textContent.trim(),
    });
}
