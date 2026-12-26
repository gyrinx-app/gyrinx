import { useId } from "react";
import { Field, Input } from "../../../ui";

export default function Example() {
    return (
        <>
            <Input
                aria-label="Disabled input"
                defaultValue="Can't touch this"
                disabled
            />
            <Input
                aria-label="Read-only input"
                defaultValue="Look but don't type"
                readOnly
            />
            <Field label="Upload image" htmlFor={useId()}>
                <Input type="file" accept="image/*" />
            </Field>
        </>
    );
}
