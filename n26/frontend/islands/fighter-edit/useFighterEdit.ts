import { useCallback, useEffect, useRef, useState } from "react";
import {
    CommandError,
    fieldErrors,
    postForm,
    type FormErrors,
} from "../../http/command";
import { isModelCard } from "../../ui/ModelCard";
import type { EditSection, FighterEditProps, Notice } from "./types";

type Request = {
    url: string;
    label: string;
    pending: string;
    body: URLSearchParams | FormData;
    key?: string;
    section?: EditSection;
};
type Recovery = {
    label: string;
    section?: EditSection;
    retry?: { url: string; body: string; key: string };
};
type Outcome =
    | { kind: "saved"; imageUrl?: string; message: string }
    | { kind: "rejected" | "unknown"; message: string };

function object(value: unknown): value is Record<string, unknown> {
    return !!value && typeof value === "object" && !Array.isArray(value);
}

function notices(value: unknown): value is Notice[] {
    return (
        Array.isArray(value) &&
        value.every(
            (notice) =>
                object(notice) &&
                typeof notice.text === "string" &&
                ["info", "error", "success", "warning"].includes(
                    String(notice.tone),
                ),
        )
    );
}

function readRecovery(key: string): Recovery | null {
    try {
        const value: unknown = JSON.parse(
            sessionStorage.getItem(key) ?? "null",
        );
        if (!object(value) || typeof value.label !== "string") return null;
        if (value.retry === undefined) {
            const section = value.section;
            return {
                label: value.label,
                section:
                    section === "notes" || section === "lore"
                        ? section
                        : undefined,
            };
        }
        const retry = value.retry;
        if (
            !object(retry) ||
            typeof retry.url !== "string" ||
            !retry.url.startsWith("/n26/") ||
            typeof retry.body !== "string" ||
            typeof retry.key !== "string" ||
            new URLSearchParams(retry.body).get("request_key") !== retry.key
        )
            return null;
        return {
            label: value.label,
            retry: { url: retry.url, body: retry.body, key: retry.key },
        };
    } catch {
        return null;
    }
}

