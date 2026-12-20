import { useState } from "react";
import { fieldErrors, type FormErrors } from "../../http/command";
import { CommandActions } from "../../ui/CommandFormPage";
import {
    Alert,
    Breadcrumbs,
    ButtonLink,
    CheckboxCard,
    FormSection,
    InlineGroup,
    Stack,
    Text,
    UserLink,
    WorkflowPage,
    type BadgeMark,
    type WorkflowResult,
    useWorkflowForm,
} from "../../ui";

type Person = {
    name: string;
    href?: string;
    badge?: BadgeMark | null;
};

type Crumb = {
    label: string;
    href?: string;
    person?: Person | null;
};

type TableRow = {
    value: string;
    name: string;
    detail: string;
    checked: boolean;
};

type Section = {
    id: string;
    title: string;
    intro: string;
    legend: string;
    ticksHelp: string;
    empty: string;
    included: string;
    given: { id: string; name: string; detail: string }[];
    offered: TableRow[];
};

export type CampaignTablesProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    submitVariant: "primary" | "success";
    cancelUrl: string;
    cancelLabel: string;
    recoveryKey: string;
    breadcrumbs: Crumb[];
    errors: FormErrors;
    values: { request_key: string };
    manageHref: string;
    createHref: string;
    createLabel: string;
    sections: Section[];
    emptyState: { title: string; body: string; addHref: string } | null;
};

function interpret(
    status: number,
    data: Record<string, unknown>,
): WorkflowResult | null {
    if (status === 200 && typeof data.nextUrl === "string")
        return { kind: "saved", nextUrl: data.nextUrl };
    if ((status === 422 || status === 409) && fieldErrors(data.errors))
        return { kind: "invalid", errors: data.errors };
    return null;
}

export function CampaignTables({
    onNavigate,
    ...props
}: CampaignTablesProps & { onNavigate?: (url: string) => void }) {
    const form = useWorkflowForm({
        values: props.values,
        errors: props.errors,
        commandHref: props.action,
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate,
        interpret,
    });
    const { values, pending, uncertain, save } = form;
    const submitLabel = uncertain
        ? "Retry save"
        : props.sections.some((section) => section.offered.length > 0)
          ? props.submitLabel
          : "";
    const stored = form.recoveredSubmission
        ? form.recoveredSubmission.body.getAll("open")
        : null;
    const initial = props.sections.flatMap((section) =>
        section.offered.filter((row) => row.checked).map((row) => row.value),
    );
    const [picked, setPicked] = useState<string[] | null>(null);
    const selected = new Set(picked ?? stored ?? initial);

    function toggle(value: string, checked: boolean) {
        form.clearFieldError("open");
        setPicked((current) => {
            const next = new Set(current ?? stored ?? initial);
            if (checked) next.add(value);
            else next.delete(value);
            return [...next];
        });
    }

    return (
        <WorkflowPage
            method="post"
            action={props.action}
            onSubmit={save}
            aria-busy={pending}
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : { label: crumb.label, href: crumb.href },
                    )}
                />
            }
            actions={
                props.emptyState ? (
                    <ButtonLink
                        href={props.emptyState.addHref}
                        size="sm"
                        variant={submitLabel ? "default" : "primary"}
                    >
                        Add asset type
                    </ButtonLink>
                ) : (
                    <InlineGroup>
                        <ButtonLink href={props.manageHref} size="sm">
                            Manage tables
                        </ButtonLink>
                        <ButtonLink
                            href={props.createHref}
                            size="sm"
                            variant={submitLabel ? "default" : "primary"}
                        >
                            {props.createLabel}
                        </ButtonLink>
                    </InlineGroup>
                )
            }
            footer={
                <CommandActions
                    workflow={form}
                    variant={props.submitVariant}
                    cancelUrl={props.cancelUrl}
                    cancelLabel={
                        submitLabel ? props.cancelLabel : "Back to campaign"
                    }
                    submitLabel={submitLabel}
                />
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <Stack as="fieldset" spacing="roomy" disabled={form.frozen}>
                {props.emptyState && (
                    <Alert
                        tone="info"
                        title={props.emptyState.title}
                        dismissible={false}
                    >
                        {props.emptyState.body}
                    </Alert>
                )}
                {props.sections.map((section) => (
                    <FormSection
                        key={section.id}
                        boxed
                        title={section.title}
                        description={section.intro}
                    >
                        {section.given.length > 0 && (
                            <Stack spacing="compact">
                                {section.given.map((table) => (
                                    <div
                                        key={table.id}
                                        className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 rounded-box border border-box-border p-4"
                                    >
                                        <span>
                                            <Text as="span" variant="name">
                                                {table.name}
                                            </Text>
                                            <Text
                                                as="span"
                                                variant="supporting"
                                                className="block"
                                            >
                                                {table.detail}
                                            </Text>
                                        </span>
                                        <Text as="span" variant="supporting">
                                            {section.included}
                                        </Text>
                                    </div>
                                ))}
                            </Stack>
                        )}
                        {section.offered.length > 0 ? (
                            <fieldset className="min-w-0">
                                <Text
                                    as="legend"
                                    variant="name"
                                    className="mb-1.5 block"
                                >
                                    {section.legend}
                                </Text>
                                <Text variant="muted" className="mb-2">
                                    {section.ticksHelp}
                                </Text>
                                <Stack spacing="compact">
                                    {section.offered.map((table) => (
                                        <CheckboxCard
                                            key={table.value}
                                            wrap
                                            className="wrap-anywhere"
                                            name="open"
                                            value={table.value}
                                            label={table.name}
                                            description={table.detail}
                                            checked={selected.has(table.value)}
                                            onCheckedChange={(checked) =>
                                                toggle(table.value, checked)
                                            }
                                        />
                                    ))}
                                </Stack>
                            </fieldset>
                        ) : (
                            section.given.length === 0 && (
                                <Text variant="supporting">
                                    {section.empty}
                                </Text>
                            )
                        )}
                    </FormSection>
                ))}
            </Stack>
        </WorkflowPage>
    );
}
