import { useId } from "react";
import type { FormErrors } from "../http/command";
import {
    EquipmentChoices,
    Field,
    FieldErrors,
    NativeSelect,
    StatusText,
} from "../ui";
import {
    EquipmentDestination,
    SaleAccessories,
} from "../ui/EquipmentDecisions";
import { replacementPrice } from "../ui/equipmentPrice";
import type { EquipValues, OwnedPanel } from "./types";

export function keys(raw: string): string[] {
    try {
        const value: unknown = JSON.parse(raw);
        return Array.isArray(value) &&
            value.every((key) => typeof key === "string")
            ? value
            : [];
    } catch {
        return [];
    }
}

export type OwnedValues = Pick<
    EquipValues,
    "accessory" | "accessories" | "weapon" | "miniature" | "selection"
>;

// Keep readable details with the original request even when that copy is gone.
export function selectedTerms(
    dialog: OwnedPanel,
    values: OwnedValues,
    to: string,
) {
    const details = [dialog.lead];
    if (dialog.kind === "rechoose") {
        const selection = keys(values.selection);
        details.push(
            ...dialog.choices
                .flatMap((group) => group.options)
                .filter((option) => selection.includes(option.key))
                .map((option) => option.name),
        );
    }
    if (dialog.kind === "accessorise") {
        const accessory = dialog.accessories?.find(
            (item) => item.pk === values.accessory,
        );
        if (accessory) details.push(`${accessory.name} — ${accessory.price}¢`);
    }
    if (dialog.kind === "sell" && dialog.keepable) {
        const sale = values.accessories === "sell";
        details.push(
            sale ? dialog.sell_all_label! : dialog.keep_label!,
            (sale ? dialog.sell_all_detail : dialog.keep_detail) ?? "",
        );
    }
    if (to === "weapon")
        details.push(
            `To: ${dialog.weapons?.find((item) => item.pk === values.weapon)?.label || "selected weapon"}`,
        );
    if (to === "model" && dialog.kind === "reassign")
        details.push(
            `To: ${dialog.models.find((model) => model.key === values.miniature)?.name || "selected model"}`,
        );
    if (dialog.kind === "reassign" && to === "stash") details.push("To: stash");
    return details;
}

export function OwnedFields({
    dialog,
    values,
    change,
    errors,
    fromStash = false,
}: {
    dialog: OwnedPanel;
    values: OwnedValues;
    change: (name: keyof OwnedValues, value: string) => void;
    errors: FormErrors;
    fromStash?: boolean;
}) {
    const id = useId();
    if (dialog.kind === "rechoose") {
        const selection = keys(values.selection);
        const difference = replacementPrice(dialog, selection);
        return (
            <fieldset
                className="min-w-0"
                aria-invalid={!!errors.selection?.length || undefined}
                aria-describedby={errors.selection?.length ? id : undefined}
            >
                <EquipmentChoices
                    groups={dialog.choices}
                    selected={selection}
                    label={dialog.name}
                    onChange={(items) =>
                        change("selection", JSON.stringify(items))
                    }
                />
                <FieldErrors id={id} errors={errors.selection ?? []} />
                <StatusText variant="inherit">
                    {difference === null
                        ? "Price preview unavailable."
                        : difference > 0
                          ? `Options charge ${difference}¢`
                          : difference < 0
                            ? `Options refund ${-difference}¢`
                            : "No price change"}
                </StatusText>
            </fieldset>
        );
    }
    if (dialog.kind === "sell" && dialog.keepable)
        return (
            <SaleAccessories
                sale={{
                    keepable: dialog.keepable,
                    keep_label: dialog.keep_label!,
                    keep_detail: dialog.keep_detail,
                    sell_all_label: dialog.sell_all_label!,
                    sell_all_detail: dialog.sell_all_detail,
                }}
                value={values.accessories}
                onChange={(value) => change("accessories", value)}
                errors={errors.accessories}
            />
        );
    if (dialog.kind === "accessorise" && dialog.accessories?.length)
        return (
            <Field label="Accessory" htmlFor={id} errors={errors.accessory}>
                <NativeSelect
                    id={id}
                    value={values.accessory}
                    onChange={(event) =>
                        change("accessory", event.target.value)
                    }
                >
                    {dialog.accessories.map((accessory) => (
                        <option key={accessory.pk} value={accessory.pk}>
                            {accessory.name} — {accessory.price}¢
                        </option>
                    ))}
                </NativeSelect>
            </Field>
        );
    if (dialog.kind !== "reassign" && dialog.kind !== "fit") return null;
    if (dialog.weapons?.length)
        return (
            <EquipmentDestination
                label="Weapon"
                choices={dialog.weapons}
                value={values.weapon}
                onChange={(value) => change("weapon", value)}
                errors={errors.weapon}
            />
        );
    if (dialog.kind === "fit") return null;
    if (dialog.models.length)
        return (
            <EquipmentDestination
                label="To"
                choices={dialog.models.map((m) => ({
                    pk: m.key,
                    label: m.name,
                }))}
                value={values.miniature}
                onChange={(value) => change("miniature", value)}
                errors={errors.miniature}
            />
        );
    return (
        <p>
            {fromStash
                ? "There is no model to move this equipment to."
                : "There is no other model to move this equipment to."}
        </p>
    );
}
