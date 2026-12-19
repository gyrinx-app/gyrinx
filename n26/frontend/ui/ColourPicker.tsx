import { useId } from "react";
import cotton from "../generated/cotton.json";
import { FieldErrors } from ".";

export function ColourPicker({
    name,
    label,
    description,
    value,
    errors = [],
    onChange,
}: {
    name: string;
    label: string;
    description?: string;
    value: string;
    errors?: string[];
    onChange?: (colour: string) => void;
}) {
    const id = useId();
    const helpId = description ? `${id}-help` : undefined;
    const errorId = errors.length ? `${id}-errors` : undefined;
    const describedBy =
        [helpId, errorId].filter(Boolean).join(" ") || undefined;
    const recipe = cotton.colourPicker;
    return (
        <fieldset aria-describedby={describedBy}>
            <legend className={recipe.legend}>{label}</legend>
            {description && (
                <p id={helpId} className={recipe.description}>
                    {description}
                </p>
            )}
            <div className={recipe.grid}>
                {recipe.choices.map((choice) => (
                    <label
                        key={choice.value}
                        className={choice.labelClass}
                        title={choice.label}
                    >
                        <input
                            type="radio"
                            name={name}
                            value={choice.value}
                            {...(onChange
                                ? {
                                      checked: choice.value === value,
                                      onChange: () => onChange(choice.value),
                                  }
                                : { defaultChecked: choice.value === value })}
                            className={choice.inputClass}
                            aria-invalid={errorId ? true : undefined}
                        />
                        <span className={choice.tileClass} aria-hidden="true" />
                        <span className={choice.textClass}>{choice.label}</span>
                    </label>
                ))}
            </div>
            {errorId && <FieldErrors id={errorId} errors={errors} />}
        </fieldset>
    );
}
