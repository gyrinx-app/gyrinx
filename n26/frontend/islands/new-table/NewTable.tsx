import { fieldErrors, type FormErrors } from "../../http/command";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Field,
    FieldErrorSummary,
    FieldErrors,
    FormActions,
    FormSection,
    Input,
    RadioCard,
    RadioCards,
    UserLink,
    WorkflowPage,
    type BadgeMark,
    type WorkflowResult,
    useWorkflowForm,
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

type Choice = { value: string; label: string; description?: string };

export type NewTableProps = {
    title: string;
    lead: string;
    action: string;
    csrfToken: string;
    submitLabel: string;
    submitVariant: "primary" | "success";
    cancelUrl: string;
    cancelLabel: string;
    recoveryKey: string;
    breadcrumbs: Crumb[];
    errors: FormErrors;
    values: {
        request_key: string;
        asset_type: string;
        name: string;
        dice: string;
    };
    assetLegend: string;
    assetDescription: string;
    assetTypes: Choice[];
    nameLabel: string;
    nameMaxLength?: number;
    diceLegend: string;
    diceDescription: string;
    dice: Choice[];
};

function interpret(
    status: number,
    data: Record<string, unknown>,
): WorkflowResult | null {
    if (status === 200 && typeof data.nextUrl === "string")
        return { kind: "saved", nextUrl: data.nextUrl };
    if ((status === 422 || status === 409) && fieldErrors(data.errors))
        return { kind: "invalid", errors: data.errors };
    return null;
}

export function NewTable({
    onNavigate,
    ...props
}: NewTableProps & { onNavigate?: (url: string) => void }) {
    const form = useWorkflowForm({
        values: props.values,
        errors: props.errors,
        commandHref: props.action,
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate,
        interpret,
    });
    const {
        values,
        setValues,
        errors,
        pending,
        uncertain,
        notice,
        summary,
        hasErrors,
        save,
    } = form;

    return (
        <WorkflowPage
            method="post"
            action={props.action}
            onSubmit={save}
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
                    <ButtonLink href={props.cancelUrl} variant="ghost">
                        {props.cancelLabel}
                    </ButtonLink>
                    <Button
                        type="submit"
                        variant={props.submitVariant}
                        busy={pending}
                        disabled={pending}
                    >
                        {uncertain ? "Retry save" : props.submitLabel}
                    </Button>
                </FormActions>
            }
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={props.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            {values.asset_type === "" && (
                <input type="hidden" name="asset_type" value="" />
            )}
            {hasErrors && (
                <FieldErrorSummary ref={summary} aria-label="Save errors">
                    <FieldErrors
                        errors={[
                            ...(errors.__all__ ?? []),
                            ...(errors.request_key ?? []),
                            ...(notice ? [notice] : []),
                        ]}
                    />
                    {!notice &&
                        !errors.__all__?.length &&
                        !errors.request_key?.length && (
                            <p>Check the highlighted fields.</p>
                        )}
                </FieldErrorSummary>
            )}
            <fieldset disabled={form.frozen} className="contents">
                <FormSection boxed title="What it contains">
                    <RadioCards
                        legend={props.assetLegend}
                        description={props.assetDescription}
                        min="min(14rem, 100%)"
                        errors={errors.asset_type}
                    >
                        {props.assetTypes.map((assetType) => (
                            <RadioCard
                                key={assetType.value}
                                name="asset_type"
                                value={assetType.value}
                                label={assetType.label}
                                description={assetType.description}
                                checked={values.asset_type === assetType.value}
                                onChange={() =>
                                    setValues({
                                        ...values,
                                        asset_type: assetType.value,
                                    })
                                }
                            />
                        ))}
                    </RadioCards>
                </FormSection>
                <FormSection boxed title="Name and die">
                    <Field
                        label={`${props.nameLabel} *`}
                        htmlFor="table-name"
                        errors={errors.name}
                    >
                        <Input
                            name="name"
                            autoComplete="off"
                            maxLength={props.nameMaxLength}
                            value={values.name}
                            onChange={(event) =>
                                setValues({
                                    ...values,
                                    name: event.target.value,
                                })
                            }
                        />
                    </Field>
                    <RadioCards
                        legend={props.diceLegend}
                        description={props.diceDescription}
                        min="8rem"
                        errors={errors.dice}
                    >
                        {props.dice.map((die) => (
                            <RadioCard
                                key={die.value || "none"}
                                name="dice"
                                value={die.value}
                                label={die.label}
                                checked={values.dice === die.value}
                                onChange={() =>
                                    setValues({ ...values, dice: die.value })
                                }
                            />
                        ))}
                    </RadioCards>
                </FormSection>
            </fieldset>
        </WorkflowPage>
    );
}
