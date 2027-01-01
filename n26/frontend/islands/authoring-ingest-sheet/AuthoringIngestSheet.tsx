import {
    Alert,
    Breadcrumbs,
    Field,
    FormActions,
    FormSection,
    Input,
    Text,
    WorkflowPage,
} from "../../ui";

type HeldUpload = {
    filename: string;
    lines: number;
    linesLabel: string;
    uploaded: string;
};

type FileField = {
    htmlName: string;
    id: string;
    accept: string;
    label: string;
    help: string;
    errors: string[];
    required: boolean;
};

export type AuthoringIngestSheetProps = {
    csrfToken: string;
    action: string;
    cancelUrl: string;
    indexUrl: string;
    ingestUrl: string;
    title: string;
    lead: string;
    upload: HeldUpload | null;
    file: FileField;
    formErrors: string[];
};

export function AuthoringIngestSheet(props: AuthoringIngestSheetProps) {
    return (
        <WorkflowPage
            fullWidth
            method="post"
            action={props.action}
            encType="multipart/form-data"
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "Content management", href: props.indexUrl },
                        { label: "Ingest", href: props.ingestUrl },
                        { label: props.title },
                    ]}
                />
            }
            footer={
                <FormActions
                    submitLabel="Upload"
                    cancelUrl={props.cancelUrl}
                    issueCount={
                        props.file.errors.length + props.formErrors.length
                    }
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.formErrors.map((error) => (
                <Alert tone="error" dismissible={false} key={error}>
                    {error}
                </Alert>
            ))}
            {props.upload ? (
                <FormSection boxed title="Uploaded file">
                    <Text variant="body">
                        <Text as="span" variant="name">
                            {props.upload.filename}
                        </Text>
                        {" — "}
                        {props.upload.linesLabel}, uploaded{" "}
                        {props.upload.uploaded}. Upload another file to replace
                        this one.
                    </Text>
                </FormSection>
            ) : null}
            <FormSection
                boxed
                title="Choose a CSV file"
                description="Export the sheet as a UTF-8 CSV file."
            >
                <Field
                    label={props.file.label}
                    htmlFor={props.file.id}
                    description={props.file.help}
                    errors={props.file.errors}
                >
                    <Input
                        type="file"
                        name={props.file.htmlName}
                        id={props.file.id}
                        accept={props.file.accept || undefined}
                        required={props.file.required}
                    />
                </Field>
            </FormSection>
        </WorkflowPage>
    );
}
