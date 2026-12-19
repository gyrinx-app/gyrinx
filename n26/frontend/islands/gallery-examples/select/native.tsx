import { useId } from "react";
import { Field, NativeSelect } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <Field
            htmlFor={id}
            label="Gang type"
            description="Determines which fighters you can recruit."
            descriptionPlacement="before"
        >
            <NativeSelect name="gang" defaultValue="orlock">
                <option value="" disabled>
                    Select an option
                </option>
                <option value="escher">Escher</option>
                <option value="goliath">Goliath</option>
                <option value="orlock">Orlock</option>
                <option value="squat" disabled>
                    Ironhead Squat Prospectors (locked)
                </option>
            </NativeSelect>
        </Field>
    );
}
