import { FormActions, FormSection, Link, Stack, Text } from "../../ui";
import { AuthoringFormFields } from "../../authoring-form/Fields";
import type { AuthoringFormData } from "../../authoring-form/types";

export type AuthoringOptionAddProps = {
    csrfToken: string;
    action: string;
    bringsSaid: string;
    reachSaid: string;
    form: AuthoringFormData;
    profilesUrl: string;
    profilesLabel: string;
    submitLabel: string;
    cancelUrl: string;
};

function issueCount(form: AuthoringFormData) {
    const fields = [...form.fields, ...form.extras];
    return (
        form.errors.length +
        fields.reduce((count, field) => count + field.errors.length, 0)
    );
}

export function AuthoringOptionAdd(props: AuthoringOptionAddProps) {
    return (
        <form
            method="post"
            action={props.action}
            encType={props.form.multipart ? "multipart/form-data" : undefined}
        >
            <Stack spacing="generous">
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={props.csrfToken}
                />
                <Text variant="supporting">{props.bringsSaid}</Text>
                {props.reachSaid ? (
                    <Text variant="supporting">{props.reachSaid}</Text>
                ) : null}
                <FormSection boxed>
                    <AuthoringFormFields form={props.form} />
                </FormSection>
                <Link href={props.profilesUrl}>{props.profilesLabel}</Link>
                <FormActions
                    submitLabel={props.submitLabel}
                    cancelUrl={props.cancelUrl}
                    issueCount={issueCount(props.form)}
                />
            </Stack>
        </form>
    );
}
