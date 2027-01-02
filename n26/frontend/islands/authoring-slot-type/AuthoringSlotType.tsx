import {
    FormActions,
    FormSection,
    Link,
    Stack,
    StagedBadge,
    Table,
    Text,
} from "../../ui";
import { AuthoringFormFields } from "../../authoring-form/Fields";
import type { AuthoringFormData } from "../../authoring-form/types";

type SlotTypeRow = {
    label: string;
    qualifier: string;
    url: string;
    staged: boolean;
    detail: string;
};

type SlotTypeSection = {
    title: string;
    description: string;
    nothingYet: string;
    rows: SlotTypeRow[];
    addTitle: string;
    partHelp: string[];
    form: AuthoringFormData;
    submitLabel: string;
};

export type AuthoringSlotTypeProps = {
    csrfToken: string;
    action: string;
    edit: {
        title: string;
        form: AuthoringFormData;
        submitLabel: string;
        deleteUrl: string;
        deleteLabel: string;
    };
    sections: SlotTypeSection[];
};

function issueCount(form: AuthoringFormData) {
    const fields = [...form.fields, ...form.extras];
    return (
        form.errors.length +
        fields.reduce((count, field) => count + field.errors.length, 0)
    );
}

function csrf(token: string) {
    return <input type="hidden" name="csrfmiddlewaretoken" value={token} />;
}

function NameCell({ row }: { row: SlotTypeRow }) {
    return (
        <td>
            {row.url ? <Link href={row.url}>{row.label}</Link> : row.label}
            {row.qualifier ? ` — ${row.qualifier}` : null}
            {row.staged ? (
                <>
                    {" "}
                    <StagedBadge />
                </>
            ) : null}
        </td>
    );
}

export function AuthoringSlotType(props: AuthoringSlotTypeProps) {
    return (
        <Stack spacing="spacious">
            <form method="post" action={props.action}>
                <Stack spacing="generous">
                    {csrf(props.csrfToken)}
                    <FormSection boxed title={props.edit.title}>
                        <AuthoringFormFields form={props.edit.form} />
                    </FormSection>
                    <FormActions
                        submitLabel={props.edit.submitLabel}
                        issueCount={issueCount(props.edit.form)}
                    />
                    <Link href={props.edit.deleteUrl} tone="danger">
                        {props.edit.deleteLabel}
                    </Link>
                </Stack>
            </form>
            {props.sections.map((section) => (
                <Stack key={section.title} spacing="spacious">
                    <FormSection
                        boxed
                        title={section.title}
                        description={section.description}
                    >
                        {section.rows.length ? (
                            <Table>
                                <tbody>
                                    {section.rows.map((row) => (
                                        <tr key={row.url || row.label}>
                                            <NameCell row={row} />
                                            <td>
                                                <Text as="span" variant="muted">
                                                    {row.detail}
                                                </Text>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                        ) : (
                            <Text variant="supporting">
                                {section.nothingYet}
                            </Text>
                        )}
                    </FormSection>
                    <form method="post" action={props.action}>
                        <Stack spacing="generous">
                            {csrf(props.csrfToken)}
                            <FormSection boxed title={section.addTitle}>
                                <Stack spacing="generous">
                                    {section.partHelp.map((paragraph) => (
                                        <Text key={paragraph} variant="body">
                                            {paragraph}
                                        </Text>
                                    ))}
                                    <AuthoringFormFields form={section.form} />
                                </Stack>
                            </FormSection>
                            <FormActions
                                submitLabel={section.submitLabel}
                                issueCount={issueCount(section.form)}
                            />
                        </Stack>
                    </form>
                </Stack>
            ))}
        </Stack>
    );
}
