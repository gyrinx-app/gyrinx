import { type FormEvent, useEffect, useRef, useState } from "react";
import { CommandError, postForm, type FormErrors } from "../http/command";

type Values<V> = { [K in keyof V]: string };
export type WorkflowResult =
    | { kind: "saved"; nextUrl: string }
    | { kind: "completed" }
    | { kind: "updated" }
    | { kind: "invalid"; errors: FormErrors; terminal?: boolean }
    | { kind: "conflict"; errors: FormErrors };

const REJECTED_DRAFT = "__workflow_rejected";
const REJECTED_SCOPE = "__workflow_scope";
const RECOVERY_LABELS = "__workflow_labels";
function recover(key: string, fields: string[], scope = "") {
    try {
        const stored = sessionStorage.getItem(key);
        if (!stored) return null;
        const data = new URLSearchParams(stored);
        if (!fields.every((name) => data.has(name))) return null;
        const rejected = data.get(REJECTED_DRAFT) === "1";
        if (rejected && (data.get(REJECTED_SCOPE) ?? "") !== scope) return null;
        data.delete(REJECTED_DRAFT);
        data.delete(REJECTED_SCOPE);
        const labels = new URLSearchParams(data.get(RECOVERY_LABELS) ?? "");
        data.delete(RECOVERY_LABELS);
        return { body: data, rejected, labels };
    } catch {
        return null;
    }
}
/** Let a workflow reopen the exact confirmation that owns an unresolved save. */
export function workflowRecoveryLabels(key: string) {
    const draft = recover(key, ["request_key"]);
    return draft && !draft.rejected ? draft.labels : null;
}
function clearRecovery(key: string) {
    try {
        sessionStorage.removeItem(key);
    } catch {
        // A retained command can still be retried safely.
    }
}

/** Recovery and navigation for a form whose server supports safe retries. */
export function useWorkflowForm<
    V extends Record<string, string | number>,
