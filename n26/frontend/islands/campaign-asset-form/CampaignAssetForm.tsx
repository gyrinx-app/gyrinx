import { useState, type ComponentProps } from "react";
import {
    Alert,
    Breadcrumbs,
    ButtonLink,
    Field,
    FieldErrors,
    FormSection,
    SplitRow,
    SectionHeading,
    Input,
    Link,
    RadioCard,
    RadioCards,
    Stack,
    Text,
    UserLink,
    useWorkflowForm,
} from "../../ui";
import { fieldErrors } from "../../http/command";
import { CommandFormPage } from "../../ui/CommandFormPage";
import { AssetSelection, type AssetSelectionProps } from "./AssetSelection";

type InputField = {
    name: string;
    id: string;
    label: string;
    help: string;
    value: string;
    errors: string[];
    number: boolean;
};

type Source = {
    catalogueHref: string;
    customHref: string;
    customLabel: string;
};

type Options = {
    name: string;
    label: string;
    errors: string[];
    hidden: boolean;
    options: {
        value: string;
        label: string;
        description: string;
        checked: boolean;
    }[];
};

export type CampaignAssetFormProps = {
    action: string;
    cancelUrl: string;
    title: string;
    lead: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    submitLabel: string;
    errors: string[];
    breadcrumbs: {
        label: string;
        href?: string;
        person?: ComponentProps<typeof UserLink> | null;
    }[];
} & (
    | {
          kind: "catalogue";
          source: Source;
          selection: AssetSelectionProps;
          selectionErrors: string[];
          income: InputField;
          empty: string;
          emptyNext: { href: string; label: string };
      }
    | {
          kind: "custom";
          source: Source | null;
          radios: Options;
          inputs: InputField[];
      }
    | { kind: "type"; radios: Options; inputs: InputField[] }
);

function AssetInput({
    name,
    id,
    label,
    help,
    value,
    errors,
    number,
}: InputField) {
    return (
        <Field
            label={label}
            htmlFor={id}
            description={help}
            descriptionPlacement="before"
            errors={errors}
        >
            <Input
                name={name}
                defaultValue={value}
                autoComplete={number ? undefined : "off"}
                type={number ? "number" : "text"}
                inputMode={number ? "numeric" : undefined}
                min={number ? 0 : undefined}
                rightAddon={number ? "¢" : undefined}
            />
        </Field>
    );
}

function AssetChoices({ name, label, errors, hidden, options }: Options) {
    const [picked, choose] = useState(
        options.find((option) => option.checked)?.value,
    );
    if (hidden)
        return (
            <>
                <input type="hidden" name={name} value={options[0].value} />
                {errors.length > 0 && <FieldErrors errors={errors} />}
            </>
        );
    return (
        <RadioCards legend={label} min="min(14rem, 100%)" errors={errors}>
            {options.map((option) => (
                <RadioCard
                    key={option.value}
                    name={name}
                    value={option.value}
                    label={option.label}
                    description={option.description}
                    checked={picked === option.value}
                    onChange={() => choose(option.value)}
                />
            ))}
        </RadioCards>
    );
}

function Catalogue(
    props: Extract<CampaignAssetFormProps, { kind: "catalogue" }>,
) {
    const [selected, setSelected] = useState(props.selection.selected);
    const customUrl = new URL(props.source.customHref, window.location.href);
    selected.forEach((value) =>
        customUrl.searchParams.append("selected", value),
    );
    const customAction = props.source.customHref && (
        <ButtonLink
            variant="primary"
            href={customUrl.pathname + customUrl.search}
        >
            {props.source.customLabel}
        </ButtonLink>
    );
    return (
        <>
            {props.selection.options.length > 0 ? (
                <>
                    <FormSection boxed>
                        <SplitRow>
                            <SectionHeading level={2}>
                                {props.selection.label}
                            </SectionHeading>
                            {customAction}
                        </SplitRow>
                        <Text id="campaign-assets-help" variant="supporting">
                            Select one or more. Each will be added unclaimed.
                        </Text>
                        <FieldErrors
                            id="campaign-assets-errors"
                            errors={props.selectionErrors}
                        />
                        <AssetSelection
                            {...props.selection}
                            onSelectionChange={setSelected}
                        />
                    </FormSection>
                    <FormSection boxed>
                        <AssetInput {...props.income} />
                    </FormSection>
                </>
            ) : (
                <Alert title="Nothing to add" dismissible={false}>
                    <Stack spacing="compact">
                        <Text variant="inherit">{props.empty}</Text>
                        {customAction || (
                            <Link href={props.emptyNext.href}>
                                {props.emptyNext.label}
                            </Link>
                        )}
                    </Stack>
                </Alert>
            )}
        </>
    );
}

