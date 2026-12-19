import { useId } from "react";
import { Field, Input } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <Field
            htmlFor={id}
            label="Email"
            errors={["Enter a valid email address."]}
        >
            <Input name="email" defaultValue="not-an-email" />
        </Field>
    );
}
