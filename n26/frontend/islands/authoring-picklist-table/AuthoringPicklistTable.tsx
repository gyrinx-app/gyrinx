import { AuthoringFormFields } from "../../authoring-form/Fields";
import type { AuthoringFormData } from "../../authoring-form/types";
import {
    Alert,
    FormActions,
    FormSection,
    Link,
    Stack,
    Table,
    Text,
} from "../../ui";

export type AuthoringPicklistTableProps = {
    csrfToken: string;
    action: string;
    rollSaid: string;
    coverage: { whole: boolean; said: string; details: string[] } | null;
    resultsTitle: string;
    emptyResults: string;
    members: {
        band: string;
        label: string;
        url: string;
        removeUrl: string;
    }[];
    addTitle: string;
    submitLabel: string;
    form: AuthoringFormData;
};

function formIssueCount(form: AuthoringFormData) {
    const fields = [...form.fields, ...form.extras];
    return (
        form.errors.length +
        fields.reduce((sum, field) => sum + field.errors.length, 0)
    );
}

export function AuthoringPicklistTable(props: AuthoringPicklistTableProps) {
    return (
        <Stack spacing="page">
            {props.coverage && (
                <Stack spacing="compact">
                    {props.rollSaid && (
                        <Text variant="body">{props.rollSaid}</Text>
                    )}
                    <Alert
                        tone={props.coverage.whole ? "success" : "warning"}
                        dismissible={false}
                    >
                        {props.coverage.said}
                        {props.coverage.details.map((detail) => (
                            <Text key={detail} as="div" variant="body">
                                {detail}
                            </Text>
                        ))}
                    </Alert>
                </Stack>
            )}
            <FormSection boxed title={props.resultsTitle}>
                {props.members.length > 0 ? (
                    <Table>
                        <tbody>
                            {props.members.map((member) => (
                                <tr key={member.removeUrl}>
                                    <td>
                                        <Text as="span" variant="supporting">
                                            {member.band}
                                        </Text>
                                    </td>
                                    <td>
                                        <Link href={member.url}>
                                            {member.label}
                                        </Link>
                                    </td>
                                    <td>
                                        <Link
                                            href={member.removeUrl}
                                            tone="muted"
                                            underline="always"
                                        >
                                            Remove
                                        </Link>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                ) : (
                    <Text variant="supporting">{props.emptyResults}</Text>
                )}
            </FormSection>
            <FormSection boxed title={props.addTitle}>
                <Stack as="form" method="post" action={props.action}>
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={props.csrfToken}
                    />
                    <AuthoringFormFields form={props.form} />
                    <FormActions
                        submitLabel={props.submitLabel}
                        issueCount={formIssueCount(props.form)}
                    />
                </Stack>
            </FormSection>
        </Stack>
    );
}
