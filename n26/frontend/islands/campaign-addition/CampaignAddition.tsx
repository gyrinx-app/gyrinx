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
    Textarea,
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

type TextField = {
    label: string;
    description: string;
    errors: string[];
    value: string;
    maxLength?: number;
};

type NumberField = TextField & { min?: number };

type AdditionPage = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    sectionTitle: string;
    errors: string[];
    breadcrumbs: Crumb[];
    name: TextField;
};

export type CampaignAdditionProps =
    | (AdditionPage & { kind: "counter"; opening: NumberField })
    | (AdditionPage & { kind: "label"; options: TextField });

export function CampaignAddition(props: CampaignAdditionProps) {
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

    const nameId = props.kind === "counter" ? "counter-name" : "label-name";

    return (
        <WorkflowPage
            method="post"
            action={props.action}
            aria-busy={pending}
            onSubmit={onSubmit}
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) =>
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
                    <ButtonLink href={props.cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    <Button
                        type="submit"
                        variant="success"
                        busy={pending}
                        disabled={pending}
                    >
                        {props.submitLabel}
                    </Button>
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            <FormSection boxed title={props.sectionTitle}>
                <Field
                    label={`${props.name.label} *`}
                    htmlFor={nameId}
                    description={props.name.description || undefined}
                    descriptionPlacement="before"
                    errors={props.name.errors}
                >
                    <Input
                        name="name"
                        autoComplete="off"
                        maxLength={props.name.maxLength}
                        defaultValue={props.name.value}
                    />
                </Field>
                {props.kind === "counter" ? (
                    <Field
                        label={`${props.opening.label} *`}
                        htmlFor="counter-opening"
                        description={props.opening.description || undefined}
                        descriptionPlacement="before"
                        errors={props.opening.errors}
                    >
                        <Input
                            name="opening"
                            type="number"
                            min={props.opening.min}
                            inputMode="numeric"
                            defaultValue={props.opening.value}
                        />
                    </Field>
                ) : (
                    <Field
                        label={`${props.options.label} *`}
                        htmlFor="label-options"
                        description={props.options.description || undefined}
                        descriptionPlacement="before"
                        errors={props.options.errors}
                    >
                        <Textarea
                            name="options"
                            rows={4}
                            defaultValue={props.options.value}
                        />
                    </Field>
                )}
            </FormSection>
        </WorkflowPage>
    );
}
