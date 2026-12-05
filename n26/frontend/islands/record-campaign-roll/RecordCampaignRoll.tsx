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
    NativeSelect,
    RadioCard,
    RadioCards,
    Text,
    UserLink,
    WorkflowPage,
    type BadgeMark,
} from "../../ui";
import {
    CampaignRollAttribution,
    type CampaignRollAttributionProps,
} from "./CampaignRollAttribution";
import {
    CampaignRollSource,
    type CampaignRollSourceProps,
} from "./CampaignRollSource";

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

type Choice = {
    id: string;
    name: string;
    label: string;
    value: string;
    errors: string[];
    options: Array<{ value: string; label: string }>;
};

export type RecordCampaignRollProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    cancelLabel: string;
    breadcrumbs: Crumb[];
    errors: string[];
    requestKeyErrors: string[];
    reason: { value: string; errors: string[] };
    dice: {
        value: string;
        errors: string[];
        choices: Array<{ value: string; label: string }>;
    };
    source: CampaignRollSourceProps;
    attribution: CampaignRollAttributionProps;
    battle: Choice;
};

export function RecordCampaignRoll(props: RecordCampaignRollProps) {
    const [dice, setDice] = useState(props.dice.value);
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
                        {props.cancelLabel}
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
            {props.requestKeyErrors.length > 0 && (
                <FieldErrors errors={props.requestKeyErrors} />
            )}
            <FormSection boxed title="The roll">
                <Field
                    label="Reason *"
                    htmlFor="roll-reason"
                    errors={props.reason.errors}
                >
                    <Input
                        id="roll-reason"
                        name="reason"
                        maxLength={200}
                        required
                        defaultValue={props.reason.value}
                        placeholder="e.g. Rare trade availability"
                    />
                </Field>
                <RadioCards
                    legend="Dice *"
                    min="6.5rem"
                    errors={props.dice.errors}
                >
                    {props.dice.choices.map((choice) => (
                        <RadioCard
                            key={choice.value}
                            name="dice"
                            value={choice.value}
                            label={choice.label}
                            checked={dice === choice.value}
                            onChange={() => setDice(choice.value)}
                        />
                    ))}
                </RadioCards>
                <Text variant="supporting">
                    D66 uses two D6s, one for tens and one for units.
                </Text>
                <CampaignRollSource {...props.source} />
            </FormSection>
            <FormSection
                boxed
                title="Related to"
                description="Optionally link this roll to a gang, model or battle in this campaign."
            >
                <CampaignRollAttribution {...props.attribution} />
                <Field
                    label={props.battle.label}
                    htmlFor={props.battle.id}
                    errors={props.battle.errors}
                >
                    <NativeSelect
                        id={props.battle.id}
                        name={props.battle.name}
                        defaultValue={props.battle.value}
                    >
                        {props.battle.options.map((option) => (
                            <option
                                key={option.value || "blank"}
                                value={option.value}
                            >
                                {option.label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
            </FormSection>
        </WorkflowPage>
    );
}
