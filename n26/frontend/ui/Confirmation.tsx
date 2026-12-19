import { Fragment, useState, type ComponentProps } from "react";
import {
    Alert,
    Breadcrumbs,
    Button,
    Checkbox,
    Dialog,
    FieldErrors,
    FormSection,
    useWorkflowForm,
    type WorkflowResult,
    InlineError,
    Link,
    RadioGroup,
    RadioOption,
    SectionHeading,
    Stack,
    Tally,
    Text,
    UserLink,
    WorkflowPage,
    type AlertTone,
} from ".";
import { CommandActions } from "./CommandFormPage";
import { fieldErrors } from "../http/command";

type Person = ComponentProps<typeof UserLink>;
type Fact = ComponentProps<typeof Tally>["facts"][number];
type Line = { label: string; value: string; muted: boolean };
type NoteTone = "body" | "small" | "supporting";

export type ConfirmActionProps = {
    command?: { viewer: string; requestKey: string; revision: string };
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    submitVariant: NonNullable<ComponentProps<typeof Button>["variant"]>;
    cancelUrl: string;
    cancelLabel: string;
    breadcrumbs: Array<{
        label: string;
        href?: string;
        person?: Person | null;
    }>;
    alerts: Array<{
        tone: AlertTone;
        title: string;
        body: string;
        aside: { lead: string; rest: string } | null;
        person?: Person | null;
    }>;
    facts: Fact[];
    checkbox: {
        name: string;
        value: string;
        label: string;
        description: string;
        checked: boolean;
    } | null;
    hidden: Array<[string, string]>;
    notes: Array<string | { text: string; tone?: NoteTone }>;
    sections: Array<{
        title: string;
        note?: string;
        lines: Line[];
        groups?: Array<{ title: string; lines: Line[] }>;
        links?: Array<{ label: string; href: string }>;
    }>;
    empty: string;
    bullets: string[];
    choice: {
        name: string;
        legend: string;
        items: string[];
        options: Array<{
            value: string;
            label: string;
            description: string;
            checked: boolean;
        }>;
    } | null;
    errors: string[];
};

function noteCopy(note: ConfirmActionProps["notes"][number]) {
    if (typeof note === "string") return { text: note, tone: "small" as const };
    return { text: note.text, tone: note.tone ?? "small" };
}

function Lines({ lines }: { lines: Line[] }) {
    return (
        <Text
            as="dl"
            variant="small"
            className="mt-2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-x-4 gap-y-1"
        >
            {lines.map((line, index) => (
                <Fragment key={index}>
                    <Text
                        as="dt"
                        variant="muted"
                        className="[overflow-wrap:anywhere]"
                    >
                        {line.label}
                    </Text>
                    <Text
                        as="dd"
                        variant={line.muted ? "muted" : "small"}
                        className="[overflow-wrap:anywhere]"
                    >
                        {line.value}
                    </Text>
                </Fragment>
            ))}
        </Text>
    );
}

function ChoiceFields({
    choice,
    value,
    errors = [],
    clearError,
}: {
    value?: string;
    errors?: string[];
    clearError?: () => void;
    choice: NonNullable<ConfirmActionProps["choice"]>;
}) {
    const initial =
        choice.options.find((option) => option.checked)?.value ?? "";
    const [selected, setSelected] = useState(value ?? initial);
    return (
        <RadioGroup legend={choice.legend}>
            {choice.items.length > 0 ? (
                <Text as="ul" variant="small">
                    {choice.items.map((item, index) => (
                        <li key={`${item}-${index}`}>{item}</li>
                    ))}
                </Text>
            ) : null}
            {choice.options.map((option) => (
                <RadioOption
                    key={option.value}
                    name={choice.name}
                    value={option.value}
                    label={option.label}
                    description={option.description}
                    checked={selected === option.value}
                    onChange={() => {
                        setSelected(option.value);
                        clearError?.();
                    }}
                />
            ))}
            {errors.length > 0 && <FieldErrors errors={errors} />}
        </RadioGroup>
    );
}

