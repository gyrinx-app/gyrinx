import { useEffect, useRef, useState } from "react";
import { fieldErrors } from "../http/command";
import {
    Button,
    ButtonLink,
    Dialog,
    FormActions,
    FieldErrorSummary,
    Text,
    useWorkflowForm,
} from "../ui";
import { workflowRecoveryLabels } from "../ui/useWorkflowForm";

export type Inline = {
    key: string;
    href: string;
    title: string;
    fields: Record<string, string>;
    counter?: string;
};

export function recoverInline(storage: string): Inline | null {
    const raw = workflowRecoveryLabels(storage)?.get("change");
    if (!raw) return null;
    try {
        const job = JSON.parse(raw);
        return typeof job?.key === "string" &&
            typeof job.title === "string" &&
            job.fields &&
            typeof job.href === "string" &&
            job.href.startsWith("/") &&
            new URL(job.href, location.href).origin === location.origin &&
            (!job.fields.card_key || job.fields.card_key === storage)
            ? job
            : null;
    } catch {
        return null;
    }
}

export function InlineSave({
    job,
    storage,
    csrfToken,
    finish,
    stop,
    cancel,
    signInHref,
    refreshSession,
}: {
    job: Inline;
    storage: string;
    csrfToken: string;
    finish: (notice: string, baseline: string) => void;
    stop: () => number;
    cancel: () => void;
    signInHref?: string;
    refreshSession?: () => Promise<string>;
}) {
    const [skipped, setSkipped] = useState(0);
    const started = useRef(false);
    const notice = useRef("");
    const baseline = useRef("");
    const form = useWorkflowForm({
        recoveryKey: storage,
        values: { request_key: job.key },
        commandHref: job.href,
        csrfToken,
        refreshSession,
        errors: {},
        onComplete: () => finish(notice.current, baseline.current),
        interpret(status, data) {
            if (
                job.fields.card_key &&
                (status === 200 || data.terminal) &&
                data.cardKey !== storage
            )
                return null;
            if (
                status === 200 &&
                data.requestKey === job.key &&
                typeof data.notice === "string"
            ) {
                if (job.fields.baseline) {
                    if (
                        !Number.isInteger(data.value) ||
                        !Number.isInteger(data.recorded)
                    )
                        return null;
                    baseline.current = String(data.value) + ":" + data.recorded;
                }
                notice.current = data.notice;
                return { kind: "completed" };
            }
            if (
                (status === 409 || status === 422) &&
                fieldErrors(data.errors)
            ) {
                return {
                    kind: "invalid",
                    errors: data.errors,
                    terminal:
                        data.terminal === true && data.requestKey === job.key,
                };
            }
            return null;
        },
    });
    useEffect(() => {
        if (started.current || form.recovered) return;
        started.current = true;
        void form.submit(
            new URLSearchParams({ ...job.fields, request_key: job.key }),
            new URLSearchParams({ change: JSON.stringify(job) }),
        );
    }, [form, job]);
    useEffect(() => {
        if (form.hasErrors || form.uncertain) {
            const count = stop();
            if (count) setSkipped(count);
        }
    }, [form.hasErrors, form.uncertain, stop]);
    if (!form.hasErrors && !form.uncertain) return null;
    const message =
        form.needsSession && signInHref
            ? form.uncertain
                ? "Sign in with the same account, then retry the save to check what changed."
                : "This change was not saved. Sign in again to review it."
            : form.notice;
    return (
        <Dialog
            title={job.title}
            onDismiss={cancel}
            pending={form.frozen}
            onSubmit={(event) => {
                event.preventDefault();
                if (form.uncertain) void form.submit(new URLSearchParams());
                else cancel();
            }}
        >
            {skipped > 0 && (
                <Text variant="small">
                    {skipped === 1
                        ? "One more counter change was"
                        : `${skipped} more counter changes were`}{" "}
                    not sent. Add them again after reviewing this change.
                </Text>
            )}
            {form.pending ? (
                <Text variant="small">Checking the save…</Text>
            ) : (
                <FieldErrorSummary
                    ref={form.summary}
                    aria-label="Save errors"
                    messages={message ? [message] : Object.values(form.errors)}
                />
            )}
            <FormActions>
                {signInHref && form.needsSession && !form.pending && (
                    <ButtonLink
                        variant="ghost"
                        href={signInHref}
                        target="_blank"
                        rel="noopener"
                    >
                        Sign in again
                    </ButtonLink>
                )}
                <Button
                    type="submit"
                    busy={form.pending}
                    disabled={form.pending}
                >
                    {form.uncertain
                        ? "Retry save"
                        : job.fields.source === "territory"
                          ? "Review territory"
                          : job.fields.card_key
                            ? "Review model"
                            : "Review roster"}
                </Button>
            </FormActions>
        </Dialog>
    );
}
