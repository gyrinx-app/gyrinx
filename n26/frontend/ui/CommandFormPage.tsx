import { type ComponentProps } from "react";
import {
    Button,
    ButtonLink,
    FieldErrors,
    FieldErrorSummary,
    FormActions,
    WorkflowPage,
    type useWorkflowForm,
} from ".";
type Props = Pick<
    ComponentProps<typeof WorkflowPage>,
    "title" | "lead" | "breadcrumb" | "children"
> & {
    action: string;
    csrfToken: string;
    cancelUrl: string;
    submitLabel: string;
    inlineFields?: string[];
    onReview?: () => void;
    workflow: Pick<
        ReturnType<typeof useWorkflowForm>,
        | "save"
        | "errors"
        | "notice"
        | "pending"
        | "frozen"
        | "summary"
        | "clearFieldError"
    >;
};

export function CommandFormPage({
    csrfToken,
    cancelUrl,
    submitLabel,
    workflow,
    onReview,
    children,
    inlineFields = [],
    ...page
}: Props) {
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
        <WorkflowPage
            {...page}
            method="post"
            noValidate={inlineFields.length > 0}
            onSubmit={workflow.save}
            onChange={(event) => {
                const field = event.target;
                if (
                    (field instanceof HTMLInputElement ||
                        field instanceof HTMLTextAreaElement ||
                        field instanceof HTMLSelectElement) &&
                    inlineFields.includes(field.name)
                )
                    workflow.clearFieldError(field.name);
            }}
            aria-busy={workflow.pending}
            footer={
                <FormActions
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
                    <ButtonLink href={cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    {submitLabel && (
                        <Button
                            type={onReview ? "button" : "submit"}
                            onClick={onReview}
                            variant="success"
                            busy={workflow.pending}
                            disabled={workflow.pending}
                        >
                            {submitLabel}
                        </Button>
                    )}
                </FormActions>
            }
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <fieldset disabled={workflow.frozen} className="contents">
                {children}
            </fieldset>
        </WorkflowPage>
    );
}
