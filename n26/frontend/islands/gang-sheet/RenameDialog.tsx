import { useId, useLayoutEffect, useRef } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    Dialog,
    Field,
    FormActions,
    InlineError,
    Input,
    useWorkflowForm,
} from "../../ui";
import type { RenameDialogData } from "./sheet";

export function validRename(data: unknown): data is RenameDialogData {
    return (
        !!data &&
        typeof data === "object" &&
        !Array.isArray(data) &&
        typeof (data as RenameDialogData).name === "string" &&
        typeof (data as RenameDialogData).value === "string" &&
        Array.isArray((data as RenameDialogData).errors) &&
        (data as RenameDialogData).errors.every(
            (error) => typeof error === "string",
        ) &&
        typeof (data as RenameDialogData).actionUrl === "string" &&
        (data as RenameDialogData).actionUrl.startsWith("/") &&
        typeof (data as RenameDialogData).review === "string" &&
        typeof (data as RenameDialogData).cancelUrl === "string" &&
        typeof (data as RenameDialogData).csrfToken === "string"
    );
}

export function RenameDialog({
    data,
    csrfToken,
    controls,
    onDismiss,
}: {
    data: RenameDialogData;
    csrfToken: string;
    onDismiss: () => void;
    controls: {
        recoveryKey: string;
        onSaved: (message: string) => void;
        onFrozen: (value: boolean) => void;
        review: () => void;
    };
}) {
    const id = useId();
    const message = useRef("");
    const key = useRef("");
    const submitting = useRef(false);
    const form = useWorkflowForm({
        values: {
            request_key: "",
            review: data.review,
            name: data.value,
        },
        errors: data.errors.length ? { name: data.errors } : {},
        commandHref: data.actionUrl,
        csrfToken,
        recoveryKey: controls.recoveryKey,
        interpret(status, response) {
            if (
                status === 200 &&
                response.outcome === "completed" &&
                response.requestKey === key.current &&
                typeof response.revision === "string"
            ) {
                const feedback = Array.isArray(response.messages)
                    ? response.messages.at(-1)
                    : null;
                const text =
                    feedback &&
                    typeof feedback === "object" &&
                    typeof (feedback as { text?: unknown }).text === "string"
                        ? (feedback as { text: string }).text
                        : "";
                message.current = response.replay
                    ? "This change was already saved."
                    : text;
                return { kind: "completed" };
            }
            if (!fieldErrors(response.errors)) return null;
            if (status === 409 && response.code === "detail_changed")
                return { kind: "conflict", errors: response.errors };
            if (status === 422)
                return { kind: "invalid", errors: response.errors };
            return null;
        },
        onComplete: () => controls.onSaved(message.current),
    });
    const { onFrozen } = controls;
    if (!key.current && form.values.request_key)
        key.current = form.values.request_key;
    useLayoutEffect(() => {
        onFrozen(form.frozen);
    }, [onFrozen, form.frozen]);
    const error =
        form.notice || form.errors.__all__?.[0] || form.errors.form?.[0];
    return (
        <Dialog
            title={`Rename ${data.name}`}
            pending={form.frozen}
            onDismiss={onDismiss}
            formProps={{
                method: "post",
                action: data.actionUrl,
                noValidate: true,
            }}
            onSubmit={(event) => {
                event.preventDefault();
                if (submitting.current || form.pending) return;
                if (form.conflicted) {
                    form.review(controls.review);
                    return;
                }
                submitting.current = true;
                if (form.uncertain) {
                    key.current = form.values.request_key || key.current;
                    void form.submit(new URLSearchParams()).finally(() => {
                        submitting.current = false;
                    });
                    return;
                }
                const body = new URLSearchParams();
                body.set("name", form.values.name);
                body.set("review", data.review);
                key.current = crypto.randomUUID();
                body.set("request_key", key.current);
                void form
                    .submit(
                        body,
                        new URLSearchParams({ rename: JSON.stringify(data) }),
                    )
                    .finally(() => {
                        submitting.current = false;
                    });
            }}
        >
            {error && <InlineError>{error}</InlineError>}
            <Field
                label="Name"
                htmlFor={id}
                errors={form.errors.name ?? data.errors}
            >
                <Input
                    id={id}
                    name="name"
                    required
                    maxLength={200}
                    autoComplete="off"
                    autoFocus
                    value={form.values.name}
                    onChange={(event) => {
                        form.clearFieldError("name");
                        form.setValues((previous) => ({
                            ...previous,
                            name: event.target.value,
                        }));
                    }}
                    disabled={form.frozen}
                />
            </Field>
            <FormActions
                issueCount={form.errors.name?.length ? 1 : 0}
                issueRef={form.summary}
            >
                <Button
                    variant="ghost"
                    onClick={onDismiss}
                    disabled={form.frozen}
                >
                    Cancel
                </Button>
                {form.conflicted ? (
                    <Button type="submit">Review roster</Button>
                ) : form.uncertain ? (
                    <Button type="submit" formNoValidate busy={form.pending}>
                        Retry save
                    </Button>
                ) : (
                    <Button
                        type="submit"
                        variant="success"
                        busy={form.pending}
                        disabled={form.frozen}
                    >
                        Rename
                    </Button>
                )}
            </FormActions>
        </Dialog>
    );
}
