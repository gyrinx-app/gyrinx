import { useId, useState } from "react";
import {
    Breadcrumbs,
    Field,
    FormActions,
    FormSection,
    Input,
    StatusText,
    WorkflowPage,
} from "../../../ui";

export default function Example() {
    const id = useId();
    const [saved, setSaved] = useState(false);
    return (
        <WorkflowPage
            title="Create a gang"
            lead="Set up your Escher gang before hiring fighters."
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "tom", href: "#" },
                        { label: "Create a gang" },
                    ]}
                />
            }
            footer={<FormActions submitLabel="Create gang" />}
            onChange={() => setSaved(false)}
            onSubmit={(event) => {
                event.preventDefault();
                setSaved(true);
            }}
        >
            <FormSection title="General">
                <Field
                    label="Gang name *"
                    htmlFor={`${id}-name`}
                    description="You can change this later."
                    descriptionPlacement="before"
                >
                    <Input name="name" required />
                </Field>
            </FormSection>
            <FormSection
                title="Setup"
                description="You can change the budget later."
            >
                <Field
                    label="Starting credits"
                    htmlFor={`${id}-credits`}
                    description="Leave blank to start with 1,000¢."
                    descriptionPlacement="before"
                >
                    <Input
                        name="starting_credits"
                        type="number"
                        min={0}
                        placeholder="1000"
                        rightAddon="¢"
                    />
                </Field>
            </FormSection>
            {saved && (
                <StatusText>Example complete. No gang was created.</StatusText>
            )}
        </WorkflowPage>
    );
}
