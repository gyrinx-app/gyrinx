/// <reference types="vite/client" />
import type { ComponentType } from "react";
import { mount as mountRoot } from "../../runtime/mount";

const examples = import.meta.glob<ComponentType>("./*/*.tsx", {
    eager: true,
    import: "default",
});

export function mount(element: HTMLElement, { example }: { example: string }) {
    const Example = examples[`./${example}.tsx`];
    if (!Example) throw new Error("Unknown gallery example");
    return mountRoot(element, Example, {});
}
