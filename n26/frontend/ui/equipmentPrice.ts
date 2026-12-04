import type { EquipmentChoice } from "./Equipment";

export type EquipmentReplacementPreview = {
    before: number;
    held: string[];
    refunds: Array<{
        setKey: string;
        entries: Array<{ key: string; paid: number }>;
    }>;
    resolution: Array<{
        choose: string;
        options: Array<{ setKey: string; price: number }>;
    }>;
};

export function replacementPrice(
    dialog: {
        choices: EquipmentChoice[];
        pricePreview: EquipmentReplacementPreview | null;
    },
    selected: string[],
) {
    const preview = dialog.pricePreview;
    if (!preview) return null;
    const named = dialog.choices
        .flatMap((group) => group.options)
        .filter((option) => selected.includes(option.key))
        .map((option) => option.setKey);
    const remaining = [...named];
    const taken: Array<{ setKey: string; price: number }> = [];
    for (const group of preview.resolution) {
        let current = group.options.filter((option) =>
            remaining.includes(option.setKey),
        );
        for (const option of current) {
            const index = remaining.indexOf(option.setKey);
            if (index < 0) return null;
            remaining.splice(index, 1);
        }
        if (group.choose !== "any" && current.length > 1) return null;
        if (!current.length && group.choose === "one")
            current = group.options.slice(0, 1);
        taken.push(...current);
    }
    if (remaining.length) return null;
    const sets = new Set(taken.map((option) => option.setKey));
    if (
        sets.size === preview.held.length &&
        preview.held.every((key) => sets.has(key))
    )
        return 0;
    const refunded = [
        ...new Map(
            preview.refunds
                .filter((group) => !sets.has(group.setKey))
                .flatMap((group) =>
                    group.entries.map(
                        (entry) => [entry.key, entry.paid] as const,
                    ),
                ),
        ).values(),
    ].reduce((sum, paid) => sum + paid, 0);
    return (
        taken.reduce((sum, option) => sum + option.price, 0) -
        preview.before -
        refunded
    );
}
