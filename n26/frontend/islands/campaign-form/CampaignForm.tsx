import { useEffect, useRef, useState } from "react";
import {
    CheckboxCard,
    Field,
    FieldErrors,
    FormSection,
    Input,
    NativeSelect,
    RadioCard,
    RadioCards,
    RichText,
    type RichTextNode,
    Stack,
    Text,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { CommandActions } from "../../ui/CommandFormPage";
import { RichTextField } from "../../ui/RichTextField";
import { fieldErrors } from "../../http/command";
import { draftFields, reviewedDraft } from "../../ui/workflowDraft";
import {
    isGeneral,
    valuesOf,
    type Draft,
    type CampaignFormProps,
} from "./settings";

export type { CampaignFormProps };

type Saved = { form: CampaignFormProps; summary: RichTextNode[] };

function CurrentSettings({ form, summary }: Saved) {
    const chosen = form.status?.options.find(
        ([value]) => value === form.status?.value,
    );
    return (
        <FormSection
            boxed
            title="Saved settings"
            description="Use the saved settings or review your edits before saving."
        >
            <Text variant="strong">{form.name.value}</Text>
            <Text variant="body">{chosen?.[1]}</Text>
            <Text variant="body">
                {form.budget.value
                    ? "Gang budget · " + form.budget.value + "¢"
                    : "No gang budget"}
            </Text>
            <Text variant="body">
                {form.startingFromPool?.checked
                    ? "Starting territories come from the pool."
                    : "Each gang rolls an additional territory."}
            </Text>
            {summary.length ? (
                <RichText content={summary} />
            ) : (
                <Text variant="body">No summary</Text>
            )}
        </FormSection>
    );
}

type Props = CampaignFormProps & {
    draft?: Draft;
    onSaved?: (form: CampaignFormProps, message: string) => void;
    onReview?: (form: CampaignFormProps, values?: Draft) => void;
    onNavigate?: (href: string) => void;
    onPending?: (pending: boolean) => void;
};

export function CampaignForm(props: Props) {
    const {
        action,
        csrfToken,
        cancelHref,
        submitLabel,
        name,
        budget,
        summary,
        status,
        startingFromPool,
        campaignType,
        viewer,
    } = props;
    const [current, setCurrent] = useState<Saved>();
    const form = useWorkflowForm({
        values: {
            ...(props.draft ?? valuesOf(props)),
            request_key: props.requestKey,
            revision: props.revision,
        },
        optionalRecoveryFields: campaignType
            ? ["status", "starting_from_pool"]
            : ["campaign_type"],
        errors: {
            __all__: props.errors,
            name: name.errors,
            budget: budget.errors,
            summary: summary.errors ?? [],
            status: status?.errors ?? [],
            starting_from_pool: startingFromPool?.errors ?? [],
            campaign_type: campaignType?.errors ?? [],
        },
        commandHref: action,
        recoveryKey: "campaign-settings:" + viewer + ":" + action,
        csrfToken,
        onNavigate: props.onNavigate,
        onPending: props.onPending,
        interpret(status, data): WorkflowResult | null {
            const matches = data.requestKey === form.values.request_key;
            if (status === 200 && matches) {
                if (
                    campaignType &&
                    typeof data.nextUrl === "string" &&
                    data.nextUrl.startsWith("/") &&
                    new URL(data.nextUrl, location.href).origin ===
                        location.origin
                )
                    return { kind: "saved", nextUrl: data.nextUrl };
                if (
                    !campaignType &&
                    props.onSaved &&
                    typeof data.message === "string" &&
                    isGeneral(data.form, action, viewer) &&
                    data.form.requestKey !== props.requestKey &&
                    data.form.requestKey !== form.values.request_key
                ) {
                    props.onSaved(data.form, data.message);
                    return { kind: "updated" };
                }
            }
            if (
                status === 409 &&
                matches &&
                data.code === "revision_conflict" &&
                !campaignType &&
                isGeneral(data.current, action, viewer) &&
                data.current.requestKey !== props.requestKey &&
                data.current.requestKey !== form.values.request_key &&
                Array.isArray(data.summary) &&
                data.current.revision !== form.values.revision &&
                fieldErrors(data.errors)
            ) {
                setCurrent({ form: data.current, summary: data.summary });
                return { kind: "conflict", errors: data.errors };
            }
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: "invalid",
                    errors: data.errors,
                    terminal:
                        status === 422 && matches && data.terminal === true,
                };
            return null;
        },
    });
    const { values, errors, setValues } = form;
    const fields =
        form.recoveredSubmission?.labels ??
        draftFields(valuesOf(props), values);
    function change(field: keyof Draft, value: string) {
        form.clearFieldError(field);
        setValues((old) => ({ ...old, [field]: value }));
    }
    const conflict = form.conflicted && current;
    const comparison = useRef<HTMLDivElement>(null);
    useEffect(() => {
        if (!conflict || !comparison.current) return;
        comparison.current.focus({ preventScroll: true });
        comparison.current.scrollIntoView?.({ block: "start" });
    }, [conflict]);
    function review(useSaved: boolean) {
        if (!conflict) return;
        form.review(() =>
            props.onReview?.(
                conflict.form,
                useSaved
                    ? valuesOf(conflict.form)
                    : reviewedDraft(valuesOf(conflict.form), values, fields),
            ),
        );
    }

    return (
        <Stack
            as="form"
            method="post"
            action={action}
            spacing="page"
            aria-busy={form.pending}
            data-busy="off"
            noValidate
            onSubmit={(event) => {
                void form.save(event, fields);
            }}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="revision" value={values.revision} />
            <Stack as="fieldset" spacing="roomy" disabled={form.frozen}>
                {campaignType && (
                    <FormSection boxed>
                        <RadioCards
                            legend={`${campaignType.label} *`}
                            min="min(24rem, 100%)"
                            description={campaignType.description}
                            errors={errors.campaign_type}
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
                                            checked={
                                                values.campaign_type === pk
                                            }
                                            onChange={() =>
                                                change("campaign_type", pk)
                                            }
                                        />
                                    );
                                },
                            )}
                        </RadioCards>
                        {!values.campaign_type && (
                            <input
                                type="hidden"
                                name="campaign_type"
                                value=""
                            />
                        )}
                    </FormSection>
                )}
                <FormSection boxed title="General">
                    <Field
                        label={`${name.label} *`}
                        errors={errors.name}
                        htmlFor="campaign-name"
                    >
                        <Input
                            name="name"
                            autoFocus={!!props.draft}
                            autoComplete="off"
                            value={values.name}
                            onChange={(event) =>
                                change("name", event.target.value)
                            }
                        />
                    </Field>
                    {status && (
                        <Field
                            label={status.label}
                            htmlFor="campaign-status"
                            description={status.description}
                            descriptionPlacement="before"
                            errors={errors.status}
                        >
                            <NativeSelect
                                name="status"
                                value={values.status}
                                onChange={(event) =>
                                    change("status", event.target.value)
                                }
                            >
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
                        errors={errors.budget}
                    >
                        <Input
                            type="number"
                            min={0}
                            inputMode="numeric"
                            name="budget"
                            rightAddon="¢"
                            placeholder="None"
                            value={values.budget}
                            onChange={(event) =>
                                change("budget", event.target.value)
                            }
                        />
                    </Field>
                </FormSection>
                {startingFromPool && (
                    <FormSection boxed title="Starting territories">
                        <CheckboxCard
                            name="starting_from_pool"
                            wrap
                            label={startingFromPool.label}
                            description={startingFromPool.description}
                            checked={!!values.starting_from_pool}
                            onCheckedChange={(value) =>
                                change("starting_from_pool", value ? "on" : "")
                            }
                            errors={
                                !!errors.starting_from_pool?.length && (
                                    <FieldErrors
                                        errors={errors.starting_from_pool}
                                    />
                                )
                            }
                        />
                        {!values.starting_from_pool && (
                            <input
                                type="hidden"
                                name="starting_from_pool"
                                value=""
                            />
                        )}
                    </FormSection>
                )}
                <FormSection boxed title="About this campaign">
                    <div inert={form.frozen}>
                        <RichTextField
                            {...summary}
                            initialValue={values.summary}
                            onChange={(value) => change("summary", value)}
                            errors={errors.summary ?? []}
                        />
                    </div>
                </FormSection>
            </Stack>
            {conflict && (
                <div
                    role="region"
                    aria-label="Saved settings"
                    className="scroll-mt-20"
                    ref={comparison}
                    tabIndex={-1}
                >
                    <CurrentSettings {...conflict} />
                </div>
            )}
            <div className={conflict ? "" : "border-t border-box-border pt-6"}>
                <CommandActions
                    onDismiss={conflict ? () => review(true) : undefined}
                    cancelLabel={conflict ? "Use saved settings" : "Cancel"}
                    workflow={form}
                    cancelUrl={cancelHref}
                    inlineFields={[
                        "name",
                        "budget",
                        "summary",
                        ...(campaignType
                            ? ["campaign_type"]
                            : ["status", "starting_from_pool"]),
                    ]}
                    onReview={conflict ? () => review(false) : undefined}
                    variant={conflict ? "primary" : "success"}
                    submitLabel={
                        conflict
                            ? "Review my edits"
                            : form.uncertain
                              ? "Retry save"
                              : submitLabel
                    }
                />
            </div>
        </Stack>
    );
}