export function useFighterEdit(initial: FighterEditProps) {
    const [page, setPage] = useState(initial);
    const [pending, setPending] = useState("");
    const [loading, setLoading] = useState("");
    const [messages, setMessages] = useState<Notice[]>([]);
    const [errors, setErrors] = useState<FormErrors>({});
    const [failed, setFailed] = useState("");
    const [refreshFailed, setRefreshFailed] = useState(false);
    const [recovery, setRecovery] = useState<Recovery | null>(() =>
        readRecovery(initial.recoveryKey),
    );
    const recoveryRef = useRef(recovery);
    const revisions = useRef({ ...initial.editRevisions });
    const writing = useRef(false);
    const reading = useRef<AbortController | null>(null);

    function remember(value: Recovery | null) {
        try {
            if (value)
                sessionStorage.setItem(
                    initial.recoveryKey,
                    JSON.stringify(value),
                );
            else sessionStorage.removeItem(initial.recoveryKey);
        } catch {
            // Storage restrictions must not prevent in-page recovery.
        }
    }

    function setRetained(value: Recovery | null) {
        recoveryRef.current = value;
        setRecovery(value);
        remember(value);
    }

    const readPage = useCallback(
        async (href: string, busyId = href, section?: EditSection) => {
            reading.current?.abort();
            const controller = new AbortController();
            reading.current = controller;
            setLoading(busyId);
            try {
                const response = await fetch(href, {
                    credentials: "same-origin",
                    headers: { Accept: "application/json" },
                    signal: controller.signal,
                });
                if (
                    !response.ok ||
                    !response.headers
                        .get("Content-Type")
                        ?.includes("application/json")
                )
                    throw new Error();
                const payload: unknown = await response.json();
                if (
                    !object(payload) ||
                    !object(payload.page) ||
                    payload.page.id !== initial.id ||
                    !isModelCard(payload.page.card) ||
                    !object(payload.page.activity) ||
                    !object(payload.page.picture) ||
                    !object(payload.page.editRevisions) ||
                    (section &&
                        typeof payload.page.editRevisions[section] !== "string")
                )
                    throw new Error();
                if (controller.signal.aborted) return false;
                const next = payload.page as FighterEditProps;
                if (section)
                    revisions.current[section] = next.editRevisions[section];
                setPage(next);
                setRefreshFailed(false);
                return true;
            } catch {
                if (!controller.signal.aborted) setRefreshFailed(true);
                return false;
            } finally {
                if (!controller.signal.aborted) {
                    reading.current = null;
                    setLoading("");
                }
            }
        },
        [initial.id],
    );

    const readCurrent = (section?: EditSection) =>
        readPage(location.pathname + location.search, undefined, section);
    const discardDialogs = useCallback(() => {
        setPage((previous) => ({
            ...previous,
            equipmentDialog: null,
            counterDialog: null,
            renameDialog: null,
            ratingDialog: null,
            statusDialog: null,
        }));
        setErrors({});
        setFailed("");
    }, []);

    useEffect(() => {
        function warn(event: BeforeUnloadEvent) {
            if (writing.current || recoveryRef.current) {
                event.preventDefault();
                event.returnValue = "";
            }
        }
        function restore() {
            void readPage(location.pathname + location.search);
        }
        function restored(event: PageTransitionEvent) {
            if (event.persisted && !writing.current) restore();
        }
        window.addEventListener("beforeunload", warn);
        window.addEventListener("popstate", restore);
        window.addEventListener("pageshow", restored);
        return () => {
            reading.current?.abort();
            window.removeEventListener("beforeunload", warn);
            window.removeEventListener("popstate", restore);
            window.removeEventListener("pageshow", restored);
        };
    }, [readPage]);

    async function run(request: Request, retry = false): Promise<Outcome> {
        if (
            writing.current ||
            reading.current ||
            (recoveryRef.current && !retry)
        ) {
            return {
                kind: "rejected",
                message: "Check the earlier save before making another change.",
            };
        }
        const section = request.section;
        const picture = section === "picture";
        if (section) request.body.set("revision", revisions.current[section]);
        const retained = {
            label: request.label,
            section,
            retry:
                request.key && request.body instanceof URLSearchParams
                    ? {
                          url: request.url,
                          body: request.body.toString(),
                          key: request.key,
                      }
                    : undefined,
        };
        // Keep the exact key and fields even if the document unloads mid-request.
        if (!picture) remember(retained);
        writing.current = true;
        setPending(request.pending);
        setErrors({});
        setFailed("");
        try {
            const { status, data } = await postForm(
                request.url,
                request.body,
                page.csrfToken,
            );
            if (status >= 400 && fieldErrors(data.errors)) {
                if (
                    status === 409 &&
                    section &&
                    typeof data.revision === "string"
                ) {
                    revisions.current[section] = data.revision;
                    if (picture && typeof data.imageUrl === "string")
                        updatePicture(data.imageUrl);
                }
                if (!retry) remember(null);
                setErrors(data.errors);
                setFailed(request.pending);
                return {
                    kind: "rejected",
                    message:
                        Object.values(data.errors).flat()[0] ??
                        "The change could not be saved.",
                };
            }
            if (
                status !== 200 ||
                data.outcome !== "completed" ||
                (request.key && data.requestKey !== request.key) ||
                (picture && typeof data.imageUrl !== "string") ||
                (section && typeof data.revision !== "string") ||
                !notices(data.messages)
            ) {
                throw new CommandError(
                    "The save could not be confirmed.",
                    "unknown",
                );
            }
            if (section && typeof data.revision === "string")
                revisions.current[section] = data.revision;
            setRetained(null);
            setMessages(data.messages);
            return {
                kind: "saved",
                message: data.messages[0]?.text ?? "",
                imageUrl:
                    typeof data.imageUrl === "string"
                        ? data.imageUrl
                        : undefined,
            };
        } catch (error) {
            if (error instanceof CommandError && error.outcome === "rejected") {
                if (!retry) remember(null);
                setErrors({ __all__: [error.message] });
                setFailed(request.pending);
                return { kind: "rejected", message: error.message };
            }
            // The picture control retains the staged crop and offers a read check.
            if (!picture) setRetained(retained);
            return {
                kind: "unknown",
                message:
                    "The save could not be confirmed. Check the saved model before trying again.",
            };
        } finally {
            writing.current = false;
            setPending("");
        }
    }

    async function retry() {
        const held = recoveryRef.current;
        if (!held?.retry) return false;
        const { url, body, key } = held.retry;
        const outcome = await run(
            {
                url,
                body: new URLSearchParams(body),
                key,
                label: held.label,
                pending: "retry",
            },
            true,
        );
        return outcome.kind === "saved";
    }

    async function review() {
        if (writing.current || recoveryRef.current?.retry) return false;
        if (!(await readCurrent(recoveryRef.current?.section))) return false;
        setRetained(null);
        return true;
    }

    function updatePicture(imageUrl: string) {
        setPage((previous) => ({
            ...previous,
            picture: { ...previous.picture, imageUrl },
            card: {
                ...previous.card,
                stored: { ...previous.card.stored, imageHref: imageUrl },
            },
        }));
    }

    return {
        updatePicture,
        discardDialogs,
        errors,
        failed,
        loading,
        messages,
        page,
        pending,
        readCurrent,
        readPage,
        recovery,
        refreshFailed,
        retry,
        review,
        run,
        setMessages,
    };
}
