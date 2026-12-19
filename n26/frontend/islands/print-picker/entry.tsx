import { mount as mountRoot } from "../../runtime/mount";
import { PrintPage } from "./PrintSetup";
import type { PrintSetupProps } from "./types";

export function mount(element: HTMLElement, props: PrintSetupProps) {
    // Preserve selections and focus from before mounting, including
    // back/forward restoration. Keep weapon selections even when their
    // model disables them.
    const shown = (name: string) =>
        Object.fromEntries(
            Array.from(
                element.querySelectorAll<HTMLInputElement>(
                    `input[name="${name}"]`,
                ),
                (box) => [box.value, box.checked],
            ),
        );
    const active = document.activeElement;
    const focus =
        active instanceof HTMLInputElement &&
        element.contains(active) &&
        (active.name === "fighters" || active.name === "weapons")
            ? { name: active.name, value: active.value }
            : null;
    const values = { ...props.values };
    const initialFocus =
        active instanceof HTMLInputElement && element.contains(active) && !focus
            ? {
                  name: active.name,
                  value: active.value,
                  start: active.selectionStart,
                  end: active.selectionEnd,
              }
            : undefined;
    for (const field of element.querySelectorAll<HTMLInputElement>("input")) {
        const key = field.name;
        if (key === "name") values.setup_name = field.value;
        if (key === "orientation" && field.checked)
            values.orientation =
                field.value === "landscape" ? "landscape" : "portrait";
        if (
            key === "include_header" ||
            key === "include_notes" ||
            key === "include_stash"
        )
            values[key] = field.checked;
    }
    return mountRoot(element, PrintPage, {
        ...props,
        values,
        initialFocus,
        shown: { fighters: shown("fighters"), weapons: shown("weapons") },
        focus,
    });
}
