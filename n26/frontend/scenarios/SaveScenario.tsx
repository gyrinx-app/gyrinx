import {
    Breadcrumbs,
    Field,
    FieldErrors,
    FormSection,
    Input,
    Stack,
    Text,
    useWorkflowForm,
} from "../ui";
import { fieldErrors } from "../http/command";
import { CommandFormPage } from "../ui/CommandFormPage";

type Row = { heading: string; label: string };

export type SaveScenarioProps = {
    action: string;
    cancelUrl: string;
    csrfToken: string;
    requestKey: string;
    recoveryKey: string;
    reviewUrl: string;
    title: string;
    lead: string;
    submitLabel: string;
    errors: string[];
    name: {
        label: string;
        help: string;
        value: string;
        errors: string[];
        maxLength: number;
    };
    components: { name: string; value: string }[];
    scenario: {
        tone: "ready" | "wrong" | "missing";
        message: string;
        rows: Row[];
    };
    breadcrumbs: { label: string; href?: string }[];
};

export function SaveScenario(
    page: SaveScenarioProps & {
        onDismiss?: () => void;
        onReview?: () => void;
        onSaved?: (message: string) => void;
    },
) {
    const action = new URL(page.action, location.href);
    if (page.onSaved) action.searchParams.set("dialog", "1");
    const workflow = useWorkflowForm({
        values: { request_key: page.requestKey },
        errors: {
            ...(page.name.errors.length ? { name: page.name.errors } : {}),
            ...(page.errors.length ? { __all__: page.errors } : {}),
        },
        commandHref: action.pathname + action.search,
        recoveryKey: page.recoveryKey,
        csrfToken: page.csrfToken,
        interpret(status, data) {
            if (
                status === 200 &&
                page.onSaved &&
                typeof data.message === "string" &&
                data.requestKey === workflow.values.request_key
            ) {
                page.onSaved(data.message);
                return { kind: "updated" };
            }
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
    const posted = (name: string, fallback: string) =>
        recovered?.has(name) ? (recovered.get(name) ?? "") : fallback;
    const nameField = (
        <FormSection boxed>
            <Field
                label={page.name.label}
                htmlFor="scenario-name"
                description={page.name.help}
                descriptionPlacement="before"
                errors={workflow.errors.name ?? []}
            >
                <Input
                    name="name"
                    maxLength={page.name.maxLength}
                    required
                    defaultValue={posted("name", page.name.value)}
                />
            </Field>
        </FormSection>
    );
    return (
        <CommandFormPage
            workflow={workflow}
            onDismiss={page.onDismiss}
            onReview={
                workflow.conflicted
                    ? () => workflow.review(page.onReview ?? page.reviewUrl)
                    : undefined
            }
            inlineFields={["name"]}
            action={page.action}
            cancelUrl={page.cancelUrl}
            csrfToken={page.csrfToken}
            title={page.title}
            lead={page.lead}
            submitLabel={
                workflow.conflicted
                    ? "Review current form"
                    : workflow.uncertain
                      ? "Retry save"
                      : page.submitLabel
            }
            breadcrumb={<Breadcrumbs items={page.breadcrumbs} />}
        >
            <input
                type="hidden"
                name="request_key"
                value={workflow.values.request_key}
            />
            {page.components.map((component) => (
                <input
                    key={component.name}
                    type="hidden"
                    name={component.name}
                    value={posted(component.name, component.value)}
                />
            ))}
            <Stack spacing="page">
                {page.onDismiss && nameField}
                <FormSection boxed title="Scenario">
                    {page.scenario.rows.length > 0 ? (
                        <dl className="divide-y divide-box-border">
                            {page.scenario.rows.map((row) => (
                                <div
                                    key={row.heading}
                                    className="flex items-baseline justify-between gap-4 py-2"
                                >
                                    <Text as="dt" variant="supporting">
                                        {row.heading}
                                    </Text>
                                    <Text
                                        as="dd"
                                        variant="small"
                                        className="text-right"
                                    >
                                        <Text as="span" variant="emphasis">
                                            {row.label}
                                        </Text>
                                    </Text>
                                </div>
                            ))}
                        </dl>
                    ) : page.scenario.tone === "wrong" ? (
                        <FieldErrors errors={[page.scenario.message]} />
                    ) : (
                        <Text variant="supporting">
                            {page.scenario.message}
                        </Text>
                    )}
                </FormSection>
                {!page.onDismiss && nameField}
            </Stack>
        </CommandFormPage>
    );
}
