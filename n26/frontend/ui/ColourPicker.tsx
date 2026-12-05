import { useId } from "react";
import cotton from "../generated/cotton.json";
import { FieldErrors } from ".";

export function ColourPicker({
    name,
    label,
    description,
    value,
    errors = [],
}: {
    name: string;
    label: string;
    description: string;
    value: string;
    errors?: string[];
}) {
    const id = useId();
    const helpId = `${id}-help`;
    const errorId = errors.length ? `${id}-errors` : undefined;
    const recipe = cotton.colourPicker;
    return (
        <fieldset aria-describedby={errorId ? `${helpId} ${errorId}` : helpId}>
            <legend className={recipe.legend}>{label}</legend>
            <p id={helpId} className={recipe.description}>
                {description}
            </p>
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
                            defaultChecked={choice.value === value}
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
