import { mount as mountRoot } from "../../runtime/mount";
import { GangSheet } from "./GangSheet";
import type { Sheet } from "./sheet";

export function initialPanels(element: HTMLElement) {
    const selected: Record<string, "lore" | "notes"> = {};
    for (const control of element.querySelectorAll<HTMLInputElement>(
        ".n26-model-card-fallback input:checked",
    )) {
        const id =
            control.closest<HTMLElement>("[data-member]")?.dataset.member;
        if (id && (control.value === "lore" || control.value === "notes"))
            selected[id] = control.value;
    }
    return selected;
}

export function mount(element: HTMLElement, props: Sheet) {
    // WebKit clamps the page scroll position when React clears the Cotton
    // sheet. Reserve its height until the replacement lands, so deep links
    // and Back from Manage credits keep their place.
    element.style.minHeight = element.offsetHeight + "px";
    const observer = new MutationObserver(() => {
        observer.disconnect();
        requestAnimationFrame(() => element.style.removeProperty("min-height"));
    });
    observer.observe(element, { childList: true });
    return mountRoot(element, GangSheet, {
        initial: props,
        initialSection: element.querySelector<HTMLInputElement>(
            ".n26-sheet-tabs input:checked:not([value=roster])",
        )?.value,
        panels: initialPanels(element),
    });
}
