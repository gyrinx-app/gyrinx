import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    FieldErrors,
    FormActions,
    FormSection,
    RadioCard,
    RadioCards,
    Text,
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

type Gang = {
    value: string;
    label: string;
    description: string;
    checked: boolean;
};

export type AssetGangProps = {
    presentation: "page" | "dialog";
    title: string;
    verb: string;
    action: string;
    csrfToken: string;
    cancelUrl: string;
    legend: string;
    empty: string;
    heldBy: string;
    errors: string[];
    membershipErrors: string[];
    gangs: Gang[];
    breadcrumbs: Crumb[];
};

function Choices({
    focusChoice = false,
    ...props
}: AssetGangProps & { focusChoice?: boolean }) {
    const [selected, setSelected] = useState(
        props.gangs.find((gang) => gang.checked)?.value ?? "",
    );
    const focusValue =
        props.gangs.find((gang) => gang.checked)?.value ??
        props.gangs[0]?.value;
    return (
        <>
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            <FormSection boxed>
                {props.heldBy && (
                    <Text variant="supporting">
                        Currently held by {props.heldBy}.
                    </Text>
                )}
                <RadioCards
                    legend={props.legend}
                    min="min(100%, 18rem)"
                    errors={props.membershipErrors}
                >
                    {props.gangs.length === 0 ? (
                        <Text variant="supporting">{props.empty}</Text>
                    ) : (
                        props.gangs.map((gang) => (
                            <RadioCard
                                key={gang.value}
                                name="membership"
                                value={gang.value}
                                label={gang.label}
                                description={gang.description}
                                wrap
                                checked={selected === gang.value}
                                autoFocus={
                                    focusChoice && gang.value === focusValue
                                }
                                onChange={() => setSelected(gang.value)}
                            />
                        ))
                    )}
                </RadioCards>
            </FormSection>
        </>
    );
}

export function AssetGang(props: AssetGangProps) {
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

    if (props.presentation === "dialog")
        return <Choices {...props} focusChoice />;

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
            action={props.action}
            aria-busy={pending}
            onSubmit={onSubmit}
            title={props.title}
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
                        {props.verb}
                    </Button>
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <Choices {...props} />
        </WorkflowPage>
    );
}
