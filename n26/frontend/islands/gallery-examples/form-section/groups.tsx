import { useId } from "react";
import { Field, FormSection, Input, Stack } from "../../../ui";

export default function Example() {
    const id = useId();
    return (
        <Stack spacing="page">
            <FormSection title="General">
                <Field
                    htmlFor={`${id}-name`}
                    label="Gang name *"
                    description="You can change this later."
                    descriptionPlacement="before"
                >
                    <Input name="name" required />
                </Field>
                <Field htmlFor={`${id}-motto`} label="Motto">
                    <Input name="motto" />
                </Field>
            </FormSection>
            <FormSection
                title="Setup"
                description="You can change the budget later."
            >
                <Field
                    htmlFor={`${id}-credits`}
                    label="Starting credits"
                    description="Leave blank to use the gang type’s budget."
                    descriptionPlacement="before"
                >
                    <Input
                        name="starting_credits"
                        type="number"
                        min={0}
                        rightAddon="¢"
                    />
                </Field>
            </FormSection>
        </Stack>
    );
}
