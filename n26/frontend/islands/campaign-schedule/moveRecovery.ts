import type { DropIntent } from "./types";

export type RetainedMove = DropIntent & { href: string; recoveryKey: string };
export function moveRecoveryKey(scheduleHref: string) {
    return `schedule-move:${scheduleHref}`;
}
export function restoreMove(key: string): RetainedMove | null {
    try {
        const value = JSON.parse(sessionStorage.getItem(key) ?? "null");
        if (
            value &&
            typeof value.sourceId === "string" &&
            typeof value.href === "string" &&
            typeof value.recoveryKey === "string" &&
            typeof value.revision === "number" &&
            value.destination &&
            typeof value.destination === "object" &&
            !Array.isArray(value.destination) &&
            Object.values(value.destination).every(
                (item) => typeof item === "string",
            )
        ) {
            // The editor key is reused across moves of the same cycle or
            // phase. Identify this attempt by its retained form as well.
            const body = sessionStorage.getItem(value.recoveryKey);
            return {
                ...value,
                retainedRequestKey: body
                    ? new URLSearchParams(body).get("request_key")
                    : null,
            };
        }
    } catch {
        /* A malformed marker cannot resume a command. */
    }
    return null;
}
export function clearMove(key: string) {
    try {
        sessionStorage.removeItem(key);
    } catch {
        /* The command receipt still prevents duplicate writes. */
    }
}