>(options: {
    values: V;
    errors: FormErrors;
    initialConflict?: boolean;
    commandHref: string;
    retryHref?: string;
    csrfToken: string;
    /** Recheck the owner and target on reload or before returning a fresh token. */
    refreshSession?: "reload" | (() => Promise<string>);
    recoveryKey: string;
    uncertainNotice?: string;
    optionalRecoveryFields?: ReadonlyArray<keyof V>;
    /** Only restore an editable rejected draft to this exact review. Unknown saves still own the whole workflow. */
    rejectedDraftScope?: string;
    interpret: (
        status: number,
        data: Record<string, unknown>,
    ) => WorkflowResult | null;
    onNavigate?: (url: string) => void;
    onComplete?: () => void;
    onPending?: (value: boolean) => void;
    onReload?: () => void;
}) {
    const [fields] = useState(() =>
        Object.keys(options.values).filter(
            (name) => !options.optionalRecoveryFields?.includes(name),
        ),
    );
    const [recovery, setRecovery] = useState(() =>
        recover(options.recoveryKey, fields, options.rejectedDraftScope),
    );
    const [values, setValues] = useState<Values<V>>(
        () =>
            Object.fromEntries(
                Object.entries(options.values).map(([key, value]) => [
                    key,
                    recovery?.body.has(key)
                        ? recovery.body.get(key)!
                        : String(value),
                ]),
            ) as Values<V>,
    );
    const [errors, setErrors] = useState<FormErrors>(
        recovery ? {} : options.errors,
    );
    const [conflicted, setConflicted] = useState(
        !recovery && !!options.initialConflict,
    );
    const [pending, setPending] = useState(false);
    const [needsSession, setNeedsSession] = useState(false);
    const [uncertain, setUncertain] = useState(
        !!recovery && !recovery.rejected,
    );
    const [notice, setNotice] = useState(
        recovery?.rejected
            ? "Your earlier draft was not saved. Review it before saving."
            : recovery
              ? (options.uncertainNotice ??
                "An earlier save has not been confirmed. Retry it before making another change.")
              : "",
    );
    const inFlight = useRef(false);
    const mounted = useRef(true);
    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
        };
    }, []);
    const saved = useRef(false);
    const unknownOutcome = useRef(!!recovery && !recovery.rejected);
    const submitted = useRef<URLSearchParams | null>(recovery?.body ?? null);
    const summary = useRef<HTMLDivElement>(null);
    const [failure, setFailure] = useState(recovery ? 1 : 0);
    useEffect(() => {
        // A restored rejected draft has no outstanding write to recover.
        if (recovery?.rejected) clearRecovery(options.recoveryKey);
    }, [recovery, options.recoveryKey]);
    useEffect(() => {
        const restore = (event: PageTransitionEvent) => {
            if (
                event.persisted &&
                (saved.current ||
                    recover(
                        options.recoveryKey,
                        fields,
                        options.rejectedDraftScope,
                    ))
            )
                (options.onReload ?? (() => window.location.reload()))();
        };
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [
        options.onReload,
        options.recoveryKey,
        options.rejectedDraftScope,
        fields,
    ]);
    useEffect(() => {
        if (failure) summary.current?.focus();
    }, [failure]);
    useEffect(() => {
        if (!uncertain && !pending) return;
        const warn = (event: BeforeUnloadEvent) => {
            if (unknownOutcome.current) {
                event.preventDefault();
                event.returnValue = true;
            }
        };
        window.addEventListener("beforeunload", warn);
        return () => window.removeEventListener("beforeunload", warn);
    }, [uncertain, pending]);

    const submittedLabels = useRef(recovery?.labels);
    const reloadSession =
        needsSession && options.refreshSession === "reload"
            ? () => recoverAt(location.pathname + location.search)
            : undefined;
    async function submit(body: URLSearchParams, labels?: URLSearchParams) {
        if (inFlight.current || conflicted || reloadSession) return;
        inFlight.current = true;
        options.onPending?.(true);
        unknownOutcome.current = true;
        setPending(true);
        setNotice("");
        if (!uncertain) {
            submittedLabels.current = labels;
            submitted.current = new URLSearchParams(body);
            submitted.current.delete("csrfmiddlewaretoken");
        }
        try {
            try {
                const stored = new URLSearchParams(submitted.current!);
                if (submittedLabels.current?.size)
                    stored.set(
                        RECOVERY_LABELS,
                        submittedLabels.current.toString(),
                    );
                sessionStorage.setItem(options.recoveryKey, stored.toString());
            } catch {
                throw new CommandError(
                    "Your browser could not keep this save for recovery. Allow this site to store data, then try again.",
                    "rejected",
                );
            }
            const body = new URLSearchParams(submitted.current!);
            let token = options.csrfToken;
            if (needsSession && typeof options.refreshSession === "function") {
                try {
                    token = await options.refreshSession();
                    if (!mounted.current) return;
                } catch {
                    throw new CommandError(
                        "Sign in with the same account and try again.",
                        "rejected",
                        401,
                    );
                }
            }
            body.set("csrfmiddlewaretoken", token);
            const { status, data } = await postForm(
                uncertain && options.retryHref
                    ? options.retryHref
                    : options.commandHref,
                body,
                token,
            );
            if (!mounted.current) return;
            const result = options.interpret(status, data);
            if (result && needsSession) setNeedsSession(false);
            if (
                result?.kind === "saved" ||
                result?.kind === "completed" ||
                result?.kind === "updated"
            ) {
                setErrors({});
                setRecovery(null);
                saved.current = result.kind !== "updated";
                unknownOutcome.current = false;
                clearRecovery(options.recoveryKey);
                setUncertain(false);
                if (result.kind === "completed")
                    (options.onComplete ?? (() => window.location.reload()))();
                else if (result.kind === "saved")
                    (
                        options.onNavigate ??
                        ((url) => window.location.assign(url))
                    )(result.nextUrl);
                return;
            }
            if (result?.kind === "conflict") {
                setConflicted(true);
                setErrors(result.errors);
                setUncertain(true);
                unknownOutcome.current = false;
            } else if (result?.kind === "invalid") {
                setErrors(result.errors);
                // Only a rejection covering every delivery of this command
                // can release a draft after an interrupted save.
                if (uncertain && !result.terminal) {
                    unknownOutcome.current = true;
                    setNotice(
                        "The earlier save is still unconfirmed. Retry it before making another change.",
                    );
                } else {
                    clearRecovery(options.recoveryKey);
                    if (result.terminal) setRecovery(null);
                    unknownOutcome.current = false;
                    setUncertain(false);
                }
            } else {
                throw new CommandError(
                    "The save could not be confirmed. Retry this save before making another change.",
                    "unknown",
                );
            }
        } catch (error) {
            if (!mounted.current) return;
            const problem =
                error instanceof CommandError
                    ? error
                    : new CommandError(
                          "The save could not be confirmed. Retry this save before making another change.",
                          "unknown",
                      );
            if (options.refreshSession)
                setNeedsSession(
                    problem.status === 401 || problem.status === 403,
                );
            setNotice(
                problem.outcome === "unknown"
                    ? (options.uncertainNotice ?? problem.message)
                    : problem.message,
            );
            // Rejection of this request cannot resolve an earlier uncertain write.
            unknownOutcome.current = uncertain || problem.outcome === "unknown";
            if (!unknownOutcome.current) clearRecovery(options.recoveryKey);
            setUncertain(unknownOutcome.current);
        } finally {
            inFlight.current = false;
            options.onPending?.(false);
            setPending(false);
            setFailure((n) => n + 1);
        }
    }
    function save(event: FormEvent<HTMLFormElement>, labels?: URLSearchParams) {
        event.preventDefault();
        return submit(
            new URLSearchParams(
                Array.from(
                    new FormData(event.currentTarget),
                    ([name, value]) => [name, String(value)],
                ),
            ),
            labels,
        );
    }
    function review(destination: string | (() => void)) {
        if (!conflicted || inFlight.current) return;
        try {
            sessionStorage.removeItem(options.recoveryKey);
        } catch {
            setNotice(
                "Your browser could not clear this draft. Check this site’s storage settings, then try again.",
            );
            return;
        }
        unknownOutcome.current = false;
        if (typeof destination === "function") destination();
        else
            (options.onNavigate ?? ((href) => window.location.replace(href)))(
                destination,
            );
    }
    function recoverAt(url: string, element?: HTMLFormElement) {
        if (inFlight.current) return;
        const retained =
            unknownOutcome.current && submitted.current
                ? new URLSearchParams(submitted.current)
                : element
                  ? new URLSearchParams(
                        Array.from(new FormData(element), ([name, value]) => [
                            name,
                            String(value),
                        ]),
                    )
                  : null;
        retained?.delete("csrfmiddlewaretoken");
        retained?.delete(REJECTED_DRAFT);
        if (unknownOutcome.current && submittedLabels.current?.size)
            retained?.set(RECOVERY_LABELS, submittedLabels.current.toString());
        if (retained && !unknownOutcome.current) {
            retained.set(REJECTED_DRAFT, "1");
            if (options.rejectedDraftScope)
                retained.set(REJECTED_SCOPE, options.rejectedDraftScope);
        }
        try {
            if (
                new URL(url, window.location.href).origin !==
                window.location.origin
            )
                throw new Error();
            if (retained)
                sessionStorage.setItem(
                    options.recoveryKey,
                    retained.toString(),
                );
        } catch {
            setNotice(
                "Your browser could not keep this draft for recovery. Allow this site to store data, then try again.",
            );
            setFailure((value) => value + 1);
            return;
        }
        // This navigation continues the retained task instead of abandoning it.
        unknownOutcome.current = false;
        (options.onNavigate ?? ((href) => window.location.assign(href)))(url);
    }
    return {
        recovered: !!recovery,
        recoveredSubmission: uncertain ? recovery : null,
        values,
        setValues,
        errors,
        clearFeedback() {
            if (inFlight.current || uncertain || conflicted) return;
            setErrors({});
            setNotice("");
        },
        clearFieldError(name: string) {
            if (!errors[name]?.length || pending || uncertain || conflicted)
                return;
            setErrors((current) => {
                const remaining = { ...current };
                delete remaining[name];
                return remaining;
            });
        },
        conflicted,
        pending,
        uncertain,
        needsSession,
        reloadSession,
        notice,
        save,
        submit,
        review,
        recoverAt,
        summary,
        frozen: pending || uncertain || conflicted,
        hasErrors:
            !!notice ||
            Object.values(errors).some((messages) => messages.length > 0),
    };
}
