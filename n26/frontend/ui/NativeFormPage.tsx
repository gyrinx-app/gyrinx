import {
    useEffect,
    useRef,
    useState,
    type ComponentProps,
    type FormEvent,
} from "react";
import { Button, ButtonLink, FormActions, WorkflowPage } from ".";

type Props = Pick<
    ComponentProps<typeof WorkflowPage>,
    "action" | "title" | "lead" | "breadcrumb" | "children"
> & {
    csrfToken: string;
    cancelUrl: string;
    submitLabel: string;
};

export function NativeFormPage({
    csrfToken,
    cancelUrl,
    submitLabel,
    children,
    ...page
}: Props) {
    const submitting = useRef(false);
    const [pending, setPending] = useState(false);

    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            if (event.persisted) {
                submitting.current = false;
                setPending(false);
            }
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, []);

    function submit(event: FormEvent<HTMLFormElement>) {
        if (submitting.current) {
            event.preventDefault();
            return;
        }
        submitting.current = true;
        setPending(true);
    }

    return (
        <WorkflowPage
            {...page}
            method="post"
            aria-busy={pending}
            onSubmit={submit}
            footer={
                <FormActions>
                    <ButtonLink href={cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    {submitLabel && (
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            {submitLabel}
                        </Button>
                    )}
                </FormActions>
            }
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {children}
        </WorkflowPage>
    );
}