export function ConfirmationBreadcrumbs({
    props,
}: {
    props: ConfirmActionProps;
}) {
    return (
        <Breadcrumbs
            items={props.breadcrumbs.map((crumb) =>
                crumb.person
                    ? { label: <UserLink {...crumb.person} /> }
                    : { label: crumb.label, href: crumb.href },
            )}
        />
    );
}

export function ConfirmationBody({
    props,
    choice,
    errors,
    clearError,
}: {
    props: ConfirmActionProps;
    choice?: string;
    errors?: string[];
    clearError?: () => void;
}) {
    return (
        <>
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.hidden.map(([name, value], index) => (
                <input
                    key={`${name}-${index}`}
                    type="hidden"
                    name={name}
                    value={value}
                />
            ))}
            {props.errors.map((error) => (
                <InlineError key={error}>{error}</InlineError>
            ))}
            {props.alerts.map((alert, index) => (
                <Alert
                    key={index}
                    tone={alert.tone}
                    title={alert.title}
                    dismissible={false}
                >
                    <p>
                        {alert.person ? (
                            <>
                                <UserLink {...alert.person} />{" "}
                            </>
                        ) : null}
                        {alert.body}
                    </p>
                    {alert.aside ? (
                        <p className="mt-1">
                            <strong>{alert.aside.lead}</strong>
                            {alert.aside.rest ? ` ${alert.aside.rest}` : null}
                        </p>
                    ) : null}
                </Alert>
            ))}
            {props.facts.length > 0 ? (
                <div className="max-w-sm">
                    <Tally facts={props.facts} />
                </div>
            ) : null}
            {props.checkbox ? (
                <label className="flex cursor-pointer items-start gap-2.5">
                    <Checkbox
                        className="mt-0.5"
                        name={props.checkbox.name}
                        value={props.checkbox.value}
                        defaultChecked={props.checkbox.checked}
                    />
                    <span>
                        <Text as="span" variant="small">
                            {props.checkbox.label}
                        </Text>
                        {props.checkbox.description ? (
                            <Text as="span" variant="muted" className="block">
                                {props.checkbox.description}
                            </Text>
                        ) : null}
                    </span>
                </label>
            ) : null}
            {props.bullets.length > 0 ? (
                <Text
                    as="ul"
                    variant="body"
                    className="list-disc space-y-2 pl-5"
                >
                    {props.bullets.map((line, index) => (
                        <li key={index}>{line}</li>
                    ))}
                </Text>
            ) : null}
            {props.choice ? (
                <FormSection boxed={!!props.command}>
                    <ChoiceFields
                        choice={props.choice}
                        value={choice}
                        errors={errors}
                        clearError={clearError}
                    />
                </FormSection>
            ) : null}
            {props.notes.map((note, index) => {
                const written = noteCopy(note);
                return (
                    <Text key={index} as="p" variant={written.tone}>
                        {written.text}
                    </Text>
                );
            })}
            {props.sections.map((section, index) => (
                <section key={`${section.title}-${index}`}>
                    <SectionHeading level={2} variant="compact">
                        {section.title}
                    </SectionHeading>
                    {section.note ? (
                        <Text as="p" variant="supporting" className="mt-1">
                            {section.note}
                        </Text>
                    ) : null}
                    {section.lines.length > 0 ? (
                        <Lines lines={section.lines} />
                    ) : null}
                    {section.groups?.map((group, groupIndex) => (
                        <div key={groupIndex} className="mt-2">
                            <SectionHeading level={3} variant="summary">
                                {group.title}
                            </SectionHeading>
                            {group.lines.length > 0 ? (
                                <Lines lines={group.lines} />
                            ) : null}
                        </div>
                    ))}
                    {section.links && section.links.length > 0 ? (
                        <Text
                            as="ul"
                            variant="small"
                            className="mt-2 space-y-1"
                        >
                            {section.links.map((link) => (
                                <li key={link.href}>
                                    <Link href={link.href}>{link.label}</Link>
                                </li>
                            ))}
                        </Text>
                    ) : null}
                </section>
            ))}
            {props.empty ? (
                <Text as="p" variant="supporting">
                    {props.empty}
                </Text>
            ) : null}
        </>
    );
}

