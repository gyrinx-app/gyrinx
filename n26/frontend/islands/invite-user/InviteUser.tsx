import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Alert,
    Button,
    ButtonLink,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    Link,
    NativeSelect,
    Stack,
    Text,
    Textarea,
} from "../../ui";

type TextField = {
    label: string;
    description: string;
    errors: string[];
    value: string;
};

export type InviteUserProps = {
    action: string;
    cancelUrl: string;
    csrfToken: string;
    submitLabel: string;
    errors: string[];
    username: string;
    campaign: TextField & {
        options: Array<{ value: string; label: string }>;
    };
    message: TextField;
    existing: Array<{ name: string; href: string; status: string }>;
    emptyTitle: string;
    emptyBody: string;
};

export function InviteUser({
    action,
    cancelUrl,
    csrfToken,
    submitLabel,
    errors,
    campaign,
    message,
    existing,
    emptyTitle,
    emptyBody,
}: InviteUserProps) {
    const [choice, setChoice] = useState(campaign.value);
    const [note, setNote] = useState(message.value);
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
        if (!submitLabel || submitting.current) {
            event.preventDefault();
            return;
        }
        submitting.current = true;
        setPending(true);
    }

    return (
        <Stack
            as="form"
            spacing="page"
            method="post"
            action={action}
            aria-busy={pending}
            data-busy="off"
            onSubmit={onSubmit}
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            {campaign.options.length > 0 ? (
                <>
                    <Field
                        label={`${campaign.label} *`}
                        htmlFor="invite-campaign"
                        errors={campaign.errors}
                    >
                        <NativeSelect
                            name="campaign"
                            required
                            value={choice}
                            onChange={(event) => setChoice(event.target.value)}
                        >
                            <option value="">Select a campaign</option>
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
                        errors={message.errors}
                    >
                        <Textarea
                            name="message"
                            rows={3}
                            value={note}
                            onChange={(event) => setNote(event.target.value)}
                        />
                    </Field>
                </>
            ) : (
                <Alert tone="info" dismissible={false}>
                    <Text as="p" variant="strong">
                        {emptyTitle}
                    </Text>
                    <Text as="p" variant="body">
                        {emptyBody}
                    </Text>
                </Alert>
            )}
            {existing.length > 0 && (
                <FormSection title="Already invited or playing">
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
            <div className="border-t border-box-border pt-6">
                <FormActions>
                    <ButtonLink href={cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    {submitLabel ? (
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            {submitLabel}
                        </Button>
                    ) : null}
                </FormActions>
            </div>
        </Stack>
    );
}
