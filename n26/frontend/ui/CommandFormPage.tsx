import { type ComponentProps } from "react";
import {
    Button,
    ButtonLink,
    Dialog,
    FieldErrors,
    FieldErrorSummary,
    FormActions,
    InlineGroup,
    Stack,
    WorkflowPage,
    type useWorkflowForm,
} from ".";
type Props = Pick<
    ComponentProps<typeof WorkflowPage>,
    "breadcrumb" | "children"
> & {
    title: string;
    lead?: string;
    action: string;
    csrfToken: string;
    cancelUrl: string;
    submitLabel: string;
    inlineFields?: string[];
    onReview?: () => void;
    onRecover?: () => void;
    onDismiss?: () => void;
    variant?: ComponentProps<typeof Button>["variant"];
    workflow: Pick<
        ReturnType<typeof useWorkflowForm>,
        | "save"
        | "errors"
        | "notice"
        | "pending"
        | "reloadSession"
        | "frozen"
        | "summary"
        | "clearFieldError"
    >;
};

export function CommandActions({
    cancelUrl,
    submitLabel,
    workflow,
    inlineFields = [],
    onReview,
    onRecover,
    cancelLabel = "Cancel",
    submitDisabled = false,
    variant = "success",
    onDismiss,
    onCancel = onDismiss,
}: Pick<
    Props,
    | "cancelUrl"
    | "submitLabel"
    | "workflow"
    | "inlineFields"
    | "onReview"
    | "onRecover"
> & {
    cancelLabel?: string;
    submitDisabled?: boolean;
    variant?: ComponentProps<typeof Button>["variant"];
    onDismiss?: () => void;
    onCancel?: () => void;
}) {
    const recover = workflow.reloadSession ?? onRecover;
    const issueCount = inlineFields.reduce(
        (total, field) => total + (workflow.errors[field]?.length ?? 0),
        0,
    );
    const errors = [
        workflow.notice,
        ...Object.entries(workflow.errors)
            .filter(([name]) => !inlineFields.includes(name))
            .flatMap(([, messages]) => messages),
    ].filter(Boolean);
    return (
        <FormActions
            className={onDismiss ? "border-t border-box-border pt-5" : ""}
            issueCount={issueCount}
            issueRef={errors.length ? undefined : workflow.summary}
        >
            {errors.length > 0 && (
                <FieldErrorSummary
                    ref={workflow.summary}
                    aria-label="Save errors"
                >
                    <FieldErrors errors={errors} />
                </FieldErrorSummary>
            )}
            <InlineGroup>
                {onCancel ? (
                    <Button
                        type="button"
                        variant="ghost"
                        disabled={workflow.pending}
                        onClick={onCancel}
                    >
                        {cancelLabel}
                    </Button>
                ) : cancelUrl ? (
                    <ButtonLink href={cancelUrl} variant="ghost">
                        {cancelLabel}
                    </ButtonLink>
                ) : null}
                {recover && (
                    <Button
                        type="button"
                        variant={workflow.reloadSession ? "primary" : "ghost"}
                        disabled={workflow.pending}
                        onClick={recover}
                    >
                        Reload form
                    </Button>
                )}
                {submitLabel && !workflow.reloadSession && (
                    <Button
                        type={onReview ? "button" : "submit"}
                        onClick={onReview}
                        variant={variant}
                        busy={workflow.pending}
                        disabled={workflow.pending || submitDisabled}
                    >
                        {submitLabel}
                    </Button>
                )}
            </InlineGroup>
        </FormActions>
    );
}

export function CommandFormPage({
    csrfToken,
    cancelUrl,
    submitLabel,
    workflow,
    onReview,
    onRecover,
    onDismiss,
    variant,
    children,
    inlineFields = [],
    ...page
}: Props) {
    const footer = (
        <CommandActions
            cancelUrl={cancelUrl}
            submitLabel={submitLabel}
            workflow={workflow}
            inlineFields={inlineFields}
            onReview={onReview}
            onRecover={onRecover}
            onDismiss={onDismiss}
            variant={variant}
        />
    );
    const fields = (
        <>
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {onDismiss ? (
                <fieldset disabled={workflow.frozen} className="contents">
                    {children}
                </fieldset>
            ) : (
                <Stack as="fieldset" disabled={workflow.frozen} spacing="page">
                    {children}
                </Stack>
            )}
        </>
    );
    function onChange(event: React.FormEvent<HTMLFormElement>) {
        const field = event.target;
        if (
            (field instanceof HTMLInputElement ||
                field instanceof HTMLTextAreaElement ||
                field instanceof HTMLSelectElement) &&
            inlineFields.includes(field.name)
        )
            workflow.clearFieldError(field.name);
    }
    const validation = { noValidate: inlineFields.length > 0, onChange };
    if (onDismiss)
        return (
            <Dialog
                title={page.title}
                lead={page.lead}
                onDismiss={onDismiss}
                onSubmit={workflow.save}
                pending={workflow.pending}
                formProps={{
                    method: "post",
                    action: page.action,
                    ...validation,
                }}
                footer={footer}
            >
                {fields}
            </Dialog>
        );
    return (
        <WorkflowPage
            {...page}
            method="post"
            {...validation}
            onSubmit={workflow.save}
            aria-busy={workflow.pending}
            footer={footer}
        >
            {fields}
        </WorkflowPage>
    );
}
