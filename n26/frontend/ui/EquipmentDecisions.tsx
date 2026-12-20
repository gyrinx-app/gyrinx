import { useId } from "react";
import { Field, NativeSelect, RadioCard, RadioCards } from "./index";

export type SaleOptions = {
    keepable: string;
    keep_label: string;
    keep_detail?: string;
    sell_all_label: string;
    sell_all_detail?: string;
};

export function SaleAccessories({
    sale,
    value,
    onChange,
    errors,
    disabled,
}: {
    sale: SaleOptions;
    value: string;
    onChange: (value: string) => void;
    errors?: string[];
    disabled?: boolean;
}) {
    return (
        <RadioCards
            legend="Accessories"
            description={sale.keepable}
            errors={errors}
        >
            <RadioCard
                name="ui-accessories"
                value="stash"
                label={sale.keep_label}
                description={sale.keep_detail}
                checked={value === "stash"}
                disabled={disabled}
                onChange={() => onChange("stash")}
            />
            <RadioCard
                name="ui-accessories"
                value="sell"
                label={sale.sell_all_label}
                description={sale.sell_all_detail}
                checked={value === "sell"}
                disabled={disabled}
                onChange={() => onChange("sell")}
            />
        </RadioCards>
    );
}

export type Recipient = { pk: string; label: string; status?: string };

export function EquipmentDestination({
    label,
    choices,
    value,
    onChange,
    errors,
    prompt,
    disabled,
}: {
    label: string;
    choices: Recipient[];
    value: string;
    onChange: (value: string) => void;
    errors?: string[];
    prompt?: string;
    disabled?: boolean;
}) {
    const id = useId();
    return (
        <Field label={label} htmlFor={id} errors={errors}>
            <NativeSelect
                id={id}
                aria-label={label}
                value={value}
                disabled={disabled}
                onChange={(event) => onChange(event.target.value)}
            >
                {prompt && (
                    <option disabled value="">
                        {prompt}
                    </option>
                )}
                {choices.map((item) => (
                    <option key={item.pk} value={item.pk}>
                        {item.label}
                        {item.status && ` · ${item.status}`}
                    </option>
                ))}
            </NativeSelect>
        </Field>
    );
}
