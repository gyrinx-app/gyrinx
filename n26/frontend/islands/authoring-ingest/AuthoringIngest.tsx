import {
    Breadcrumbs,
    Button,
    ButtonLink,
    FormSection,
    InlineGroup,
    Stack,
    Table,
    Text,
    WorkflowLayout,
} from "../../ui";

type HeldUpload = {
    filename: string;
    lines: number;
    uploaded: string;
};

type SheetRow = {
    sheet: string;
    label: string;
    holds: string;
    uploadUrl: string;
    uploadLabel: string;
    upload: HeldUpload | null;
};

export type AuthoringIngestProps = {
    csrfToken: string;
    action: string;
    indexUrl: string;
    previewUrl: string;
    title: string;
    lead: string;
    sheetsTitle: string;
    sheetsDescription: string;
    nextTitle: string;
    nextDescription: string;
    emptyNext: string;
    heldCount: number;
    previewLabel: string;
    rows: SheetRow[];
};

function RemoveForm({
    action,
    csrfToken,
    sheet,
    label,
}: {
    action: string;
    csrfToken: string;
    sheet: string;
    label: string;
}) {
    return (
        <Stack as="form" method="post" action={action} spacing="tight">
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="remove" value={sheet} />
            <Button type="submit" variant="danger" outlined size="sm">
                {label}
            </Button>
        </Stack>
    );
}

export function AuthoringIngest(props: AuthoringIngestProps) {
    return (
        <WorkflowLayout
            fullWidth
            footer={null}
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "Content management", href: props.indexUrl },
                        { label: "Ingest" },
                    ]}
                />
            }
        >
            <FormSection
                boxed
                title={props.sheetsTitle}
                description={props.sheetsDescription}
            >
                <Table>
                    <thead>
                        <tr>
                            <th scope="col">Sheet</th>
                            <th scope="col">Lines</th>
                            <th scope="col">Uploaded</th>
                            <th scope="col">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        {props.rows.map((row) => (
                            <tr key={row.sheet}>
                                <td>
                                    <Text as="div" variant="name">
                                        {row.label}
                                    </Text>
                                    <Text as="div" variant="supporting">
                                        {row.holds}
                                    </Text>
                                    {row.upload ? (
                                        <Text as="div" variant="small-strong">
                                            {row.upload.filename}
                                        </Text>
                                    ) : (
                                        <Text as="div" variant="supporting">
                                            No file uploaded
                                        </Text>
                                    )}
                                </td>
                                <td>{row.upload ? row.upload.lines : "—"}</td>
                                <td>
                                    <Text as="span" variant="supporting">
                                        {row.upload ? row.upload.uploaded : "—"}
                                    </Text>
                                </td>
                                <td>
                                    <InlineGroup>
                                        <ButtonLink
                                            href={row.uploadUrl}
                                            variant="primary"
                                            outlined
                                            size="sm"
                                        >
                                            {row.uploadLabel}
                                        </ButtonLink>
                                        {row.upload ? (
                                            <RemoveForm
                                                action={props.action}
                                                csrfToken={props.csrfToken}
                                                sheet={row.sheet}
                                                label="Remove"
                                            />
                                        ) : null}
                                    </InlineGroup>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
            </FormSection>
            <FormSection
                boxed
                title={props.nextTitle}
                description={props.nextDescription}
            >
                {props.heldCount ? (
                    <InlineGroup variant="roomy">
                        <ButtonLink href={props.previewUrl} variant="primary">
                            {props.previewLabel}
                        </ButtonLink>
                        <RemoveForm
                            action={props.action}
                            csrfToken={props.csrfToken}
                            sheet="everything"
                            label="Remove all files"
                        />
                    </InlineGroup>
                ) : (
                    <Text variant="body">{props.emptyNext}</Text>
                )}
            </FormSection>
        </WorkflowLayout>
    );
}
