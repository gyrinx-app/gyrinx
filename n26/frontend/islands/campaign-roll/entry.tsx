import { mount as mountRoot } from "../../runtime/mount";
import { CampaignRoll } from "./CampaignRoll";
import type { CampaignRollProps } from "./roll";

export function mount(element: HTMLElement, props: CampaignRollProps) {
    const prompt = props.prompt;
    if (!prompt) return mountRoot(element, CampaignRoll, props);
    // A direct link can already have a typed roll or a chosen table.
    const input = (name: string) =>
        element.querySelector<HTMLInputElement>('input[name="' + name + '"]');
    const selected = element.querySelector<HTMLInputElement>(
        'input[name="table"]:checked',
    );
    const active = document.activeElement;
    let focused: string | undefined;
    if (active instanceof HTMLElement && element.contains(active)) {
        if (active instanceof HTMLInputElement)
            focused =
                active.name === "table" ? "table:" + active.value : active.name;
        else if (active.matches('[type="submit"]')) focused = "submit";
        else if (active.matches("a[href]")) focused = "cancel";
    }
    return mountRoot(element, CampaignRoll, {
        ...props,
        prompt: {
            ...prompt,
            focused,
            table: selected?.value ?? prompt.table,
            rolled: {
                ...prompt.rolled,
                value: input("rolled")?.value ?? prompt.rolled.value,
            },
            count: prompt.count && {
                ...prompt.count,
                value: input("count")?.value ?? prompt.count.value,
            },
            avoidDuplicates: prompt.avoidDuplicates && {
                ...prompt.avoidDuplicates,
                checked:
                    input("avoid_duplicates")?.checked ??
                    prompt.avoidDuplicates.checked,
            },
        },
    });
}
