import { useEffect, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import {
    Button,
    Dialog,
    FormActions,
    InlineError,
    Text,
    useWorkflowForm,
} from "../../ui";
import { localHref } from "./sheet";
import { workflowRecoveryLabels } from "../../ui/useWorkflowForm";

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
            localHref(job.href)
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
}: {
    job: Inline;
    storage: string;
    csrfToken: string;
    finish: (notice: string, baseline: string) => void;
    stop: () => number;
    cancel: () => void;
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
        errors: {},
        onComplete: () => finish(notice.current, baseline.current),
        interpret(status, data) {
            if (
                status === 200 &&
                data.requestKey === job.key &&
                typeof data.notice === "string"
            ) {
                if (job.counter) {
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
            <InlineError>
                {form.notice || Object.values(form.errors).flat()[0]}
            </InlineError>
            <FormActions>
                <Button type="submit" busy={form.pending}>
                    {form.uncertain ? "Retry save" : "Review roster"}
                </Button>
            </FormActions>
        </Dialog>
    );
}
