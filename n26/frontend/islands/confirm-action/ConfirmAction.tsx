import {
    Fragment,
    useEffect,
    useRef,
    useState,
    type ComponentProps,
} from "react";
import {
    Alert,
    Breadcrumbs,
    Button,
    ButtonLink,
    Checkbox,
    FormActions,
    SectionHeading,
    Tally,
    Text,
    UserLink,
    WorkflowPage,
    type AlertTone,
} from "../../ui";

type Person = ComponentProps<typeof UserLink>;
type Fact = ComponentProps<typeof Tally>["facts"][number];

export type ConfirmActionProps = {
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
    }>;
    facts: Fact[];
    checkbox: {
        name: string;
        value: string;
        label: string;
        description: string;
        checked: boolean;
    } | null;
    hidden: Array<{ name: string; value: string }>;
    notes: string[];
    sections: Array<{
        title: string;
        lines: Array<{ label: string; value: string; muted: boolean }>;
    }>;
    empty: string;
};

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

    return (
        <WorkflowPage
            method="post"
            action={props.action}
            aria-busy={pending}
            title={props.title}
            lead={props.lead}
            breadcrumb={
                <Breadcrumbs
                    items={props.breadcrumbs.map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : { label: crumb.label, href: crumb.href },
                    )}
                />
            }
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
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.hidden.map((field, index) => (
                <input
                    key={`${field.name}-${index}`}
                    type="hidden"
                    name={field.name}
                    value={field.value}
                />
            ))}
            {props.alerts.map((alert, index) => (
                <Alert
                    key={index}
                    tone={alert.tone}
                    title={alert.title}
                    dismissible={false}
                >
                    <p>{alert.body}</p>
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
            {props.notes.map((note) => (
                <Text key={note} as="p" variant="small">
                    {note}
                </Text>
            ))}
            {props.sections.map((section) => (
                <section key={section.title}>
                    <SectionHeading level={2} variant="compact">
                        {section.title}
                    </SectionHeading>
                    <Text
                        as="dl"
                        variant="small"
                        className="mt-2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-x-4 gap-y-1"
                    >
                        {section.lines.map((line, index) => (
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
                </section>
            ))}
            {props.empty ? (
                <Text as="p" variant="supporting">
                    {props.empty}
                </Text>
            ) : null}
        </WorkflowPage>
    );
}
