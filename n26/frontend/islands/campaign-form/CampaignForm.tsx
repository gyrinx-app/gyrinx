import { useEffect, useRef, useState } from "react";
import {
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
} from "../../ui";
import { RichTextField, type RichTextFieldProps } from "../../ui/RichTextField";

type FieldProps = { label: string; description: string; errors: string[] };
type TextField = FieldProps & { value: string };
type CampaignType = {
    pk: string;
    name: string;
    description: string;
    details: string[];
    checked: boolean;
};

export type CampaignFormProps = {
    action: string;
    cancelHref: string;
    submitLabel: string;
    csrfToken: string;
    errors: string[];
    name: TextField;
    budget: TextField;
    summary: RichTextFieldProps;
    status?: TextField & { options: [string, string][] };
    startingFromPool?: FieldProps & { checked: boolean };
    campaignType?: FieldProps & { options: CampaignType[] };
};

export function CampaignForm({
    action,
    cancelHref,
    submitLabel,
    csrfToken,
    errors,
    name,
    budget,
    summary,
    status,
    startingFromPool,
    campaignType,
}: CampaignFormProps) {
    const [picked, setPicked] = useState(
        campaignType?.options.find((option) => option.checked)?.pk,
    );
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
        <form
            method="post"
            action={action}
            className="space-y-8"
            aria-busy={pending}
            data-busy="off"
            onSubmit={(event) => {
                if (submitting.current) {
                    event.preventDefault();
                    return;
                }
                submitting.current = true;
                setPending(true);
            }}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            {campaignType && (
                <FormSection boxed>
                    <RadioCards
                        legend={`${campaignType.label} *`}
                        min="min(24rem, 100%)"
                        description={campaignType.description}
                        errors={campaignType.errors}
                    >
                        {campaignType.options.map(
                            ({ pk, name, description, details }) => {
                                const lines = details
                                    .filter(Boolean)
                                    .map((line, i) => (
                                        <span key={i} className="block">
                                            {line}
                                        </span>
                                    ));
                                return (
                                    <RadioCard
                                        key={pk}
                                        name="campaign_type"
                                        value={pk}
                                        label={name}
                                        description={description}
                                        details={
                                            lines.length ? lines : undefined
                                        }
                                        checked={picked === pk}
                                        onChange={() => setPicked(pk)}
                                    />
                                );
                            },
                        )}
                    </RadioCards>
                </FormSection>
            )}
            <FormSection boxed title="General">
                <Field
                    label={`${name.label} *`}
                    errors={name.errors}
                    htmlFor="campaign-name"
                >
                    <Input
                        name="name"
                        autoComplete="off"
                        defaultValue={name.value}
                    />
                </Field>
                {status && (
                    <Field
                        label={status.label}
                        htmlFor="campaign-status"
                        description={status.description}
                        descriptionPlacement="before"
                        errors={status.errors}
                    >
                        <NativeSelect name="status" defaultValue={status.value}>
                            {status.options.map(([value, label]) => (
                                <option value={value} key={value}>
                                    {label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                )}
                <Field
                    label={budget.label}
                    htmlFor="campaign-budget"
                    description={budget.description}
                    descriptionPlacement="before"
                    errors={budget.errors}
                >
                    <Input
                        type="number"
                        min={0}
                        inputMode="numeric"
                        name="budget"
                        rightAddon="¢"
                        placeholder="None"
                        defaultValue={budget.value}
                    />
                </Field>
            </FormSection>
            {startingFromPool && (
                <FormSection boxed title="Starting territories">
                    <div>
                        <label className="flex items-start gap-2 text-sm leading-5">
                            <input
                                type="checkbox"
                                name="starting_from_pool"
                                aria-describedby="starting-territories-help"
                                className="mt-0.5 size-4 shrink-0 accent-accent"
                                defaultChecked={startingFromPool.checked}
                            />
                            <span>{startingFromPool.label}</span>
                        </label>
                        <p
                            id="starting-territories-help"
                            className="text-sm text-muted"
                        >
                            {startingFromPool.description}
                        </p>
                        {startingFromPool.errors.length > 0 && (
                            <FieldErrors errors={startingFromPool.errors} />
                        )}
                    </div>
                </FormSection>
            )}
            <FormSection boxed title="About this campaign">
                <RichTextField {...summary} />
            </FormSection>
            <div className="border-t border-box-border pt-6">
                <FormActions>
                    <ButtonLink variant="ghost" href={cancelHref}>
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
            </div>
        </form>
    );
}
