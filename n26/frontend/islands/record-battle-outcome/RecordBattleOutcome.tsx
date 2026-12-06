import { useEffect, useRef, useState, type FormEvent } from "react";
import {
    Breadcrumbs,
    Button,
    ButtonLink,
    Checkbox,
    Field,
    FieldErrors,
    FormActions,
    FormSection,
    NativeSelect,
    Stack,
    Text,
    WorkflowPage,
} from "../../ui";

type Option = { value: string; label: string };
type Choice = { name: string; label: string; errors: string[] };

export type RecordBattleOutcomeProps = {
    action: string;
    battleTitle: string;
    breadcrumbs: { label: string; href?: string }[];
    cancelUrl: string;
    csrfToken: string;
    revision: string;
    result: Choice & { id: string; value: string; options: Option[] };
    winners: Choice & { options: (Option & { checked: boolean })[] };
    errors: string[];
};

export function RecordBattleOutcome({
    action,
    battleTitle,
    breadcrumbs,
    cancelUrl,
    csrfToken,
    revision,
    result,
    winners,
    errors,
}: RecordBattleOutcomeProps) {
    const submitting = useRef(false);
    const [pending, setPending] = useState(false);

    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            if (event.persisted) {
                submitting.current = false;
                setPending(false);
            }
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, []);

    function submit(event: FormEvent<HTMLFormElement>) {
        if (submitting.current) {
            event.preventDefault();
            return;
        }
        submitting.current = true;
        setPending(true);
    }

    return (
        <WorkflowPage
            action={action}
            method="post"
            aria-busy={pending}
            onSubmit={submit}
            title="Record outcome"
            lead={`Record who won ${battleTitle}. Saving does not change credits, XP or injuries. Ask the arbitrator to change the outcome once it is recorded.`}
            breadcrumb={<Breadcrumbs items={breadcrumbs} />}
            footer={
                <FormActions>
                    <ButtonLink href={cancelUrl} variant="ghost">
                        Cancel
                    </ButtonLink>
                    <Button
                        type="submit"
                        variant="success"
                        busy={pending}
                        disabled={pending}
                    >
                        Record outcome
                    </Button>
                </FormActions>
            }
        >
            <input type="hidden" name="csrfmiddlewaretoken" value={csrfToken} />
            <input type="hidden" name="revision" value={revision} />
            {errors.length > 0 && <FieldErrors errors={errors} />}
            <FormSection title="After the game" boxed>
                <Field
                    label={`${result.label} *`}
                    htmlFor={result.id}
                    errors={result.errors}
                >
                    <NativeSelect
                        name={result.name}
                        required
                        defaultValue={result.value}
                    >
                        {result.options.map(({ value, label }) => (
                            <option key={value} value={value}>
                                {label}
                            </option>
                        ))}
                    </NativeSelect>
                </Field>
                <Stack
                    as="fieldset"
                    spacing="compact"
                    aria-invalid={winners.errors.length > 0 || undefined}
                    aria-describedby={
                        winners.errors.length > 0
                            ? "battle-winners-help battle-winners-errors"
                            : "battle-winners-help"
                    }
                >
                    <Text as="legend" variant="strong">
                        {winners.label}
                    </Text>
                    <Text id="battle-winners-help" variant="supporting">
                        Select one or more participants if the outcome is
                        “Winner or winners”. Leave clear for a draw.
                    </Text>
                    {winners.options.length > 0 ? (
                        <Stack spacing="tight">
                            {winners.options.map(
                                ({ value, label, checked }) => (
                                    <Text
                                        key={value}
                                        as="label"
                                        variant="body"
                                        className="flex min-h-11 items-center gap-3"
                                    >
                                        <Checkbox
                                            name={winners.name}
                                            value={value}
                                            defaultChecked={checked}
                                        />
                                        {label}
                                    </Text>
                                ),
                            )}
                        </Stack>
                    ) : (
                        <Text variant="supporting">
                            This battle has no participants.
                        </Text>
                    )}
                    {winners.errors.length > 0 && (
                        <FieldErrors
                            id="battle-winners-errors"
                            errors={winners.errors}
                        />
                    )}
                </Stack>
            </FormSection>
        </WorkflowPage>
    );
}
