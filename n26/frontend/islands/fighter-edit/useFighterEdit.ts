import { useCallback, useEffect, useRef, useState } from "react";
import {
    CommandError,
    fieldErrors,
    postForm,
    type FormErrors,
} from "../../http/command";
import { setReceiptKey, SignInRequired } from "../../equipment/equipmentRead";
import { isEquipDialog } from "../../equipment/validate";
import type { SavedDetail } from "../../equipment/types";
import { isModelCard } from "../../ui/ModelCard";
import type { PictureCheckResult } from "../../ui/PictureEditor";
import type {
    EditSection,
    FighterEditProps,
    Notice,
    TextConflict,
} from "./types";

type Request = {
    url: string;
    label: string;
    pending: string;
    body: URLSearchParams | FormData;
    key?: string;
    section?: EditSection;
};
type TextSection = "notes" | "lore";
type SubmittedText = { section: TextSection; value: string; revision: string };
type RestoredText = Partial<
    Record<TextSection, { value: string; version: number }>
>;
type Recovery = {
    label: string;
    draft?: SubmittedText;
    section?: "details";
    revision?: string;
    reviewHref?: string;
    receiptKey?: string;
    retry?: { url: string; body: string; key: string };
    refusal?: string;
};
type Outcome =
    | {
          kind: "saved";
          imageUrl?: string;
          reviewHref?: string;
          recordId?: string;
      }
    | { kind: "rejected" | "unknown"; message: string };

function hasActivityControls(activity: unknown, gangId: string) {
    if (
        !object(activity) ||
        activity.gangId !== gangId ||
        typeof activity.commandHref !== "string" ||
        !Array.isArray(activity.marks) ||
        !Array.isArray(activity.panels) ||
        !Array.isArray(activity.actionHistory)
    )
        return false;
    const card = activity.hireTime;
    return (
        card === null ||
        (object(card) &&
            typeof card.requestKey === "string" &&
            typeof card.revision === "string" &&
            typeof card.remaining === "number" &&
            Array.isArray(card.facts))
    );
}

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
                section: value.section === "details" ? "details" : undefined,
                revision:
                    typeof value.revision === "string"
                        ? value.revision
                        : undefined,
                reviewHref: gangReviewHref(value.reviewHref),
                receiptKey:
                    typeof value.receiptKey === "string"
                        ? value.receiptKey
                        : undefined,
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

function gangReviewHref(value: unknown) {
    return typeof value === "string" && value.startsWith("/n26/gangs/")
        ? value
        : undefined;
}

function setReceiptAddress(here: string, recovery: Recovery | null) {
    const retry = recovery?.retry;
    const key =
        recovery?.receiptKey ??
        (retry &&
        new URL(retry.url, location.href).pathname ===
            new URL(here, location.href).pathname
            ? retry.key
            : null);
    setReceiptKey(key);
}

function withoutDialogs(page: FighterEditProps): FighterEditProps {
    return {
        ...page,
        equipmentDialog: null,
        counterDialog: null,
        renameDialog: null,
        ratingDialog: null,
        statusDialog: null,
        departureDialog: null,
    };
}

function matchesDialog(page: Record<string, unknown>, target: URL) {
    if (page.equipmentDialog) {
        const equipment = page.equipmentDialog;
        return (
            isEquipDialog(equipment) &&
            !page.renameDialog &&
            !page.ratingDialog &&
            !page.statusDialog &&
            target.searchParams.get(equipment.kind) === equipment.assignment
        );
    }
    const detail = page.renameDialog || page.ratingDialog;
    const status = page.statusDialog;
    if (!detail && !status) return true;
    const dialog = detail || status;
    if (!object(dialog)) return false;
    const kind = page.renameDialog
        ? "rename"
        : page.ratingDialog
          ? "rating"
          : dialog.kind;
    if (
        kind !== "rename" &&
        kind !== "rating" &&
        kind !== "status" &&
        kind !== "ransom"
    )
        return false;
    const expected = kind === "rating" ? "1" : page.id;
    const action = detail ? dialog.actionUrl : dialog.action;
    const revision = detail ? dialog.review : dialog.revision;
    if (
        target.searchParams.get(kind) !== expected ||
        typeof action !== "string" ||
        (!(kind === "ransom" && dialog.recoveryOnly === true) &&
            !(typeof revision === "string" && revision))
    )
        return false;
    const endpoint = new URL(action, target);
    return (
        endpoint.origin === target.origin &&
        endpoint.pathname === target.pathname.replace(/edit\/$/, kind + "/") &&
        (kind !== "rename" || endpoint.searchParams.get("back") === "edit")
    );
}

