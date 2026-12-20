import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { selectedTerms } from "../../equipment/OwnedFields";
import { ownedDefaults } from "../../equipment/types";
import { fieldErrors } from "../../http/command";
import {
    Button,
    ButtonLink,
    showSuccessToast,
    useWorkflowForm,
} from "../../ui";
import { workflowRecoveryLabels } from "../../ui/useWorkflowForm";
import { EditDialog, EquipmentEditor } from "./CardDialogs";
import type { FighterEditProps } from "./types";
import { setReceiptKey } from "../../equipment/equipmentRead";

export function equipmentRecoveryKey(page: FighterEditProps) {
    return page.recoveryKey + ":equipment";
}

export function ReviewedEquipment({
    page,
    onFrozen,
    onRefresh,
    onDismiss,
    returnFocusId,
    refreshSession,
}: {
    page: FighterEditProps;
    onFrozen?: (frozen: boolean) => void;
    onRefresh: () => void;
    onDismiss: () => void;
    returnFocusId?: string;
    refreshSession: () => Promise<string>;
}) {
    const data = page.equipmentDialog;
    const recoveryKey = equipmentRecoveryKey(page);
    const [command] = useState(
        () =>
            workflowRecoveryLabels(recoveryKey)?.get("action") ?? data?.action,
    );
    const available = command?.startsWith("/n26/assignments/") && data?.review;
    const key = useRef("");
    const message = useRef("");
    const toStash = useRef(false);
    const removed = useRef(false);
    function finish() {
        setReceiptKey(null);
        if (removed.current) location.assign(page.gangHref);
        else onRefresh();
    }
    const form = useWorkflowForm({
        values: {
            act: "",
            assignment: "",
            model: page.id,
            request_key: "",
            recovery_key: page.recoveryKey,
            equipment_review: "",
        },
        errors: {},
        commandHref: command?.startsWith("/n26/assignments/")
            ? command
            : page.here,
        csrfToken: page.csrfToken,
        recoveryKey,
        refreshSession,
        interpret(status, response) {
            if (
                response.requestKey !== undefined &&
                response.requestKey !== key.current
            )
                return null;
            if (
                response.reviewHref !== undefined &&
                response.reviewHref !== page.gangHref
            )
                return null;
            const matches =
                !!key.current && response.requestKey === key.current;
            if (status === 200 && matches && response.outcome === "completed") {
                const feedback = Array.isArray(response.messages)
                    ? response.messages.at(-1)?.text
                    : null;
                message.current =
                    typeof feedback === "string"
                        ? feedback
                        : "Equipment updated.";
                removed.current = !!response.reviewHref;
                return { kind: "completed" };
            }
            if (
                !fieldErrors(response.errors) ||
                !Object.values(response.errors).some((list) => list.length)
            )
                return null;
            if (
                status === 409 &&
                matches &&
                response.terminal === true &&
                response.code === "target_unavailable"
            ) {
                removed.current = !!response.reviewHref;
                return { kind: "conflict", errors: response.errors };
            }
            if ((status === 422 || status === 409) && !response.terminal)
                return { kind: "invalid", errors: response.errors };
            return null;
        },
        onComplete() {
            showSuccessToast(message.current);
            finish();
        },
    });
    useLayoutEffect(() => {
        // Keep a route to the receipt even if the model goes away during the save.
        if (form.frozen) setReceiptKey(form.values.request_key || key.current);
        else if (key.current) {
            key.current = "";
            setReceiptKey(null);
        }
        onFrozen?.(form.frozen);
    }, [form.frozen, form.values.request_key, onFrozen]);

    function submit(event: FormEvent<HTMLFormElement>) {
        event.preventDefault();
        if (form.pending) return;
        if (form.conflicted) {
            form.review(finish);
            return;
        }
        if (form.uncertain) {
            key.current = form.values.request_key || key.current;
            void form.submit(new URLSearchParams());
            return;
        }
        if (!available || !data?.review || !command) {
            finish();
            return;
        }
        const button = (event.nativeEvent as SubmitEvent).submitter;
        const fields = new FormData(event.currentTarget, button);
        const body = new URLSearchParams();
        for (const name of [
            "accessories",
            "accessory",
            "weapon",
            "miniature",
            "selection",
            "to",
        ]) {
            const value = fields.get(name);
            if (typeof value === "string") body.set(name, value);
        }
        const to = body.get("to") ?? "";
        toStash.current = to === "stash";
        key.current = crypto.randomUUID();
        body.set("act", data.kind);
        body.set("model", page.id);
        body.set("assignment", data.assignment);
        body.set("request_key", key.current);
        body.set("recovery_key", page.recoveryKey);
        body.set("equipment_review", data.review);
        const labels = new URLSearchParams({
            title: data.title,
            action: command,
        });
        const values = { ...ownedDefaults(data), ...Object.fromEntries(body) };
        for (const detail of selectedTerms(data, values, to))
            if (detail) labels.append("detail", detail);
        void form.submit(body, labels);
    }
    const notice = form.needsSession
        ? "Sign in with the same account, then try saving again."
        : form.notice;
    const state = {
        onSave: submit,
        onDismiss,
        returnFocusId,
        blocked: form.frozen,
        pending: form.pending ? (toStash.current ? "stash" : "save") : "",
        errors: notice ? { ...form.errors, __all__: [notice] } : form.errors,
        clearError: form.clearFieldError,
        recoveryAction: form.conflicted ? (
            <Button type="submit">
                {removed.current ? "Review gang" : "Review model"}
            </Button>
        ) : form.uncertain ? (
            <Button type="submit" busy={form.pending}>
                Retry the same change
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
    // A retry must describe the original decision, even if the item has moved
    // and the current page offers a different decision or none at all.
    const labels = form.recoveredSubmission?.labels;
    if (labels || !available || !data)
        return (
            <EditDialog
                title={labels?.get("title") || "Equipment unavailable"}
                {...state}
                actions={<Button type="submit">Review model</Button>}
            >
                {labels ? (
                    labels
                        .getAll("detail")
                        .map((detail, index) => <p key={index}>{detail}</p>)
                ) : (
                    <p>
                        Review this model’s equipment before making another
                        change.
                    </p>
                )}
            </EditDialog>
        );
    return <EquipmentEditor data={data} {...state} />;
}
