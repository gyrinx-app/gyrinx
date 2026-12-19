import { useId } from "react";
import { Field, Input } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <>
            <Field
                htmlFor={`${id}-email`}
                label="Email"
                description="We'll only use this for account recovery."
                descriptionPlacement="before"
            >
                <Input
                    name="email"
                    type="email"
                    placeholder="you@example.com"
                />
            </Field>
            <Field
                htmlFor={`${id}-password`}
                label="Password"
                errors={[
                    "Ensure this value has at least 12 characters (it has 5).",
                ]}
            >
                <Input name="password" type="password" defaultValue="short" />
            </Field>
        </>
    );
}