export async function readEditor(
    href: string,
    signal: AbortSignal,
): Promise<FighterEditProps> {
    const target = new URL(href, location.href);
    if (target.origin !== location.origin) throw new Error();
    const response = await fetch(href, {
        credentials: "same-origin",
        headers: { Accept: "application/json" },
        redirect: "error",
        cache: "no-store",
        signal,
    });
    if (response.status === 401) throw new SignInRequired();
    if (
        !response.ok ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error();
    const payload: unknown = await response.json();
    if (!object(payload) || !object(payload.page)) throw new Error();
    const data = payload.page;
    if (
        !isModelCard(data.card) ||
        !data.id ||
        data.id !== data.card.stored.id ||
        typeof data.here !== "string" ||
        typeof data.recoveryKey !== "string" ||
        !data.recoveryKey ||
        typeof data.navigationKey !== "string" ||
        !data.navigationKey ||
        typeof data.csrfToken !== "string" ||
        !data.csrfToken ||
        typeof data.gangId !== "string" ||
        !hasActivityControls(data.activity, data.gangId) ||
        !object(data.picture) ||
        !object(data.notes) ||
        !object(data.lore) ||
        !Array.isArray(data.stats) ||
        !Array.isArray(data.tabs) ||
        !object(data.switcher) ||
        !object(data.editRevisions) ||
        !matchesDialog(data, target) ||
        (target.searchParams.has("departure") && !object(data.departureDialog))
    )
        throw new Error();
    for (const section of ["notes", "lore", "picture", "details"]) {
        if (typeof data.editRevisions[section] !== "string") throw new Error();
    }
    return data as FighterEditProps;
}

export function useFighterEdit(
    initial: FighterEditProps,
    held?: Partial<FighterEditProps["editRevisions"]>,
) {
    const [page, setPage] = useState(initial);
    const [pending, setPending] = useState("");
    const [loading, setLoading] = useState("");
    const [errors, setErrors] = useState<FormErrors>({});
    const [failed, setFailed] = useState("");
    const [conflicts, setConflicts] = useState<
        Partial<Record<TextSection, TextConflict>>
    >({});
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
    const initialRevisions = { ...initial.editRevisions, ...held };
    if (recovery?.draft)
        initialRevisions[recovery.draft.section] = recovery.draft.revision;
    const revisions = useRef(initialRevisions);
    const refreshDetails = useRef(false);
    const writing = useRef(false);
    const reading = useRef<AbortController | null>(null);

    function remember(value: Recovery | null) {
        setReceiptAddress(initial.here, value);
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

    const readSameEditor = useCallback(
        async (href: string, signal: AbortSignal) => {
            const next = await readEditor(href, signal);
            if (
                next.id !== initial.id ||
                next.recoveryKey !== initial.recoveryKey ||
                next.navigationKey !== initial.navigationKey ||
                next.gangId !== initial.gangId
            )
                throw new Error();
            return next;
        },
        [
            initial.id,
            initial.gangId,
            initial.recoveryKey,
            initial.navigationKey,
        ],
    );
    const readPage = useCallback(
        async (href: string, busyId = href, section?: EditSection) => {
            reading.current?.abort();
            const revisionSection =
                section ?? (refreshDetails.current ? "details" : undefined);
            const controller = new AbortController();
            reading.current = controller;
            setLoading(busyId);
            try {
                const next = await readSameEditor(href, controller.signal);
                if (controller.signal.aborted) return false;
                if (revisionSection) {
                    revisions.current[revisionSection] =
                        next.editRevisions[revisionSection];
                    if (revisionSection === "details")
                        refreshDetails.current = false;
                }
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
        [readSameEditor],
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
                setReceiptAddress(initial.here, current);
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
        window.addEventListener("pageshow", restored);
        return () => {
            reading.current?.abort();
            window.removeEventListener("beforeunload", warn);
            window.removeEventListener("pageshow", restored);
        };
    }, [initial.here, initial.recoveryKey, readPage]);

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
        if (!retry && request.url === page.here)
            request.body.set("recovery_key", page.recoveryKey);
        const section = request.section;
        const picture = section === "picture";
        if (section) {
            const replacing =
                section === "notes" || section === "lore"
                    ? conflicts[section]
                    : undefined;
            request.body.set(
                "revision",
                replacing?.revision ?? revisions.current[section],
            );
        }
        const draft =
            section === "notes" || section === "lore"
                ? {
                      section,
                      value: String(request.body.get(section) ?? ""),
                      revision: String(request.body.get("revision") ?? ""),
                  }
                : undefined;
        const retained: Recovery = {
            label: request.label,
            draft,
            section: section === "details" ? section : undefined,
            revision:
                section === "details" ? revisions.current.details : undefined,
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
                    request.key &&
                    data.requestKey === request.key &&
                    data.code === "activity_changed" &&
                    retry
                ) {
                    const message =
                        Object.values(data.errors).flat()[0] ??
                        "Check the current action.";
                    setRetained({
                        label: request.label,
                        refusal: message,
                        reviewHref: gangReviewHref(data.reviewHref),
                    });
                    return { kind: "rejected", message };
                }
                if (
                    status === 409 &&
                    section &&
                    typeof data.revision === "string"
                ) {
                    if (section === "details") {
                        // An absolute edit carries untouched fields as well as the draft.
                        refreshDetails.current = true;
                        await readCurrent();
                    } else if (
                        section !== "picture" &&
                        object(data.savedText) &&
                        typeof data.savedText.value === "string" &&
                        Array.isArray(data.savedText.content)
                    ) {
                        // Keep the original revision with a draft that leaves this screen.
                        // Only the explicit Replace action can use this comparison.
                        const saved: TextConflict = {
                            revision: data.revision,
                            value: data.savedText.value,
                            content: data.savedText.content,
                        };
                        setConflicts((previous) => ({
                            ...previous,
                            [section]: saved,
                        }));
                        remember(null);
                        return {
                            kind: "rejected",
                            message:
                                data.errors.__all__?.[0] ??
                                "Check the saved text.",
                        };
                    } else {
                        revisions.current[section] = data.revision;
                        if (picture && typeof data.imageUrl === "string")
                            updatePicture(data.imageUrl);
                    }
                }
                const message =
                    Object.values(data.errors).flat()[0] ??
                    "The change could not be saved.";
                if (
                    status === 409 &&
                    data.terminal === true &&
                    request.key &&
                    data.requestKey === request.key
                ) {
                    const reviewHref = gangReviewHref(data.reviewHref);
                    setRetained({
                        label: request.label,
                        refusal: message,
                        reviewHref,
                        receiptKey:
                            data.code === "target_unavailable"
                                ? request.key
                                : undefined,
                    });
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
            if (draft) clearConflict(draft.section);
            setRetained(null);
            const reviewHref = gangReviewHref(data.reviewHref);
            if (!reviewHref) {
                for (const notice of data.messages) {
                    window.dispatchEvent(
                        new CustomEvent("toast", {
                            detail: {
                                message: notice.text,
                                variant: notice.tone,
                                duration: notice.tone === "error" ? 0 : 4000,
                            },
                        }),
                    );
                }
            }
            return {
                kind: "saved",
                recordId:
                    typeof data.recordId === "string"
                        ? data.recordId
                        : undefined,
                reviewHref,
                imageUrl:
                    typeof data.imageUrl === "string"
                        ? data.imageUrl
                        : undefined,
            };
        } catch (error) {
            if (error instanceof CommandError && error.outcome === "rejected") {
                if (draft) {
                    setRetained({
                        label: request.label,
                        draft,
                        refusal: error.message,
                    });
                } else {
                    if (!retry) remember(null);
                    setErrors({ __all__: [error.message] });
                    setFailed(request.pending);
                }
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
        if (outcome.kind === "saved" && outcome.reviewHref) {
            location.assign(outcome.reviewHref);
            return false;
        }
        return outcome.kind === "saved";
    }

    async function checkVersion(section: EditSection, revision: string) {
        if (writing.current || reading.current) return null;
        writing.current = true;
        setLoading("check-edit");
        setErrors({});
        try {
            const { status, data } = await postForm(
                page.here,
                new URLSearchParams({
                    act: "check-edit",
                    recovery_key: page.recoveryKey,
                    field: section,
                    revision,
                }),
                page.csrfToken,
            );
            if (
                status === 200 &&
                typeof data.revision === "string" &&
                typeof data.unchanged === "boolean"
            ) {
                return { revision: data.revision, unchanged: data.unchanged };
            }
        } catch {
            // A failed check leaves the earlier save pending for review.
        } finally {
            writing.current = false;
            setLoading("");
        }
        return null;
    }

    async function review() {
        const held = recoveryRef.current;
        if (writing.current || held?.retry) return false;
        if (held?.reviewHref) {
            setRetained(null);
            location.assign(held.reviewHref);
            return false;
        }

        const draft = held?.draft;
        const section = draft?.section ?? held?.section;
        const expected = draft?.revision ?? held?.revision;
        const checked =
            section && expected ? await checkVersion(section, expected) : null;
        if (section && expected && !checked) {
            setErrors({
                __all__: ["Could not check the saved model. Try again."],
            });
            return false;
        }
        const saved = await readCurrent();
        if (!saved || held !== recoveryRef.current) return false;
        if (
            checked &&
            section &&
            (checked.unchanged ||
                (draft && saved[draft.section]?.initialValue === draft.value))
        ) {
            revisions.current[section] = checked.revision;
        }
        setRetained(null);
        return true;
    }

    async function checkPicture(): Promise<PictureCheckResult> {
        const checked = await checkVersion(
            "picture",
            revisions.current.picture,
        );
        if (!checked || !(await readCurrent())) {
            return {
                kind: "rejected",
                message: "Could not check the saved picture. Try again.",
            };
        }
        revisions.current.picture = checked.revision;
        return { kind: checked.unchanged ? "unchanged" : "changed" };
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

    function clearConflict(section: TextSection) {
        setConflicts((previous) => ({ ...previous, [section]: undefined }));
    }

    function takeSavedText(section: TextSection) {
        const saved = conflicts[section];
        if (!saved) return;
        revisions.current[section] = saved.revision;
        setRestoredText((previous) => ({
            ...previous,
            [section]: {
                value: saved.value,
                version: (previous[section]?.version ?? 0) + 1,
            },
        }));
        clearConflict(section);
        if (failed === section) {
            setFailed("");
            setErrors({});
        }
    }

    function clearError(name: string) {
        setErrors((previous) => {
            if (!previous[name]) return previous;
            const next = { ...previous };
            delete next[name];
            return next;
        });
    }

    return {
        conflicts,
        takeSavedText,
        clearError,
        revisions,
        updatePicture,
        checkPicture,
        discardDialogs,
        errors,
        failed,
        loading,
        page,
        pending,
        readCurrent,
        readPage,
        async refreshCard(
            signal: AbortSignal,
            dirty: boolean,
            saved?: SavedDetail,
        ) {
            const next = await readSameEditor(location.href, signal);
            if (signal.aborted) return;
            if (!dirty) revisions.current.details = next.editRevisions.details;
            // Advance only drafts based on the exact revision we changed.
            else if (saved && revisions.current.details === saved.before)
                revisions.current.details = saved.after;
            setPage(next);
        },
        recovery,
        refreshFailed,
        restoredText,
        retry,
        review,
        run,
    };
}
