import {
    useEffect,
    useRef,
    useState,
    type ComponentProps,
    type FormEvent,
} from "react";
import { CommandError, fieldErrors, postForm } from "../http/command";
import {
    Button,
    ButtonLink,
    FieldErrors,
    FieldErrorSummary,
    FormActions,
    WorkflowPage,
} from ".";

type Props = Pick<
    ComponentProps<typeof WorkflowPage>,
    "title" | "lead" | "breadcrumb" | "children"
> & {
    action: string;
    csrfToken: string;
    cancelUrl: string;
    submitLabel: string;
};

export function CommandFormPage({
    csrfToken,
    cancelUrl,
    submitLabel,
    children,
    ...page
}: Props) {
    const locked = useRef(false);
    const [pending, setPending] = useState(false);
    const [uncertain, setUncertain] = useState(false);
    const [errors, setErrors] = useState<string[]>([]);
    const summary = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (errors.length) summary.current?.focus();
    }, [errors]);
    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            if (event.persisted && !uncertain) {
                locked.current = false;
                setPending(false);
            }
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [uncertain]);

    async function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (locked.current) return;
        const fields = new FormData(event.currentTarget);
        locked.current = true;
        setPending(true);
        setErrors([]);
        try {
            const { status, data } = await postForm(
                page.action,
                fields,
                csrfToken,
            );
            if (
                status === 200 &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            ) {
                window.location.assign(data.nextUrl);
                return;
            }
            if (
                status === 422 &&
                fieldErrors(data.errors) &&
                Object.keys(data.errors).length
            ) {
                setErrors(Object.values(data.errors).flat());
                locked.current = false;
            } else {
                throw new CommandError(
                    "The save could not be confirmed.",
                    "unknown",
                );
            }
        } catch (error) {
            if (error instanceof CommandError && error.outcome === "rejected") {
                locked.current = false;
                setErrors([error.message]);
            } else {
                setUncertain(true);
                setErrors([
                    "The save could not be confirmed. Check the campaign before submitting again.",
                ]);
            }
        }
        setPending(false);
    }

    return (
        <WorkflowPage
            {...page}
            method="post"
            onSubmit={submit}
            aria-busy={pending}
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
                            disabled={pending || uncertain}
                        >
                            {submitLabel}
                        </Button>
                    )}
                </FormActions>
            }
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.length > 0 && (
                <FieldErrorSummary ref={summary} aria-label="Save errors">
                    <FieldErrors errors={errors} />
                </FieldErrorSummary>
            )}
            <fieldset disabled={pending || uncertain} className="contents">
                {children}
            </fieldset>
        </WorkflowPage>
    );
}
