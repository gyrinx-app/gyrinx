import { useId } from "react";
import { Breadcrumbs, Field, FormSection, Input, PageFrame } from "../../../ui";

export default function Example() {
    const name = useId();
    return (
        <PageFrame
            layout="edit"
            title="Edit The Ashen Choir"
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "The Ashen Choir", href: "#" },
                        { label: "Edit" },
                    ]}
                />
            }
        >
            <FormSection boxed title="General">
                <Field label="Gang name" htmlFor={name}>
                    <Input name="name" defaultValue="The Ashen Choir" />
                </Field>
            </FormSection>
        </PageFrame>
    );
}