type ConfirmationDialog = {
    href: string;
    onDismiss: () => void;
    onPending?: (value: boolean) => void;
    onReview: () => void;
    onUpdated: (data: Record<string, unknown>) => boolean;
};

export function CommandConfirmation({
    page,
    command,
    dialog,
    onNavigate,
}: {
    page: ConfirmActionProps;
    command: NonNullable<ConfirmActionProps["command"]>;
    dialog?: ConfirmationDialog;
    onNavigate?: (url: string) => void;
}) {
    const workflow = useWorkflowForm({
        values: { request_key: command.requestKey, revision: command.revision },
        errors: {},
        recoveryKey: `n26:confirm:${command.viewer}:${page.action}`,
        commandHref: dialog?.href ?? page.action,
        csrfToken: page.csrfToken,
        onNavigate,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (
                status !== 200 ||
                data.requestKey !== workflow.values.request_key
            )
                return null;
            if (dialog)
                return dialog.onUpdated(data) ? { kind: "updated" } : null;
            if (
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            return null;
        },
    });
    const field = page.choice?.name;
    const restored = workflow.recoveredSubmission?.body;
    const body = (
        <Stack as="fieldset" spacing="roomy" disabled={workflow.frozen}>
            <input
                type="hidden"
                name="request_key"
                value={workflow.values.request_key}
            />
            <input
                type="hidden"
                name="revision"
                value={workflow.values.revision}
            />
            {workflow.values.revision !== command.revision ? (
                <Alert tone="warning" dismissible={false}>
                    The details have changed since you submitted this form.
                    Retry to check the original result.
                </Alert>
            ) : (
                <ConfirmationBody
                    props={page}
                    choice={
                        field ? (restored?.get(field) ?? undefined) : undefined
                    }
                    errors={field ? workflow.errors[field] : undefined}
                    clearError={
                        field
                            ? () => workflow.clearFieldError(field)
                            : undefined
                    }
                />
            )}
        </Stack>
    );
    const actions = (
        <CommandActions
            workflow={workflow}
            inlineFields={field ? [field] : []}
            cancelUrl={page.cancelUrl}
            cancelLabel={page.cancelLabel}
            onDismiss={dialog?.onDismiss}
            variant={workflow.conflicted ? "primary" : page.submitVariant}
            onReview={
                workflow.conflicted
                    ? () => workflow.review(dialog?.onReview ?? page.action)
                    : undefined
            }
            submitLabel={
                workflow.conflicted
                    ? "Review changes"
                    : workflow.uncertain
                      ? "Retry save"
                      : page.submitLabel
            }
        />
    );
    if (dialog)
        return (
            <Dialog
                title={page.title}
                lead={page.lead}
                pending={workflow.pending}
                onSubmit={(event) => {
                    dialog.onPending?.(true);
                    void workflow
                        .save(event)
                        .finally(() => dialog.onPending?.(false));
                }}
                onDismiss={dialog.onDismiss}
                formProps={{ method: "post", action: page.action }}
            >
                {body}
                {actions}
            </Dialog>
        );
    return (
        <WorkflowPage
            title={page.title}
            lead={page.lead}
            breadcrumb={<ConfirmationBreadcrumbs props={page} />}
            action={page.action}
            method="post"
            onSubmit={workflow.save}
            aria-busy={workflow.pending}
            footer={actions}
        >
            {body}
        </WorkflowPage>
    );
}
