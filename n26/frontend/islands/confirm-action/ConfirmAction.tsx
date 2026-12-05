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
    InlineError,
    Link,
    RadioGroup,
    RadioOption,
    SectionHeading,
    Tally,
    Text,
    UserLink,
    WorkflowPage,
    type AlertTone,
} from "../../ui";

type Person = ComponentProps<typeof UserLink>;
type Fact = ComponentProps<typeof Tally>["facts"][number];
type Line = { label: string; value: string; muted: boolean };
type NoteTone = "body" | "small" | "supporting";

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
        person?: Person | null;
    }>;
    facts: Fact[];
    checkbox: {
        name: string;
        value: string;
        label: string;
        description: string;
        checked: boolean;
    } | null;
    hidden: Array<[string, string]>;
    notes: Array<string | { text: string; tone?: NoteTone }>;
    sections: Array<{
        title: string;
        note?: string;
        lines: Line[];
        groups?: Array<{ title: string; lines: Line[] }>;
        links?: Array<{ label: string; href: string }>;
    }>;
    empty: string;
    bullets: string[];
    choice: {
        name: string;
        legend: string;
        items: string[];
        options: Array<{
            value: string;
            label: string;
            description: string;
            checked: boolean;
        }>;
    } | null;
    errors: string[];
};

function noteCopy(note: ConfirmActionProps["notes"][number]) {
    if (typeof note === "string") return { text: note, tone: "small" as const };
    return { text: note.text, tone: note.tone ?? "small" };
}

function Lines({ lines }: { lines: Line[] }) {
    return (
        <Text
            as="dl"
            variant="small"
            className="mt-2 grid grid-cols-[minmax(0,1fr)_minmax(0,2fr)] gap-x-4 gap-y-1"
        >
            {lines.map((line, index) => (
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
    );
}

function ChoiceFields({
    choice,
}: {
    choice: NonNullable<ConfirmActionProps["choice"]>;
}) {
    const initial =
        choice.options.find((option) => option.checked)?.value ?? "";
    const [selected, setSelected] = useState(initial);
    return (
        <RadioGroup legend={choice.legend}>
            {choice.items.length > 0 ? (
                <Text as="ul" variant="small">
                    {choice.items.map((item, index) => (
                        <li key={`${item}-${index}`}>{item}</li>
                    ))}
                </Text>
            ) : null}
            {choice.options.map((option) => (
                <RadioOption
                    key={option.value}
                    name={choice.name}
                    value={option.value}
                    label={option.label}
                    description={option.description}
                    checked={selected === option.value}
                    onChange={() => setSelected(option.value)}
                />
            ))}
        </RadioGroup>
    );
}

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
            {props.hidden.map(([name, value], index) => (
                <input
                    key={`${name}-${index}`}
                    type="hidden"
                    name={name}
                    value={value}
                />
            ))}
            {props.errors.map((error) => (
                <InlineError key={error}>{error}</InlineError>
            ))}
            {props.alerts.map((alert, index) => (
                <Alert
                    key={index}
                    tone={alert.tone}
                    title={alert.title}
                    dismissible={false}
                >
                    <p>
                        {alert.person ? (
                            <>
                                <UserLink {...alert.person} />{" "}
                            </>
                        ) : null}
                        {alert.body}
                    </p>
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
            {props.bullets.length > 0 ? (
                <Text
                    as="ul"
                    variant="body"
                    className="list-disc space-y-2 pl-5"
                >
                    {props.bullets.map((line, index) => (
                        <li key={index}>{line}</li>
                    ))}
                </Text>
            ) : null}
            {props.choice ? <ChoiceFields choice={props.choice} /> : null}
            {props.notes.map((note, index) => {
                const written = noteCopy(note);
                return (
                    <Text key={index} as="p" variant={written.tone}>
                        {written.text}
                    </Text>
                );
            })}
            {props.sections.map((section, index) => (
                <section key={`${section.title}-${index}`}>
                    <SectionHeading level={2} variant="compact">
                        {section.title}
                    </SectionHeading>
                    {section.note ? (
                        <Text as="p" variant="supporting" className="mt-1">
                            {section.note}
                        </Text>
                    ) : null}
                    {section.lines.length > 0 ? (
                        <Lines lines={section.lines} />
                    ) : null}
                    {section.groups?.map((group, groupIndex) => (
                        <div key={groupIndex} className="mt-2">
                            <SectionHeading level={3} variant="summary">
                                {group.title}
                            </SectionHeading>
                            {group.lines.length > 0 ? (
                                <Lines lines={group.lines} />
                            ) : null}
                        </div>
                    ))}
                    {section.links && section.links.length > 0 ? (
                        <Text
                            as="ul"
                            variant="small"
                            className="mt-2 space-y-1"
                        >
                            {section.links.map((link) => (
                                <li key={link.href}>
                                    <Link href={link.href}>{link.label}</Link>
                                </li>
                            ))}
                        </Text>
                    ) : null}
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
