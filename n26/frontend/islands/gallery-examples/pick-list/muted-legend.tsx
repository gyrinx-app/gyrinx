import { useId } from "react";
import { Field, NativeSelect, PickLegend, Stack } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <Stack as="fieldset">
            <PickLegend name="Side job 1" tone="muted" caption="" />
            <Field htmlFor={id} label="Side job set">
                <NativeSelect name="set">
                    <option>General side jobs</option>
                </NativeSelect>
            </Field>
        </Stack>
    );
}
