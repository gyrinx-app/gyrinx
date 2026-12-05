import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Card,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Icon,
    Link,
    Text,
    Textarea,
    UserLink,
    WorkflowPage,
    choiceRecipes,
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

function DieFace({ value }: { value: string }) {
    const die = choiceRecipes.die;
    const faces = die.faces as Record<string, readonly boolean[]>;
    const pips = faces[value] ?? Array.from({ length: 9 }, () => false);
    return (
        <Text as="span" variant="figure">
            <span
                className={die.root}
                role="img"
                aria-label={`A die showing ${value}`}
            >
                {pips.map((filled, index) => (
                    <span
                        key={index}
                        className={filled ? die.filledPip : die.pip}
                    />
                ))}
            </span>
        </Text>
    );
}

export type RecordedRollProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    cancelLabel: string;
    breadcrumbs: Crumb[];
    errors: string[];
    sourceLine: string;
    groups: Array<{ value: number; faces: string[] }>;
    beforeModifier: string;
    total: number;
    calculation: string;
    modifierLine: string;
    details: string[];
    battle: { label: string; href: string } | null;
    mayNote: boolean;
    outcome: { value: string; errors: string[] };
    savedOutcome: string;
};

export function RecordedRoll(props: RecordedRollProps) {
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
            action={props.action}
            aria-busy={pending}
            onSubmit={onSubmit}
            title={
                <>
                    <Icon
                        name="dices"
                        className="mr-2 inline-block size-6 align-text-bottom sm:size-7"
                    />
                    {props.title}
                </>
            }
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
                        {props.cancelLabel}
                    </ButtonLink>
                    {props.mayNote && (
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            {props.submitLabel}
                        </Button>
                    )}
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            <Card>
                <div className="flex flex-col gap-4">
                    <Text variant="supporting">{props.sourceLine}</Text>
                    {props.groups.length > 0 ? (
                        <div className="flex flex-wrap gap-4">
                            {props.groups.map((group, groupIndex) => (
                                <div key={groupIndex} className="flex gap-2">
                                    {group.faces.map((face, faceIndex) => (
                                        <DieFace
                                            key={`${groupIndex}-${faceIndex}`}
                                            value={face}
                                        />
                                    ))}
                                </div>
                            ))}
                        </div>
                    ) : (
                        <Text variant="muted">{props.beforeModifier}</Text>
                    )}
                    <Text variant="supporting">Total</Text>
                    <Text variant="figure">{props.total}</Text>
                    <Text variant="body" className="break-words tabular-nums">
                        {props.calculation}
                    </Text>
                    {props.modifierLine && (
                        <Text variant="supporting">{props.modifierLine}</Text>
                    )}
                    {props.details.map((line) => (
                        <Text key={line} variant="supporting">
                            {line}
                        </Text>
                    ))}
                    {props.battle && (
                        <Text variant="supporting">
                            Battle:{" "}
                            <Link href={props.battle.href} tone="current">
                                {props.battle.label}
                            </Link>
                        </Text>
                    )}
                </div>
            </Card>
            {props.mayNote ? (
                <FormSection
                    boxed
                    title="Outcome note"
                    description="Optionally describe what the result means. The dice result is already saved."
                >
                    <Field
                        label="Note"
                        htmlFor="roll-outcome"
                        errors={props.outcome.errors}
                    >
                        <Textarea
                            id="roll-outcome"
                            name="outcome"
                            rows={4}
                            maxLength={512}
                            defaultValue={props.outcome.value}
                        />
                    </Field>
                </FormSection>
            ) : (
                props.savedOutcome && (
                    <FormSection title="Outcome note">
                        <Text className="whitespace-pre-line" variant="body">
                            {props.savedOutcome}
                        </Text>
                    </FormSection>
                )
            )}
        </WorkflowPage>
    );
}
