import { useState } from "react";
import { RadioCard, RadioCards, RadioOption } from "../../ui";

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
    const Option = variant === "cards" ? RadioCard : RadioOption;
    const choices = options.map((option) => (
        <Option
            key={option.value}
            {...option}
            name={name}
            checked={value === option.value}
            onChange={() => setValue(option.value)}
        />
    ));

    return variant === "cards" ? (
        <RadioCards legend={legend}>{choices}</RadioCards>
    ) : (
        <fieldset>
            <legend className="mb-1.5">{legend}</legend>
            {choices}
        </fieldset>
    );
}
