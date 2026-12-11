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
    onReview?: () => void;
    workflow: Pick<
        ReturnType<typeof useWorkflowForm>,
        "save" | "errors" | "notice" | "pending" | "frozen" | "summary"
    >;
};

export function CommandFormPage({
    csrfToken,
    cancelUrl,
    submitLabel,
    workflow,
    onReview,
    children,
    ...page
}: Props) {
    const errors = [
        workflow.notice,
        ...Object.values(workflow.errors).flat(),
    ].filter(Boolean);
    return (
        <WorkflowPage
            {...page}
            method="post"
            onSubmit={workflow.save}
            aria-busy={workflow.pending}
            footer={
                <FormActions>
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
            {errors.length > 0 && (
                <FieldErrorSummary
                    ref={workflow.summary}
                    aria-label="Save errors"
                >
                    <FieldErrors errors={errors} />
                </FieldErrorSummary>
            )}
            <fieldset disabled={workflow.frozen} className="contents">
                {children}
            </fieldset>
        </WorkflowPage>
    );
}
