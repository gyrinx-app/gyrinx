import { CommandActions, CommandFormPage } from "../../ui/CommandFormPage";
import { fieldErrors } from "../../http/command";
import {
    Breadcrumbs,
    Dialog,
    Field,
    FormSection,
    Input,
    Textarea,
    UserLink,
    useWorkflowForm,
    type BadgeMark,
    type WorkflowResult,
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
    requestKey: string;
    recoveryKey: string;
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
    | (AdditionPage & {
          kind: "counter";
          opening: NumberField;
      })
    | (AdditionPage & { kind: "label"; options: TextField });

function AdditionFields(props: CampaignAdditionProps) {
    const nameId = props.kind === "counter" ? "counter-name" : "label-name";
    return (
        <>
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
        </>
    );
}

type AdditionDialog = {
    onDismiss: () => void;
    onPending: (value: boolean) => void;
    onReview: () => void;
    onUpdated: (data: Record<string, unknown>) => boolean;
};

export function AdditionWorkflow(
    props: CampaignAdditionProps & { dialog?: AdditionDialog },
) {
    const { dialog } = props;
    const secondary = props.kind === "counter" ? "opening" : "options";
    const spec = props.kind === "counter" ? props.opening : props.options;
    const workflow = useWorkflowForm({
        values: { request_key: props.requestKey },
        errors: {
            name: props.name.errors,
            [secondary]: spec.errors,
            __all__: props.errors,
        },
        csrfToken: props.csrfToken,
        commandHref: dialog ? props.action + "?settings=1" : props.action,
        recoveryKey: props.recoveryKey,
        onPending: dialog?.onPending,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (status !== 200) return null;
            if (dialog)
                return data.requestKey === workflow.values.request_key &&
                    dialog.onUpdated(data)
                    ? { kind: "updated" }
                    : null;
            if (
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            return null;
        },
    });
    function field<T extends TextField>(name: string, original: T) {
        return {
            ...original,
            errors: workflow.errors[name] ?? [],
            value:
                workflow.recoveredSubmission?.body.get(name) ?? original.value,
        };
    }
    const fields = (
        <>
            <input
                type="hidden"
                name="request_key"
                value={workflow.values.request_key}
            />
            <AdditionFields
                {...(props.kind === "counter"
                    ? { ...props, opening: field("opening", props.opening) }
                    : { ...props, options: field("options", props.options) })}
                name={field("name", props.name)}
            />
        </>
    );
    const actions = {
        workflow,
        cancelUrl: props.cancelUrl,
        inlineFields: ["name", secondary],
        onReview: workflow.conflicted
            ? () => workflow.review(dialog?.onReview ?? props.action)
            : undefined,
        submitLabel: workflow.conflicted
            ? "Review current form"
            : workflow.uncertain
              ? "Retry save"
              : props.submitLabel,
    };
    if (dialog)
        return (
            <Dialog
                title={props.title}
                lead={props.lead}
                pending={workflow.pending}
                onSubmit={workflow.save}
                onDismiss={dialog.onDismiss}
                formProps={{
                    action: props.action,
                    method: "post",
                    noValidate: true,
                    onChange: (event) => {
                        const field = event.target;
                        if (
                            field instanceof HTMLInputElement ||
                            field instanceof HTMLTextAreaElement
                        )
                            workflow.clearFieldError(field.name);
                    },
                }}
            >
                <input
                    type="hidden"
                    name="csrfmiddlewaretoken"
                    value={props.csrfToken}
                />
                <fieldset disabled={workflow.frozen} className="min-w-0">
                    {fields}
                </fieldset>
                <CommandActions {...actions} onDismiss={dialog.onDismiss} />
            </Dialog>
        );
    return (
        <CommandFormPage
            {...actions}
            action={props.action}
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
            csrfToken={props.csrfToken}
        >
            {fields}
        </CommandFormPage>
    );
}
