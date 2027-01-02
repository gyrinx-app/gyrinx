import { AuthoringFormFields } from "../../authoring-form/Fields";
import type { AuthoringFormData } from "../../authoring-form/types";
import {
    FormActions,
    FormSection,
    InlineGroup,
    Link,
    Stack,
    Table,
    Text,
} from "../../ui";

type CollectionEntry = {
    label: string;
    notes: string[];
    itemRestriction: {
        words: string;
        url: string;
        said: string;
        linkLabel: string;
    } | null;
    editUrl: string;
    removeUrl: string;
};

type PreviewRow = {
    name: string;
    credits: string;
    tp: string;
    nested: boolean;
    notes: string[];
};

type NativeForm = {
    title: string;
    description?: string;
    help?: string[];
    act: string;
    submitLabel: string;
    form: AuthoringFormData;
};

export type AuthoringCollectionProps = {
    csrfToken: string;
    action: string;
    edit: NativeForm & { deleteUrl: string; deleteLabel: string };
    definition: {
        title: string;
        sweeps: string[];
        empty: string;
        entries: CollectionEntry[];
    };
    entry: NativeForm;
    schema: NativeForm & {
        empty: string;
        defaultNote: string;
        rows: { name: string; isDefault: boolean }[];
    };
    preview: {
        title: string;
        description: string;
        priced: boolean;
        empty: string;
        noSection: string;
        sections: {
            name: string;
            categories: { name: string; rows: PreviewRow[] }[];
        }[];
    };
};

function formIssueCount(form: AuthoringFormData) {
    const fields = [...form.fields, ...form.extras];
    return (
        form.errors.length +
        fields.reduce((sum, field) => sum + field.errors.length, 0)
    );
}

function NativeAuthoringForm({
    csrfToken,
    action,
    act,
    form,
    submitLabel,
}: {
    csrfToken: string;
    action: string;
    act: string;
    form: AuthoringFormData;
    submitLabel: string;
}) {
    return (
        <Stack as="form" method="post" action={action} spacing="generous">
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="act" value={act} />
            <AuthoringFormFields form={form} />
            <FormActions
                submitLabel={submitLabel}
                issueCount={formIssueCount(form)}
            />
        </Stack>
    );
}

