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
type TextSection = Exclude<EditSection, "picture">;
type SubmittedText = { section: TextSection; value: string; revision: string };
type RestoredText = Partial<
    Record<TextSection, { value: string; version: number }>
>;
type Recovery = {
    label: string;
    draft?: SubmittedText;
    retry?: { url: string; body: string; key: string };
    refusal?: string;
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

function readRecovery(key: string): Recovery | null | undefined {
    let stored: string | null;
    try {
        stored = sessionStorage.getItem(key);
    } catch {
        return undefined;
    }
    try {
        const value: unknown = JSON.parse(stored ?? "null");
        if (!object(value) || typeof value.label !== "string") return null;
        if (value.retry === undefined) {
            const draft = value.draft;
            return {
                label: value.label,
                draft:
                    object(draft) &&
                    (draft.section === "notes" || draft.section === "lore") &&
                    typeof draft.value === "string" &&
                    typeof draft.revision === "string"
                        ? {
                              section: draft.section,
                              value: draft.value,
                              revision: draft.revision,
                          }
                        : undefined,
                refusal:
                    typeof value.refusal === "string"
                        ? value.refusal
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

function withoutDialogs(page: FighterEditProps): FighterEditProps {
    return {
        ...page,
        equipmentDialog: null,
        counterDialog: null,
        renameDialog: null,
        ratingDialog: null,
        statusDialog: null,
    };
}

export function useFighterEdit(initial: FighterEditProps) {
    const [page, setPage] = useState(initial);
    const [pending, setPending] = useState("");
    const [loading, setLoading] = useState("");
    const [messages, setMessages] = useState<Notice[]>([]);
    const [errors, setErrors] = useState<FormErrors>({});
    const [failed, setFailed] = useState("");
    const [refreshFailed, setRefreshFailed] = useState(false);
    const [recovery, setRecovery] = useState<Recovery | null>(
        () => readRecovery(initial.recoveryKey) ?? null,
    );
    const recoveryRef = useRef(recovery);
    const [restoredText, setRestoredText] = useState<RestoredText>(() => {
        const draft = recovery?.draft;
        return draft
            ? { [draft.section]: { value: draft.value, version: 0 } }
            : {};
    });
    const initialRevisions = { ...initial.editRevisions };
    if (recovery?.draft)
        initialRevisions[recovery.draft.section] = recovery.draft.revision;
    const revisions = useRef(initialRevisions);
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
                setPage(recoveryRef.current ? withoutDialogs(next) : next);
                setRefreshFailed(false);
                return next;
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
        setPage(withoutDialogs);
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
            if (!event.persisted || writing.current) return;
            const current = readRecovery(initial.recoveryKey);
            if (current !== undefined) {
                const previousDraft = recoveryRef.current?.draft;
                recoveryRef.current = current;
                setRecovery(current);
                const draft = current?.draft;
                if (
                    draft &&
                    (draft.section !== previousDraft?.section ||
                        draft.value !== previousDraft.value ||
                        draft.revision !== previousDraft.revision)
                ) {
                    revisions.current[draft.section] = draft.revision;
                    setRestoredText((previous) => ({
                        ...previous,
                        [draft.section]: {
                            value: draft.value,
                            version:
                                (previous[draft.section]?.version ?? 0) + 1,
                        },
                    }));
                }
            }
            restore();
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
    }, [initial.recoveryKey, readPage]);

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
        const draft =
            section === "notes" || section === "lore"
                ? {
                      section,
                      value: String(request.body.get(section) ?? ""),
                      revision: String(request.body.get("revision") ?? ""),
                  }
                : undefined;
        const retained = {
            label: request.label,
            draft,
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
                const message =
                    Object.values(data.errors).flat()[0] ??
                    "The change could not be saved.";
                if (
                    status === 409 &&
                    data.code === "choice_unavailable" &&
                    data.terminal === true &&
                    request.key &&
                    data.requestKey === request.key
                ) {
                    setRetained({ label: request.label, refusal: message });
                } else {
                    if (!retry) remember(null);
                    setErrors(data.errors);
                    setFailed(request.pending);
                }
                return { kind: "rejected", message };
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
        const held = recoveryRef.current;
        if (writing.current || held?.retry) return false;
        const saved = await readCurrent();
        if (!saved || held !== recoveryRef.current) return false;
        const draft = held?.draft;
        if (
            draft &&
            saved[draft.section]?.initialValue === draft.value &&
            typeof saved.editRevisions[draft.section] === "string"
        ) {
            revisions.current[draft.section] =
                saved.editRevisions[draft.section];
        }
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
        restoredText,
        retry,
        review,
        run,
        setMessages,
    };
}
