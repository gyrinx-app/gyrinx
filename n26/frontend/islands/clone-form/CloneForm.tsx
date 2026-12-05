import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    UserLink,
    WorkflowPage,
    type BadgeMark,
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

type NameField = {
    label: string;
    value: string;
    errors: string[];
    maxLength: number;
};

export type CloneFormProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    sectionTitle: string;
    fieldId: string;
    name: NameField;
    errors: string[];
    breadcrumbs: Crumb[];
};

export function CloneForm({
    title,
    lead,
    action,
    csrfToken,
    submitLabel,
    cancelUrl,
    sectionTitle,
    fieldId,
    name,
    errors,
    breadcrumbs,
}: CloneFormProps) {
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

    function onSubmit(event: FormEvent) {
        if (submitting.current) {
            event.preventDefault();
            return;
        }
        submitting.current = true;
        setPending(true);
    }

    return (
        <WorkflowPage
            method="post"
            action={action}
            aria-busy={pending}
            onSubmit={onSubmit}
            title={title}
            lead={lead}
            breadcrumb={
                <Breadcrumbs
                    items={breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : {
                                  label: crumb.label,
                                  href: crumb.href || undefined,
                              },
                    )}
                />
            }
            footer={
                <FormActions>
                    <ButtonLink href={cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    <Button
                        type="submit"
                        variant="success"
                        busy={pending}
                        disabled={pending}
                    >
                        {submitLabel}
                    </Button>
                </FormActions>
            }
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            <FormSection boxed title={sectionTitle}>
                <Field
                    label={`${name.label} *`}
                    htmlFor={fieldId}
                    errors={name.errors}
                >
                    <Input
                        name="name"
                        autoComplete="off"
                        autoFocus
                        required
                        maxLength={name.maxLength}
                        defaultValue={name.value}
                    />
                </Field>
            </FormSection>
        </WorkflowPage>
    );
}
