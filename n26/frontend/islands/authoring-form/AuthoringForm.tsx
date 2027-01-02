import { Alert, FormActions, FormSection, Link, Stack, Text } from "../../ui";
import { AuthoringFormFields } from "../../authoring-form/Fields";
import type { AuthoringFormProps } from "../../authoring-form/types";

export type { AuthoringFormProps };

export function AuthoringForm(props: AuthoringFormProps) {
    const issueCount = props.sections.reduce((count, section) => {
        const fields = [...section.form.fields, ...section.form.extras];
        return (
            count +
            section.form.errors.length +
            fields.reduce((sum, field) => sum + field.errors.length, 0)
        );
    }, 0);

    return (
        <form
            method="post"
            action={props.action}
            encType={props.multipart ? "multipart/form-data" : undefined}
        >
            <Stack spacing="roomy">
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={props.csrfToken}
                />
                {props.alert && (
                    <Alert tone="info" title={props.alert.title}>
                        {props.alert.text}{" "}
                        <Link href={props.alert.href}>
                            {props.alert.linkLabel}
                        </Link>
                    </Alert>
                )}
                {props.sections.map((section, index) => (
                    <FormSection
                        key={section.title || index}
                        boxed={section.boxed}
                        title={section.title || undefined}
                        description={section.description || undefined}
                    >
                        <AuthoringFormFields form={section.form} />
                    </FormSection>
                ))}
                {props.notes.map((note, index) =>
                    note.href ? (
                        <Link key={index} href={note.href}>
                            {note.linkLabel}
                        </Link>
                    ) : (
                        <Text key={index} variant="small">
                            {note.text}
                        </Text>
                    ),
                )}
                <FormActions
                    submitLabel={props.submitLabel}
                    cancelUrl={props.cancelUrl}
                    issueCount={issueCount}
                />
            </Stack>
        </form>
    );
}
