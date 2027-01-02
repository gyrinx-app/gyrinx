import { useState } from "react";
import {
    Alert,
    Badge,
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    Field,
    FormActions,
    FormSection,
    InlineGroup,
    Stack,
    Switch,
    Table,
    Text,
    WorkflowLayout,
} from "../../ui";

type HeldSheet = {
    label: string;
    filename: string;
    lines: number;
};

type CountRow = {
    kind: string;
    count: number;
};

type DiffExample = {
    name: string;
    said: string;
};

type DiffRow = {
    count: number;
    shape: string;
    examples: DiffExample[];
    moreSaid: string;
};

type ProblemExample = {
    where: string;
    message: string;
};

type ProblemShape = {
    severity: string;
    severityLabel: string;
    count: number;
    shape: string;
    examples: ProblemExample[];
};

type CreatedRecord = {
    kind: string;
    name: string;
    action: string;
};

type PreviewExample = {
    sourceSaid: string;
    creates: CreatedRecord[];
};

type StagedField = {
    htmlName: string;
    id: string;
    label: string;
    description: string;
    checked: boolean;
};

export type AuthoringIngestPreviewProps = {
    csrfToken: string;
    action: string;
    indexUrl: string;
    ingestUrl: string;
    title: string;
    lead: string;
    sheetsTitle: string;
    held: HeldSheet[];
    missingSaid: string;
    summaryTitle: string;
    ok: boolean;
    statusLabel: string;
    notesLabel: string;
    actionsSaid: string;
    counts: CountRow[];
    reachSaid: string;
    staged: StagedField;
    submitLabel: string;
    cancelUrl: string;
    cancelLabel: string;
    blockedTitle: string;
    blockedText: string;
    diffsTitle: string;
    diffsDescription: string;
    mostlyChanged: boolean;
    mostlyChangedTitle: string;
    mostlyChangedText: string;
    diffs: DiffRow[];
    problemsTitle: string;
    problemsDescription: string;
    shapes: ProblemShape[];
    examplesTitle: string;
    examplesDescription: string;
    examples: PreviewExample[];
};

function createdSaid(created: CreatedRecord) {
    return created.name
        ? `${created.kind} — ${created.name} (${created.action})`
        : `${created.kind} (${created.action})`;
}

function ImportForm(props: AuthoringIngestPreviewProps) {
    const [staged, setStaged] = useState(props.staged.checked);
    return (
        <Stack as="form" method="post" action={props.action} spacing="generous">
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <Field
                label={props.staged.label}
                htmlFor={props.staged.id}
                description={props.staged.description}
                variant="toggle"
            >
                <Switch
                    id={props.staged.id}
                    name={props.staged.htmlName}
                    checked={staged}
                    onCheckedChange={setStaged}
                    label=""
                    embedded
                />
            </Field>
            <FormActions>
                <ButtonLink href={props.cancelUrl} variant="ghost">
                    {props.cancelLabel}
                </ButtonLink>
                <Button type="submit" variant="success">
                    {props.submitLabel}
                </Button>
            </FormActions>
        </Stack>
    );
}

