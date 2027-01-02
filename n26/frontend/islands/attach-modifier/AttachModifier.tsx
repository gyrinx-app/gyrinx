import {
    Breadcrumbs,
    Field,
    FormActions,
    FormSection,
    Link,
    NativeSelect,
    Stack,
    StagedBadge,
    Table,
    Text,
    WorkflowPage,
} from "../../ui";

type NamedRow = {
    pk: string;
    label: string;
    qualifier: string;
    url: string;
    staged: boolean;
    help: string;
};

export type AttachModifierProps = {
    title: string;
    lead: string;
    breadcrumbs: { label: string; href?: string }[];
    action: string;
    csrfToken: string;
    selection: string;
    pks: string[];
    attachTitle: string;
    modifierLabel: string;
    modifierPlaceholder: string;
    modifiers: { pk: string; label: string }[];
    rowsTitle: string;
    rows: NamedRow[];
    submitLabel: string;
    cancelUrl: string;
};

function NameCell({ row }: { row: NamedRow }) {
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

export function AttachModifier(props: AttachModifierProps) {
    return (
        <WorkflowPage
            method="post"
            action={props.action}
            title={props.title}
            lead={props.lead}
            breadcrumb={<Breadcrumbs items={props.breadcrumbs} />}
            footer={
                <FormActions
                    submitLabel={props.submitLabel}
                    cancelUrl={props.cancelUrl}
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.selection ? (
                <>
                    <input type="hidden" name="intent" value="attach" />
                    <input
                        type="hidden"
                        name="selection"
                        value={props.selection}
                    />
                </>
            ) : (
                props.pks.map((pk) => (
                    <input key={pk} type="hidden" name="pk" value={pk} />
                ))
            )}
            <FormSection boxed title={props.attachTitle}>
                <Field label={props.modifierLabel} htmlFor="attach-modifier">
                    <NativeSelect
                        id="attach-modifier"
                        name="modifier"
                        required
                        defaultValue=""
                    >
                        <option value="">{props.modifierPlaceholder}</option>
                        {props.modifiers.map((modifier) => (
                            <option key={modifier.pk} value={modifier.pk}>
                                {modifier.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            </FormSection>
            <FormSection boxed title={props.rowsTitle}>
                <Table>
                    <tbody>
                        {props.rows.map((row) => (
                            <tr key={row.pk}>
                                <NameCell row={row} />
                                <td>
                                    <Text as="span" variant="muted">
                                        {row.help}
                                    </Text>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            </FormSection>
        </WorkflowPage>
    );
}
