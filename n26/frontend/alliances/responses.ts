import { fieldErrors } from "../http/command";
import type { useWorkflowForm, WorkflowResult } from "../ui";

export function decisionUrls(commandHref: string) {
    return { commandHref, retryHref: commandHref + "?recover=1" };
}

export function reloadAfterSignOut(
    form: Pick<
        ReturnType<typeof useWorkflowForm>,
        "needsSession" | "recoverAt"
    >,
) {
    return form.needsSession
        ? () => form.recoverAt(location.pathname + location.search)
        : undefined;
}

/** Only a receipt for this exact submission can release an interrupted save. */
export function decisionResult(
    status: number,
    data: Record<string, unknown>,
    requestKey: string,
    uncertain: boolean,
): WorkflowResult | null {
    if (
        status === 200 &&
        data.outcome === "saved" &&
        data.requestKey === requestKey &&
        typeof data.destination === "string" &&
        data.destination &&
        new URL(data.destination, location.href).origin === location.origin
    )
        return { kind: "saved", nextUrl: data.destination };
    if ((status === 409 || status === 422) && fieldErrors(data.errors)) {
        if (
            status === 409 &&
            (!uncertain ||
                (data.terminal === true && data.requestKey === requestKey))
        )
            return { kind: "conflict", errors: data.errors };
        return { kind: "invalid", errors: data.errors };
    }
    return null;
}
