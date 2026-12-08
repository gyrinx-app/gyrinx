import { useId, useState } from "react";
import {
    InlineGroup,
    Button,
    CheckboxCard,
    Field,
    Input,
    StatusText,
    Text,
    Stack,
} from "../../ui";

type Option = {
    value: string;
    label: string;
    description: string;
    name?: string;
    nameErrors?: string[];
};
export type AssetSelectionProps = {
    options: Option[];
    label?: string;
    invalid?: boolean;
    selected: string[];
    onSelectionChange?: (values: string[]) => void;
};

export function AssetSelection({
    options,
    label = "Assets",
    invalid = false,
    selected: initial,
    onSelectionChange,
}: AssetSelectionProps) {
    const [selected, updateSelected] = useState(initial);
    const [names, setNames] = useState<Record<string, string>>(
        Object.fromEntries(
            options.map((item) => [item.value, item.name || ""]),
        ),
    );
    const id = useId();
    const selectedOptions = options.filter((item) =>
        selected.includes(item.value),
    );
    function setSelected(values: string[]) {
        updateSelected(values);
        onSelectionChange?.(values);
    }
    function choose(value: string, checked: boolean) {
        setSelected(
            checked
                ? [...selected, value]
                : selected.filter((item) => item !== value),
        );
    }
    return (
        <Stack spacing="spacious">
            <InlineGroup>
                <Button
                    type="button"
                    size="sm"
                    onClick={() =>
                        setSelected(options.map((item) => item.value))
                    }
                >
                    Select all
                </Button>
                <Button type="button" size="sm" onClick={() => setSelected([])}>
                    Clear
                </Button>
                <StatusText>{selected.length} selected</StatusText>
            </InlineGroup>
            <fieldset
                aria-describedby={
                    invalid
                        ? "campaign-assets-help campaign-assets-errors"
                        : "campaign-assets-help"
                }
                aria-invalid={invalid || undefined}
            >
                <legend className="sr-only">{label}</legend>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    {options.map((item) => (
                        <div key={item.value}>
                            <CheckboxCard
                                checked={selected.includes(item.value)}
                                onCheckedChange={(checked) =>
                                    choose(item.value, checked)
                                }
                                label={item.label}
                                description={item.description}
                            />
                            {selected.includes(item.value) && (
                                <input
                                    type="hidden"
                                    name="asset"
                                    value={item.value}
                                />
                            )}
                        </div>
                    ))}
                </div>
            </fieldset>
            {selectedOptions.length > 1 && (
                <Text variant="supporting">
                    When you select several assets, they keep their catalogue
                    names. Select one asset to give it a custom name in this
                    campaign.
                </Text>
            )}
            {selectedOptions.length === 1 &&
                selectedOptions.map((item) => (
                    <Field
                        key={item.value}
                        label="Name in this campaign (optional)"
                        htmlFor={`${id}-${item.value}`}
                        description="Leave blank to use the catalogue name."
                        errors={item.nameErrors}
                    >
                        <Input
                            id={`${id}-${item.value}`}
                            name={`name_${item.value}`}
                            placeholder={item.label}
                            value={names[item.value] || ""}
                            maxLength={200}
                            autoComplete="off"
                            onChange={(event) =>
                                setNames((values) => ({
                                    ...values,
                                    [item.value]: event.target.value,
                                }))
                            }
                        />
                    </Field>
                ))}
        </Stack>
    );
}
