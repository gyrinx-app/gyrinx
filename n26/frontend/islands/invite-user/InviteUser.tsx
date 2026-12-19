import { fieldErrors } from "../../http/command";
import { CommandFormPage } from "../../ui/CommandFormPage";
import {
    Alert,
    Breadcrumbs,
    Field,
    FormSection,
    Link,
    NativeSelect,
    Stack,
    Text,
    Textarea,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";

type TextField = {
    label: string;
    description: string;
    errors: string[];
    value: string;
};

export type InviteUserProps = {
    action: string;
    homeUrl: string;
    requestKey: string;
    viewer: string;
    user: string;
    onNavigate?: (url: string) => void;
    cancelUrl: string;
    csrfToken: string;
    submitLabel: string;
    errors: string[];
    username: string;
    campaign: TextField & {
        options: Array<{ value: string; label: string }>;
    };
    message: TextField;
    existing: Array<{
        value: string;
        name: string;
        href: string;
        status: string;
    }>;
    emptyTitle: string;
    emptyBody: string;
};

export function InviteUser(props: InviteUserProps) {
    const {
        action,
        cancelUrl,
        csrfToken,
        campaign,
        message,
        existing,
        username,
    } = props;
    const workflow = useWorkflowForm({
        values: {
            request_key: props.requestKey,
            user: props.user,
            campaign: campaign.value,
            message: message.value,
        },
        errors: {
            __all__: props.errors,
            campaign: campaign.errors,
            message: message.errors,
        },
        commandHref: action,
        csrfToken,
        recoveryKey: `n26:invite:${props.viewer}:${props.user}`,
        onNavigate: props.onNavigate,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (
                status === 200 &&
                data.requestKey === workflow.values.request_key &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            return null;
        },
    });
    const { values, setValues } = workflow;
    const retained =
        workflow.uncertain &&
        !campaign.options.some((option) => option.value === values.campaign);
    const savedName = existing.find(
        (item) => item.value === values.campaign,
    )?.name;
    return (
        <CommandFormPage
            workflow={workflow}
            title={`Invite ${username}`}
            lead="Select a campaign and send an invitation."
            breadcrumb={
                <Breadcrumbs
                    items={[
                        { label: "Home", href: props.homeUrl },
                        { label: username, href: cancelUrl },
                        { label: "Invite" },
                    ]}
                />
            }
            action={action}
            csrfToken={csrfToken}
            cancelUrl={cancelUrl}
            inlineFields={["campaign", "message"]}
            onReview={
                workflow.conflicted ? () => workflow.review(action) : undefined
            }
            submitLabel={
                workflow.conflicted
                    ? "Review changes"
                    : workflow.uncertain
                      ? "Retry save"
                      : props.submitLabel
            }
        >
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="user" value={values.user} />
            {campaign.options.length > 0 || retained ? (
                <FormSection boxed>
                    <Field
                        label={`${campaign.label} *`}
                        htmlFor="invite-campaign"
                        errors={workflow.errors.campaign}
                    >
                        <NativeSelect
                            name="campaign"
                            required
                            value={values.campaign}
                            onChange={(event) =>
                                setValues({
                                    ...values,
                                    campaign: event.target.value,
                                })
                            }
                        >
                            <option value="">Select a campaign</option>
                            {retained && values.campaign && (
                                <option value={values.campaign}>
                                    {savedName ?? "Previous campaign"}
                                </option>
                            )}
                            {campaign.options.map((option) => (
                                <option key={option.value} value={option.value}>
                                    {option.label}
                                </option>
                            ))}
                        </NativeSelect>
                    </Field>
                    <Field
                        label={message.label}
                        htmlFor="invite-message"
                        description={message.description}
                        descriptionPlacement="before"
                        errors={workflow.errors.message}
                    >
                        <Textarea
                            name="message"
                            rows={3}
                            value={values.message}
                            onChange={(event) =>
                                setValues({
                                    ...values,
                                    message: event.target.value,
                                })
                            }
                        />
                    </Field>
                </FormSection>
            ) : (
                <Alert tone="info" dismissible={false}>
                    <Text as="p" variant="strong">
                        {props.emptyTitle}
                    </Text>
                    <Text as="p" variant="body">
                        {props.emptyBody}
                    </Text>
                </Alert>
            )}
            {existing.length > 0 && (
                <FormSection boxed title="Already invited or playing">
                    <Stack as="ul" spacing="standard">
                        {existing.map((item) => (
                            <li key={item.href}>
                                <Link href={item.href}>{item.name}</Link>
                                <Text as="p" variant="supporting">
                                    {item.status}
                                </Text>
                            </li>
                        ))}
                    </Stack>
                </FormSection>
            )}
        </CommandFormPage>
    );
}
