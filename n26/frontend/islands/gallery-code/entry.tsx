import { mount as mountRoot } from "../../runtime/mount";
import { GalleryCode, type GalleryCodeProps } from "./GalleryCode";

export function mount(element: HTMLElement, props: GalleryCodeProps) {
    const panel = element.ownerDocument.getElementById(props.panelId);
    const code = panel?.querySelector("code.highlight");
    if (!panel || !code) throw new Error("Missing gallery source panel");

    // Detail pages render examples outside the gallery’s guarded iframes.
    // The busy-button demo deliberately submits to action="".
    const canvas = panel.parentElement?.querySelector(":scope > .demo-canvas");
    function keepExample(event: Event) {
        const form = event.target;
        if (!(form instanceof HTMLFormElement) || form.method === "dialog")
            return;
        const action =
            (event as SubmitEvent).submitter?.getAttribute("formaction") ??
            form.getAttribute("action");
        if (action === null || action === "#") event.preventDefault();
    }
    canvas?.addEventListener("submit", keepExample);
    const dispose = mountRoot(element, GalleryCode, {
        ...props,
        initiallyOpen: !panel.hidden,
        onToggle: (open) => {
            panel.hidden = !open;
        },
        readCode: () => code.textContent.trim(),
    });
    return () => {
        canvas?.removeEventListener("submit", keepExample);
        dispose();
    };
}
