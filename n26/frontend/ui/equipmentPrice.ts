import type {
    EquipmentChoice,
    EquipmentDraft,
    EquipmentPurchase,
} from "./Equipment";

export const maxPayment = 100_000;

export function paymentRangeError(quote: number) {
    return `Enter a whole number from ${Math.min(0, quote).toLocaleString("en-GB")} to ${maxPayment.toLocaleString("en-GB")}.`;
}

// Keep the preview within the same whole-credit bounds as n26/core/prices.py.
// Only a blank field falls back to its quoted price. Zero is a real payment.
export function linePayment(
    raw: string,
    quoted: number,
    kind: "base" | "profile" | "hire",
) {
    if (raw.trim() === "") return quoted;
    // Buy converts the base to a number before adding option charges.
    // Hire and profile payments reach Django as whole-credit text.
    if (kind !== "base" && !/^-?[0-9]+$/.test(raw)) return null;
    const value = Number(raw);
    return Number.isInteger(value) &&
        value >= Math.min(0, quoted) &&
        value <= maxPayment
        ? value
        : null;
}

export function purchaseTotal(
    purchase: EquipmentPurchase,
    { paid, selection, parts }: EquipmentDraft,
) {
    let total = linePayment(paid, purchase.price, "base");
    if (total === null) return null;

    // A refreshed offer might no longer contain a saved option or profile.
    // Never show a partial quote for a draft the server will reject.
    const options = purchase.choices.flatMap((group) => group.options);
    for (const key of selection) {
        const option = options.find((item) => item.key === key);
        if (!option) return null;
        total += option.surcharge;
    }
    for (const [key, raw] of Object.entries(parts)) {
        const part = purchase.parts.find((item) => item.key === key);
        if (!part) return null;
        const payment = linePayment(raw, part.price, "profile");
        if (payment === null) return null;
        total += payment;
    }
    return total;
}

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
