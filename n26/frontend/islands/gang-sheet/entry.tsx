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
    return mountRoot(element, GangSheet, {
        initial: props,
        panels: initialPanels(element),
    });
}
