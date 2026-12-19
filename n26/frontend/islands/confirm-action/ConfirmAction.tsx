import { useEffect, useRef, useState } from "react";
import { Button, ButtonLink, FormActions, WorkflowPage } from "../../ui";
import {
    CommandConfirmation,
    ConfirmationBody,
    ConfirmationBreadcrumbs,
    type ConfirmActionProps,
} from "../../ui/Confirmation";

export type { ConfirmActionProps };

export function ConfirmAction(props: ConfirmActionProps) {
    const [pending, setPending] = useState(false);
    const submitting = useRef(false);

    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (!event.persisted) return;
            submitting.current = false;
            setPending(false);
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);

    if (props.command)
        return <CommandConfirmation page={props} command={props.command} />;
    return (
        <WorkflowPage
            method="post"
            action={props.action}
            aria-busy={pending}
            title={props.title}
            lead={props.lead}
            breadcrumb={<ConfirmationBreadcrumbs props={props} />}
            footer={
                <FormActions>
                    {props.cancelUrl ? (
                        <ButtonLink href={props.cancelUrl} variant="ghost">
                            {props.cancelLabel}
                        </ButtonLink>
                    ) : null}
                    {props.submitLabel ? (
                        <Button
                            type="submit"
                            variant={props.submitVariant}
                            busy={pending}
                            disabled={pending}
                        >
                            {props.submitLabel}
                        </Button>
                    ) : null}
                </FormActions>
            }
            onSubmit={(event) => {
                if (!props.submitLabel || submitting.current) {
                    event.preventDefault();
                    return;
                }
                submitting.current = true;
                setPending(true);
            }}
        >
            <ConfirmationBody props={props} />
        </WorkflowPage>
    );
}