export function AuthoringIngestPreview(props: AuthoringIngestPreviewProps) {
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
                        { label: "Ingest", href: props.ingestUrl },
                        { label: "Preview" },
                    ]}
                />
            }
        >
            <FormSection boxed title={props.sheetsTitle}>
                <Table>
                    <thead>
                        <tr>
                            <th scope="col">Sheet</th>
                            <th scope="col">Lines</th>
                        </tr>
                    </thead>
                    <tbody>
                        {props.held.map((entry) => (
                            <tr key={entry.label}>
                                <td>
                                    <Text as="span" variant="name">
                                        {entry.label}
                                    </Text>
                                    <Text as="span" variant="supporting">
                                        {" "}
                                        — {entry.filename}
                                    </Text>
                                </td>
                                <td>{entry.lines}</td>
                            </tr>
                        ))}
                    </tbody>
                </Table>
                {props.missingSaid ? (
                    <Text variant="supporting">{props.missingSaid}</Text>
                ) : null}
            </FormSection>
            <FormSection boxed title={props.summaryTitle}>
                <Stack>
                    <InlineGroup>
                        <Badge color={props.ok ? "green" : "red"}>
                            {props.statusLabel}
                        </Badge>
                        <Badge color="amber">{props.notesLabel}</Badge>
                        <Text as="span" variant="supporting">
                            {props.actionsSaid}
                        </Text>
                    </InlineGroup>
                    <Table>
                        <thead>
                            <tr>
                                <th scope="col">Content type</th>
                                <th scope="col">Records</th>
                            </tr>
                        </thead>
                        <tbody>
                            {props.counts.map((row) => (
                                <tr key={row.kind}>
                                    <td>{row.kind}</td>
                                    <td>{row.count}</td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                    {props.reachSaid ? (
                        <Text variant="supporting">{props.reachSaid}</Text>
                    ) : null}
                    {props.ok ? (
                        <ImportForm {...props} />
                    ) : (
                        <Stack>
                            <Alert
                                tone="error"
                                title={props.blockedTitle}
                                dismissible={false}
                            >
                                {props.blockedText}
                            </Alert>
                            <FormActions>
                                <ButtonLink
                                    href={props.cancelUrl}
                                    variant="ghost"
                                >
                                    {props.cancelLabel}
                                </ButtonLink>
                            </FormActions>
                        </Stack>
                    )}
                </Stack>
            </FormSection>
            {props.diffs.length ? (
                <FormSection
                    boxed
                    title={props.diffsTitle}
                    description={props.diffsDescription}
                >
                    <Stack>
                        {props.mostlyChanged ? (
                            <Alert
                                tone="warning"
                                title={props.mostlyChangedTitle}
                                dismissible={false}
                            >
                                {props.mostlyChangedText}
                            </Alert>
                        ) : null}
                        <Table>
                            <tbody>
                                {props.diffs.map((diff) => (
                                    <tr key={diff.shape}>
                                        <td>
                                            <InlineGroup>
                                                <Text
                                                    as="span"
                                                    variant="supporting"
                                                >
                                                    ×{diff.count}
                                                </Text>
                                                <Text as="span" variant="name">
                                                    {diff.shape}
                                                </Text>
                                            </InlineGroup>
                                            <Stack spacing="tight">
                                                {diff.examples.map(
                                                    (example) => (
                                                        <Text
                                                            variant="supporting"
                                                            key={example.name}
                                                        >
                                                            {example.name} —{" "}
                                                            {example.said}
                                                        </Text>
                                                    ),
                                                )}
                                                {diff.moreSaid ? (
                                                    <Text variant="supporting">
                                                        {diff.moreSaid}
                                                    </Text>
                                                ) : null}
                                            </Stack>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </Table>
                    </Stack>
                </FormSection>
            ) : null}
            {props.shapes.length ? (
                <FormSection
                    boxed
                    title={props.problemsTitle}
                    description={props.problemsDescription}
                >
                    <Table>
                        <tbody>
                            {props.shapes.map((shape) => (
                                <tr key={`${shape.severity}:${shape.shape}`}>
                                    <td>
                                        <InlineGroup>
                                            <Badge
                                                color={
                                                    shape.severity === "error"
                                                        ? "red"
                                                        : "amber"
                                                }
                                            >
                                                {shape.severityLabel}
                                            </Badge>
                                            <Text
                                                as="span"
                                                variant="supporting"
                                            >
                                                ×{shape.count}
                                            </Text>
                                            <Text as="span" variant="name">
                                                {shape.shape}
                                            </Text>
                                        </InlineGroup>
                                        <Stack spacing="tight">
                                            {shape.examples.map((example) => (
                                                <Text
                                                    variant="supporting"
                                                    key={`${example.where}:${example.message}`}
                                                >
                                                    {example.where} —{" "}
                                                    {example.message}
                                                </Text>
                                            ))}
                                        </Stack>
                                    </td>
                                </tr>
                            ))}
                        </tbody>
                    </Table>
                </FormSection>
            ) : null}
            {props.examples.length ? (
                <FormSection
                    boxed
                    title={props.examplesTitle}
                    description={props.examplesDescription}
                >
                    <Stack>
                        {props.examples.map((example) => (
                            <Card key={example.sourceSaid}>
                                <Text variant="small-strong">
                                    {example.sourceSaid}
                                </Text>
                                <Stack spacing="tight">
                                    {example.creates.map((created) => (
                                        <Text
                                            variant="supporting"
                                            key={`${created.kind}:${created.name}:${created.action}`}
                                        >
                                            {createdSaid(created)}
                                        </Text>
                                    ))}
                                </Stack>
                            </Card>
                        ))}
                    </Stack>
                </FormSection>
            ) : null}
        </WorkflowLayout>
    );
}