export function CampaignAssetWorkflow(page: CampaignAssetFormProps) {
    const workflow = useWorkflowForm({
        values: { request_key: page.requestKey },
        errors:
            page.kind === "catalogue"
                ? {}
                : Object.fromEntries(
                      [...page.inputs, page.radios].map((field) => [
                          field.name,
                          field.errors,
                      ]),
                  ),
        commandHref: page.action,
        recoveryKey: page.recoveryKey,
        csrfToken: page.csrfToken,
        interpret(status, data) {
            if (
                status === 200 &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if (status === 409 && fieldErrors(data.errors))
                return { kind: "conflict", errors: data.errors };
            if (status === 422 && fieldErrors(data.errors))
                return { kind: "invalid", errors: data.errors };
            return null;
        },
    });
    const recovered = workflow.recoveredSubmission?.body;
    const frame = {
        workflow,
        onReview: workflow.conflicted
            ? () => workflow.review(page.action)
            : undefined,
        submitLabel: workflow.conflicted
            ? "Review current form"
            : workflow.uncertain
              ? "Retry save"
              : page.submitLabel,
        requestKey: workflow.values.request_key,
    };
    if (page.kind === "catalogue") {
        const selection = recovered
            ? {
                  ...page.selection,
                  selected: recovered.getAll("asset"),
                  options: page.selection.options.map((option) => ({
                      ...option,
                      name: recovered.get("name_" + option.value) ?? "",
                  })),
              }
            : page.selection;
        return (
            <CampaignAssetForm
                {...page}
                {...frame}
                selection={selection}
                income={{
                    ...page.income,
                    value: recovered?.get("income") ?? page.income.value,
                }}
            />
        );
    }
    const inputs = page.inputs.map((input) => ({
        ...input,
        errors: workflow.errors[input.name] ?? [],
        value: recovered?.get(input.name) ?? input.value,
    }));
    const radios = recovered
        ? {
              ...page.radios,
              options: page.radios.options.map((option) => ({
                  ...option,
                  checked: option.value === recovered.get(page.radios.name),
              })),
          }
        : page.radios;
    return (
        <CampaignAssetForm
            {...page}
            {...frame}
            inputs={inputs}
            radios={{ ...radios, errors: workflow.errors[radios.name] ?? [] }}
        />
    );
}

function CampaignAssetForm(
    props: CampaignAssetFormProps &
        Pick<ComponentProps<typeof CommandFormPage>, "workflow" | "onReview">,
) {
    const frame = {
        workflow: props.workflow,
        inlineFields:
            props.kind === "catalogue"
                ? []
                : [
                      ...props.inputs.map((field) => field.name),
                      props.radios.name,
                  ],
        onReview: props.onReview,
        action: props.action,
        cancelUrl:
            props.kind === "custom" && props.source
                ? props.source.catalogueHref
                : props.cancelUrl,
        title: props.title,
        lead: props.lead,
        csrfToken: props.csrfToken,
        submitLabel: props.submitLabel,
        breadcrumb: (
            <Breadcrumbs
                items={props.breadcrumbs
                    .filter((crumb) => crumb.person || crumb.label)
                    .map((crumb) =>
                        crumb.person
                            ? { label: <UserLink {...crumb.person} /> }
                            : { label: crumb.label, href: crumb.href },
                    )}
            />
        ),
    };
    const fields = (
        <>
            <input type="hidden" name="request_key" value={props.requestKey} />
            {props.errors.length > 0 && <FieldErrors errors={props.errors} />}
            {props.kind === "catalogue" ? (
                <Catalogue {...props} />
            ) : (
                <>
                    {props.kind === "custom" &&
                        (props.radios.hidden ? (
                            <AssetChoices {...props.radios} />
                        ) : (
                            <FormSection boxed>
                                <AssetChoices {...props.radios} />
                            </FormSection>
                        ))}
                    <FormSection
                        title={
                            props.kind === "custom"
                                ? "Details"
                                : "The asset type"
                        }
                        boxed
                    >
                        {props.inputs.map((field) => (
                            <AssetInput key={field.name} {...field} />
                        ))}
                    </FormSection>
                    {props.kind === "type" && (
                        <FormSection title="Ownership" boxed>
                            <AssetChoices {...props.radios} />
                        </FormSection>
                    )}
                </>
            )}
        </>
    );
    return <CommandFormPage {...frame}>{fields}</CommandFormPage>;
}
