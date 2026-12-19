import { useEffect, useRef, useState } from "react";
import { fieldErrors, type FormErrors } from "../../http/command";
import {
    Field,
    FormSection,
    Input,
    Stack,
    Text,
    showSuccessToast,
    useWorkflowForm,
    type WorkflowResult,
} from "../../ui";
import { draftFields, reviewedDraft } from "../../ui/workflowDraft";
import { ColourPicker } from "../../ui/ColourPicker";
import { CommandActions } from "../../ui/CommandFormPage";

export type GeneralSettings = {
    tab: "general";
    action: string;
    viewer: string;
    revision: string;
    csrfToken: string;
    cancelUrl: string;
    name: string;
    nameMaxLength: number;
    gangType: string;
    budget: string;
    wealth: number;
    credits: number | null;
    colour: string;
    errors: FormErrors;
};

export function isGeneral(
    value: unknown,
    action: string,
    viewer: string,
): value is GeneralSettings {
    const page = value as Partial<GeneralSettings> | undefined;
    return (
        page?.tab === "general" &&
        page.action === action &&
        page.viewer === viewer &&
        !!page.revision &&
        !!page.csrfToken &&
        !!page.cancelUrl &&
        typeof page.name === "string" &&
        typeof page.nameMaxLength === "number" &&
        typeof page.colour === "string" &&
        typeof page.budget === "string" &&
        typeof page.wealth === "number" &&
        typeof page.gangType === "string" &&
        (page.credits === null || typeof page.credits === "number") &&
        !!page.errors
    );
}

function values(page: GeneralSettings) {
    return {
        name: page.name,
        starting_credits: page.budget,
        colour: page.colour,
    };
}
export type Draft = ReturnType<typeof values>;

