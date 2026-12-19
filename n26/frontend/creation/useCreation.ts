import { useRef, useState, type FormEvent } from "react";
import { fieldErrors, type FormErrors } from "../http/command";
import { useWorkflowForm, type WorkflowResult } from "../ui";

export type Quote = { price: number; available: number | null; count: number };
export type CreationProps = {
    action: string;
    commandHref: string;
    requestKey: string;
    recoveryKey: string;
    recoveryHref: string;
    csrfToken: string;
    submitLabel: string;
    cancelUrl: string;
    quote?: Quote | null;
    unavailable?: boolean;
    onNavigate?: (url: string) => void;
};

function isQuote(value: unknown): value is Quote {
    return (
        !!value &&
        typeof value === "object" &&
        "price" in value &&
        Number.isSafeInteger(value.price) &&
        "available" in value &&
        (value.available === null || Number.isSafeInteger(value.available)) &&
        "count" in value &&
        typeof value.count === "number" &&
        Number.isSafeInteger(value.count) &&
        value.count > 0
    );
}

function retainedQuote(labels: URLSearchParams) {
    try {
        const price: unknown = JSON.parse(labels.get("quote") ?? "null");
        return isQuote(price) ? price : null;
    } catch {
        return null;
    }
}

/** A creation can only be retried with the same issued key and inputs. */
export function useCreation<V extends Record<string, string>>(
    props: CreationProps,
    values: V,
    errors: FormErrors,
) {
    const [offer, setOffer] = useState({
        key: props.requestKey,
        quote: props.quote,
        unavailable: props.unavailable,
        href: props.recoveryHref,
    });
    const keyInput = useRef<HTMLInputElement>(null);
    const workflow = useWorkflowForm({
        values,
        errors,
        commandHref: props.commandHref,
        csrfToken: props.csrfToken,
        recoveryKey: props.recoveryKey,
        onNavigate: props.onNavigate,
        interpret(status, data): WorkflowResult | null {
            if (!key || data.requestKey !== key) return null;
            if (
                status === 200 &&
                data.outcome === "saved" &&
                typeof data.nextUrl === "string" &&
                data.nextUrl.startsWith("/") &&
                new URL(data.nextUrl, location.href).origin === location.origin
            )
                return { kind: "saved", nextUrl: data.nextUrl };
            if (
                !fieldErrors(data.errors) ||
                !Object.values(data.errors).some((lines) =>
                    lines.some((line) => line.trim()),
                )
            )
                return null;
            if (
                status === 422 &&
                data.outcome === "rejected" &&
                typeof data.nextKey === "string" &&
                data.nextKey.trim() &&
                data.nextKey !== key &&
                (data.quote === null || isQuote(data.quote)) &&
                typeof data.unavailable === "boolean" &&
                typeof data.recoveryHref === "string" &&
                data.recoveryHref.startsWith(props.action + "?recover=")
            ) {
                setOffer({
                    key: data.nextKey,
                    quote: data.quote,
                    unavailable: data.unavailable,
                    href: data.recoveryHref,
                });
                return { kind: "invalid", errors: data.errors, terminal: true };
            }
            if (status === 409 && data.outcome === "reload") {
                if (!workflow.uncertain) setOffer({ ...offer, key: "" });
                return { kind: "invalid", errors: data.errors };
            }
            return null;
        },
    });
    const retained = workflow.recoveredSubmission;
    const key: string = retained?.body.get("request_key") ?? offer.key;
    const quote = retained ? retainedQuote(retained.labels) : offer.quote;
    const unavailable = !!offer.unavailable && !workflow.uncertain;
    const reload = !key && !unavailable;
    function review() {
        const form = keyInput.current?.form;
        if (form)
            workflow.recoverAt(
                workflow.uncertain ? window.location.href : props.action,
                form,
            );
    }
    function bind(labels = new URLSearchParams()) {
        async function save(event: FormEvent<HTMLFormElement>) {
            event.preventDefault();
            if (unavailable) return;
            if (reload) return review();
            // A removed source no longer has an editable page. Leave a route
            // back to the retained command before dispatching the write.
            if (offer.href && !workflow.uncertain)
                history.replaceState(history.state, "", offer.href);
            if (quote) labels.set("quote", JSON.stringify(quote));
            await workflow.submit(
                new URLSearchParams({ ...workflow.values, request_key: key }),
                labels,
            );
        }
        return {
            action: props.action,
            csrfToken: props.csrfToken,
            cancelUrl: workflow.uncertain ? "" : props.cancelUrl,
            submitLabel: unavailable
                ? ""
                : reload
                  ? "Reload form"
                  : workflow.uncertain
                    ? "Retry save"
                    : props.submitLabel,
            inlineFields: Object.keys(values),
            workflow: {
                ...workflow,
                save,
                frozen: workflow.frozen || unavailable,
            },
            onReview: reload ? review : undefined,
            onRecover:
                !reload && !unavailable && workflow.notice ? review : undefined,
        };
    }
    return { workflow, keyInput, key, quote, bind, unavailable };
}