export function AuthoringCollection(props: AuthoringCollectionProps) {
    const { definition, preview } = props;
    const defined =
        definition.sweeps.length > 0 || definition.entries.length > 0;
    return (
        <Stack spacing="page">
            <FormSection boxed title={props.edit.title}>
                <Stack spacing="roomy">
                    <NativeAuthoringForm
                        csrfToken={props.csrfToken}
                        action={props.action}
                        act={props.edit.act}
                        form={props.edit.form}
                        submitLabel={props.edit.submitLabel}
                    />
                    <Link href={props.edit.deleteUrl} tone="danger">
                        {props.edit.deleteLabel}
                    </Link>
                </Stack>
            </FormSection>
            <FormSection boxed title={definition.title}>
                {defined ? (
                    <Stack>
                        {definition.sweeps.length > 0 && (
                            <Text as="ul" variant="body">
                                {definition.sweeps.map((sweep) => (
                                    <li key={sweep}>{sweep}</li>
                                ))}
                            </Text>
                        )}
                        {definition.entries.length > 0 && (
                            <Table>
                                <tbody>
                                    {definition.entries.map((entry) => (
                                        <tr key={entry.label + entry.removeUrl}>
                                            <td>{entry.label}</td>
                                            <td>
                                                <Text
                                                    as="div"
                                                    variant="supporting"
                                                >
                                                    {entry.notes.join(" · ")}
                                                </Text>
                                                {entry.itemRestriction && (
                                                    <Text
                                                        as="div"
                                                        variant="small"
                                                    >
                                                        {
                                                            entry
                                                                .itemRestriction
                                                                .said
                                                        }{" "}
                                                        <Link
                                                            href={
                                                                entry
                                                                    .itemRestriction
                                                                    .url
                                                            }
                                                        >
                                                            {
                                                                entry
                                                                    .itemRestriction
                                                                    .linkLabel
                                                            }
                                                        </Link>
                                                    </Text>
                                                )}
                                            </td>
                                            <td>
                                                <InlineGroup>
                                                    {entry.editUrl && (
                                                        <Link
                                                            href={entry.editUrl}
                                                        >
                                                            Edit
                                                        </Link>
                                                    )}
                                                    <Link
                                                        href={entry.removeUrl}
                                                        tone="danger"
                                                    >
                                                        Remove
                                                    </Link>
                                                </InlineGroup>
                                            </td>
                                        </tr>
                                    ))}
                                </tbody>
                            </Table>
                        )}
                    </Stack>
                ) : (
                    <Text variant="supporting">{definition.empty}</Text>
                )}
            </FormSection>
            <FormSection
                boxed
                title={props.entry.title}
                description={props.entry.description}
            >
                <Stack spacing="roomy">
                    {props.entry.help && props.entry.help.length > 0 && (
                        <Stack spacing="compact">
                            {props.entry.help.map((paragraph) => (
                                <Text key={paragraph} variant="body">
                                    {paragraph}
                                </Text>
                            ))}
                        </Stack>
                    )}
                    <NativeAuthoringForm
                        csrfToken={props.csrfToken}
                        action={props.action}
                        act={props.entry.act}
                        form={props.entry.form}
                        submitLabel={props.entry.submitLabel}
                    />
                </Stack>
            </FormSection>
            <FormSection
                boxed
                title={props.schema.title}
                description={props.schema.description}
            >
                <Stack spacing="roomy">
                    {props.schema.rows.length > 0 ? (
                        <Table>
                            <tbody>
                                {props.schema.rows.map((section) => (
                                    <tr key={section.name}>
                                        <td>{section.name}</td>
                                        <td>
                                            {section.isDefault
                                                ? props.schema.defaultNote
                                                : ""}
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    ) : (
                        <Text variant="supporting">{props.schema.empty}</Text>
                    )}
                    <NativeAuthoringForm
                        csrfToken={props.csrfToken}
                        action={props.action}
                        act={props.schema.act}
                        form={props.schema.form}
                        submitLabel={props.schema.submitLabel}
                    />
                </Stack>
            </FormSection>
            <FormSection
                boxed
                title={preview.title}
                description={preview.description}
            >
                {preview.sections.length > 0 ? (
                    <Stack>
                        {preview.sections.map((section) => (
                            <Table key={section.name || preview.noSection}>
                                <thead>
                                    <tr>
                                        <th>
                                            {section.name || preview.noSection}
                                        </th>
                                        {preview.priced && (
                                            <>
                                                <th>credits</th>
                                                <th>TP</th>
                                            </>
                                        )}
                                        <th></th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {section.categories.map((category) => (
                                        <PreviewCategory
                                            key={
                                                category.name ||
                                                section.name ||
                                                "flat"
                                            }
                                            category={category}
                                            priced={preview.priced}
                                        />
                                    ))}
                                </tbody>
                            </Table>
                        ))}
                    </Stack>
                ) : (
                    <Text variant="supporting">{preview.empty}</Text>
                )}
            </FormSection>
        </Stack>
    );
}

function PreviewCategory({
    category,
    priced,
}: {
    category: { name: string; rows: PreviewRow[] };
    priced: boolean;
}) {
    return (
        <>
            {category.name && (
                <tr>
                    <th colSpan={priced ? 4 : 2}>{category.name}</th>
                </tr>
            )}
            {category.rows.map((row) => (
                <tr key={`${row.nested ? "part" : "line"}-${row.name}`}>
                    <td>
                        {row.nested && (
                            <Text as="span" variant="muted">
                                —{" "}
                            </Text>
                        )}
                        {row.name}
                    </td>
                    {priced && (
                        <>
                            <td>{row.credits}</td>
                            <td>{row.tp}</td>
                        </>
                    )}
                    <td>
                        <Text as="span" variant="supporting">
                            {row.notes.join(" · ")}
                        </Text>
                    </td>
                </tr>
            ))}
        </>
    );
}