export function General({
    page,
    draft,
    replace,
    onPending,
}: {
    page: GeneralSettings;
    draft?: Draft;
    replace: (page: GeneralSettings, draft?: Draft) => void;
    onPending: (saving: boolean) => void;
}) {
    const [current, setCurrent] = useState<GeneralSettings>();
    const comparison = useRef<HTMLDivElement>(null);
    const { action, viewer, csrfToken } = page;
    const form = useWorkflowForm({
        values: {
            act: "general",
            revision: page.revision,
            ...(draft ?? values(page)),
        },
        errors: page.errors,
        csrfToken,
        commandHref: action,
        recoveryKey: "gang-edit:" + viewer + ":" + action + ":general",
        onPending,
        interpret(status, data): WorkflowResult | null {
            const matches = data.previousRevision === form.values.revision;
            if (
                status === 200 &&
                matches &&
                typeof data.message === "string" &&
                isGeneral(data.form, action, viewer) &&
                data.form.revision !== form.values.revision
            ) {
                replace(data.form);
                showSuccessToast(data.message);
                return { kind: "updated" };
            }
            if (
                status === 409 &&
                matches &&
                data.code === "revision_conflict" &&
                isGeneral(data.current, action, viewer) &&
                data.current.revision !== form.values.revision &&
                fieldErrors(data.errors)
            ) {
                setCurrent(data.current);
                return { kind: "conflict", errors: data.errors };
            }
            if (status === 422 && fieldErrors(data.errors))
                return {
                    kind: "invalid",
                    errors: data.errors,
                    terminal: matches && data.terminal === true,
                };
            return null;
        },
    });
    const conflict = form.conflicted && current;
    const fields =
        form.recoveredSubmission?.labels ??
        draftFields(values(page), form.values);
    useEffect(() => {
        if (!conflict || !comparison.current) return;
        comparison.current.focus({ preventScroll: true });
        comparison.current.scrollIntoView?.({ block: "start" });
    }, [conflict]);
    const change = (key: keyof Draft, value: string) => {
        form.clearFieldError(key);
        form.setValues((old) => ({ ...old, [key]: value }));
    };
    function review(keep: boolean) {
        if (!conflict) return;
        const next = values(conflict);
        form.review(() =>
            replace(
                conflict,
                keep ? reviewedDraft(next, form.values, fields) : next,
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
            <input type="hidden" name="act" value="general" />
            <input type="hidden" name="revision" value={form.values.revision} />
            <Stack as="fieldset" disabled={form.frozen} spacing="roomy">
                <FormSection title="General" boxed>
                    <Field
                        label="Gang name *"
                        htmlFor="gang-name"
                        errors={form.errors.name}
                    >
                        <Input
                            name="name"
                            value={form.values.name}
                            autoComplete="off"
                            maxLength={page.nameMaxLength}
                            autoFocus={!!draft}
                            required
                            onChange={(e) => change("name", e.target.value)}
                        />
                    </Field>
                    <Stack spacing="tight" as="dl">
                        <dt>
                            <Text as="span" variant="small">
                                Gang type
                            </Text>
                        </dt>
                        <dd>
                            {page.gangType}
                            <Text variant="supporting">Fixed at founding.</Text>
                        </dd>
                    </Stack>
                </FormSection>
                <FormSection title="Setup" boxed>
                    <Field
                        label="Credits budget"
                        htmlFor="starting-credits"
                        description={`Leave blank for unlimited credits. A new budget must be at least the gang’s current value of ${page.wealth}¢. It must also cover past spending.`}
                        descriptionPlacement="before"
                        errors={form.errors.starting_credits}
                    >
                        <Input
                            name="starting_credits"
                            value={form.values.starting_credits}
                            // A number input turns incomplete amounts into an
                            // empty string, which would grant unlimited credits.
                            type="text"
                            inputMode="numeric"
                            placeholder="No limit"
                            rightAddon="¢"
                            onChange={(e) =>
                                change("starting_credits", e.target.value)
                            }
                        />
                    </Field>
                    {page.credits !== null && (
                        <Text variant="supporting">
                            Credits in hand · {page.credits}¢
                        </Text>
                    )}
                    <ColourPicker
                        name="colour"
                        label="Colour"
                        description="Shown beside the gang’s name."
                        value={form.values.colour}
                        onChange={(colour) => change("colour", colour)}
                        errors={form.errors.colour}
                    />
                </FormSection>
            </Stack>
            {conflict && (
                <div
                    ref={comparison}
                    role="region"
                    aria-label="Saved settings"
                    className="scroll-mt-20"
                    tabIndex={-1}
                >
                    <FormSection
                        title="Saved settings"
                        boxed
                        description="Use the saved settings or review your edits before saving."
                    >
                        <Text variant="strong">{conflict.name}</Text>
                        <Text variant="body">
                            Current gang value · {conflict.wealth}¢
                        </Text>
                        {conflict.credits !== null && (
                            <Text variant="body">
                                Credits in hand · {conflict.credits}¢
                            </Text>
                        )}
                        <Text variant="body">
                            {conflict.budget
                                ? `Credits budget · ${conflict.budget}¢`
                                : "Unlimited credits"}
                        </Text>
                        <Text variant="body">
                            {conflict.colour
                                ? `Colour · ${conflict.colour}`
                                : "No colour"}
                        </Text>
                    </FormSection>
                </div>
            )}
            <div className={conflict ? "" : "border-t border-box-border pt-6"}>
                <CommandActions
                    workflow={form}
                    inlineFields={["name", "starting_credits", "colour"]}
                    cancelUrl={page.cancelUrl}
                    onDismiss={conflict ? () => review(false) : undefined}
                    cancelLabel={conflict ? "Use saved settings" : "Cancel"}
                    onReview={conflict ? () => review(true) : undefined}
                    variant={conflict ? "primary" : "success"}
                    submitLabel={
                        conflict
                            ? "Review my edits"
                            : form.uncertain
                              ? "Retry save"
                              : "Save changes"
                    }
                />
            </div>
        </Stack>
    );
}
