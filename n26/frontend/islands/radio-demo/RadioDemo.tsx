import { useState } from "react";
import { RadioCard, RadioCards, RadioGroup, RadioOption } from "../../ui";

export type RadioDemoProps = {
    name: string;
    legend: string;
    initialValue: string;
    variant: "basic" | "cards";
    options: { value: string; label: string; description?: string }[];
};

export function RadioDemo({
    name,
    legend,
    initialValue,
    variant,
    options,
}: RadioDemoProps) {
    const [value, setValue] = useState(initialValue);
    const choices = options.map((option) => {
        const props = {
            ...option,
            name,
            checked: value === option.value,
            onChange: () => setValue(option.value),
        };
        return variant === "cards" ? (
            <RadioCard key={option.value} {...props} />
        ) : (
            <RadioOption key={option.value} grouped {...props} />
        );
    });

    return variant === "cards" ? (
        <RadioCards legend={legend}>{choices}</RadioCards>
    ) : (
        <RadioGroup legend={legend}>{choices}</RadioGroup>
    );
}
