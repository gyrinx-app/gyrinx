import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    ButtonLink,
    Dialog,
    FormActions,
    showSuccessToast,
    useWorkflowForm,
} from "../../ui";
import { workflowRecoveryLabels } from "../../ui/useWorkflowForm";
import { StatusDialog, statusRecoveryKey } from "../../ui/StatusDialog";
import { RatingEditor, RenameEditor } from "./CardDialogs";
import type {
    FighterEditProps,
    RatingDialogData,
    RenameDialogData,
} from "./types";
import { ReviewedEquipment } from "./ReviewedEquipment";
import { readEditor } from "./useFighterEdit";

type Props = {
    page: FighterEditProps;
    returnFocusId?: string;
    onDismiss: () => void;
    onRefresh: (revision?: string) => void;
    onFrozen?: (frozen: boolean) => void;
};

async function refreshSession(page: FighterEditProps) {
    const next = await readEditor(page.here, new AbortController().signal);
    if (
        next.navigationKey !== page.navigationKey ||
        next.id !== page.id ||
        next.gangId !== page.gangId ||
        next.recoveryKey !== page.recoveryKey
    )
        throw new Error();
    return next.csrfToken;
}

export function ReviewedDialog(props: Props & { resumeEquipment?: boolean }) {
    if (props.resumeEquipment || props.page.equipmentDialog)
        return (
            <ReviewedEquipment
                {...props}
                refreshSession={() => refreshSession(props.page)}
            />
        );
    const { page, onDismiss, onRefresh, returnFocusId } = props;
    const { renameDialog, ratingDialog, statusDialog } = page;
    const recovery = page.recoveryKey + ":dialog:";
    if (renameDialog || ratingDialog) {
        const kind = renameDialog ? "name" : "rating";
        return (
            <DetailEditor
                {...props}
                key={kind}
                data={renameDialog ?? ratingDialog!}
                recoveryKey={recovery + kind}
            />
        );
    }
    if (!statusDialog) return null;
    // Finish any save started by the standalone form before this editor shipped.
    if (workflowRecoveryLabels(statusRecoveryKey(statusDialog)))
        return (
            <StatusDialog
                data={statusDialog}
                csrfToken={page.csrfToken}
                onDismiss={onDismiss}
                returnFocusId={returnFocusId}
            />
        );
    const recoveryKey = recovery + statusDialog.kind;
    if (statusDialog.recoveryOnly && !workflowRecoveryLabels(recoveryKey)) {
        return (
            <Dialog
                title="Ransom unavailable"
                onDismiss={onDismiss}
                returnFocusId={returnFocusId}
                onSubmit={(event) => {
                    event.preventDefault();
                    onRefresh();
                }}
            >
                <p>This model is no longer held for ransom.</p>
                <FormActions>
                    <Button type="submit">Review model</Button>
                </FormActions>
            </Dialog>
        );
    }
    return (
        <StatusDialog
            key={recoveryKey}
            data={statusDialog}
            csrfToken={page.csrfToken}
            onDismiss={onDismiss}
            returnFocusId={returnFocusId}
            sheet={{
                id: page.gangId,
                onFrozen: props.onFrozen,
                recoveryKey,
                refreshSession: () => refreshSession(page),
                signInHref: page.signInHref,
                onSaved(message) {
                    showSuccessToast(message);
                    onRefresh();
                },
                review: () => onRefresh(),
                reviewLabel: "Review model",
            }}
        />
    );
}

function DetailEditor({
    data,
    page,
    recoveryKey,
    onRefresh,
    onFrozen,
    onDismiss,
    returnFocusId,
}: Props & { data: RenameDialogData | RatingDialogData; recoveryKey: string }) {
    const field = "name" in data ? "name" : "rating";
    const key = useRef("");
    const message = useRef("");
    const revision = useRef("");
    const [action, setAction] = useState<string>(field);
    const form = useWorkflowForm({
        values: { request_key: "", review: data.review, [field]: data.value },
        optionalRecoveryFields: ["rating"],
        errors: {},
        csrfToken: page.csrfToken,
        commandHref: data.actionUrl,
        recoveryKey,
        refreshSession: () => refreshSession(page),
        interpret(status, response) {
            if (
                status === 200 &&
                response.outcome === "completed" &&
                response.requestKey === key.current &&
                typeof response.revision === "string" &&
                response.revision
            ) {
                revision.current = response.revision;
                const feedback = Array.isArray(response.messages)
                    ? response.messages.at(-1)?.text
                    : null;
                message.current = response.replay
                    ? "This change was already saved."
                    : typeof feedback === "string"
                      ? feedback
                      : "Model saved.";
                return { kind: "completed" };
            }
            if (
                !fieldErrors(response.errors) ||
                !(
                    response.errors[field]?.length ||
                    response.errors.__all__?.length
                )
            )
                return null;
            if (status === 409 && response.code === "detail_changed")
                return { kind: "conflict", errors: response.errors };
            if (status === 422)
                return { kind: "invalid", errors: response.errors };
            return null;
        },
        onComplete() {
            showSuccessToast(message.current);
            onRefresh(revision.current);
        },
    });
    useLayoutEffect(() => {
        onFrozen?.(form.frozen);
    }, [onFrozen, form.frozen]);
    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (form.pending) return;
        if (form.conflicted) {
            form.review(() => onRefresh());
            return;
        }
        if (form.uncertain) {
            key.current = form.values.request_key || key.current;
            void form.submit(new URLSearchParams());
            return;
        }
        const button = (event.nativeEvent as SubmitEvent).submitter;
        const submitted = new FormData(event.currentTarget, button);
        const body = new URLSearchParams();
        for (const [name, value] of submitted) body.set(name, String(value));
        setAction(body.get("act") || field);
        key.current = crypto.randomUUID();
        body.set("request_key", key.current);
        body.set("review", data.review);
        void form.submit(body);
    }
    const notice = form.needsSession
        ? "Sign in with the same account, then try saving again."
        : form.notice;
    const state = {
        pending: form.pending ? action : "",
        blocked: form.frozen,
        onSave: submit,
        onDismiss,
        clearError: form.clearFieldError,
        returnFocusId: returnFocusId ?? `n26-${field}-pencil-${page.id}`,
        errors: notice ? { ...form.errors, __all__: [notice] } : form.errors,
        recoveryAction: form.conflicted ? (
            <Button type="submit">Review model</Button>
        ) : form.uncertain ? (
            <Button type="submit" formNoValidate busy={form.pending}>
                Retry save
            </Button>
        ) : undefined,
        signIn: form.needsSession ? (
            <ButtonLink
                variant="ghost"
                href={page.signInHref}
                target="_blank"
                rel="noopener"
            >
                Sign in again
            </ButtonLink>
        ) : null,
    };
    const value = form.values[field];
    return "name" in data ? (
        <RenameEditor data={{ ...data, value }} {...state} />
    ) : (
        <RatingEditor data={{ ...data, value }} {...state} />
    );
}
