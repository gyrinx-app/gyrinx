import {
    useCallback,
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import { useChoicePicker } from "../../choices/useChoicePicker";
import { SignInRequired } from "../../http/command";
import { showSuccessToast } from "../../ui";
import { workflowRecoveryLabels } from "../../ui/useWorkflowForm";
import { validRename } from "./RenameDialog";
import {
    stashActions,
    stashTarget,
    validStash,
    type StashConfirmation,
} from "./stash";
import { statusRecoveryKey } from "../../ui/StatusDialog";
import {
    foundingDecision,
    localDecision,
    type Action,
    type Decision,
} from "./Decision";
import {
    object,
    isSheetForSameGangAndViewer,
    localHref,
    type Confirmation,
    type RenameDialogData,
    type Sheet,
} from "./sheet";

import {
    detailId,
    detailTarget,
    validateDetail,
    type DetailPanel,
} from "./detailPanel";

type Panel =
    | DetailPanel
    | { kind: "cards"; groupId?: string }
    | { kind: "stash"; data: StashConfirmation; csrfToken: string }
    | { kind: "rename"; data: RenameDialogData; csrfToken: string }
    | { kind: "status"; confirmation: Confirmation; standalone?: boolean }
    | { kind: "action"; decision: Decision }
    | {
          kind: "changed";
          message: string;
          unreadable?: boolean;
          equipment?: boolean;
      }
    | { kind: "failed"; saved: boolean };

export type Actions = {
    pending: string;
    openDetail: (
        event: MouseEvent<HTMLAnchorElement>,
        kind: "counter" | "label",
    ) => void;
    beginInline: () => boolean;
    decide: (action: Action | "cards", groupId?: string) => void;
    openStatus: (event: MouseEvent<HTMLAnchorElement>) => void;
    openStash: (
        event: MouseEvent<HTMLAnchorElement>,
        trigger: HTMLButtonElement,
    ) => void;
    dismissBudget: (signature: string) => void;
    review: () => void;
};

function validStatus(data: unknown): data is Confirmation["data"] {
    const options = (value: unknown) =>
        Array.isArray(value) &&
        value.every(
            (item) =>
                typeof item?.value === "string" &&
                typeof item.label === "string",
        );
    return (
        object(data) &&
        typeof data.action === "string" &&
        data.action.startsWith("/") &&
        localHref(data.action) &&
        typeof data.title === "string" &&
        typeof data.lead === "string" &&
        typeof data.revision === "string" &&
        !!data.revision &&
        (data.kind === "status"
            ? options(data.statuses) &&
              typeof data.current === "string" &&
              (data.kitDefault === null ||
                  data.kitDefault === "stash" ||
                  data.kitDefault === "lost")
            : data.kind === "ransom" &&
              Array.isArray(data.amounts) &&
              data.amounts.every(Number.isInteger) &&
              options(data.payees))
    );
}

function recover(key: string, sheet: Sheet): Panel | null {
    if (!sheet.commands) return null;
    const labels = workflowRecoveryLabels(key);
    if (!labels) return null;
    try {
        if (labels.has("cards") && sheet.layout?.href) return { kind: "cards" };
        const stash: unknown = JSON.parse(labels.get("stash") ?? "null");
        if (validStash(stash))
            return { kind: "stash", data: stash, csrfToken: sheet.csrfToken };
        const rename: unknown = JSON.parse(labels.get("rename") ?? "null");
        if (validRename(rename))
            return {
                kind: "rename",
                data: rename,
                csrfToken: sheet.csrfToken,
            };
        const data: unknown = JSON.parse(labels.get("status") ?? "null");
        if (validStatus(data))
            return {
                kind: "status",
                confirmation: {
                    data,
                    csrfToken: sheet.csrfToken,
                    cancelUrl: sheet.href,
                },
            };
        const decision = JSON.parse(labels.get("decision") ?? "null");
        if (
            decision &&
            ["clean", "budget", "founding"].includes(decision.kind) &&
            Array.isArray(decision.rows) &&
            decision.rows.every((line: unknown) => typeof line === "string") &&
            typeof decision.title === "string" &&
            typeof decision.lead === "string" &&
            typeof decision.confirm === "string" &&
            object(decision.fields)
        )
            return { kind: "action", decision };
    } catch {
        // Keep a damaged draft out of new submissions.
    }
    return {
        kind: "changed",
        unreadable: true,
        message:
            "The saved confirmation could not be read. Clear it to review the roster, then check the gang’s history before making another change.",
    };
}

function earlierEquipment(sheet: Sheet): Panel | null {
    // Older versions saved directly on the sheet through the Equip controller.
    // Equip still owns these requests, including sales with no item left to find.
    if (
        !sheet.commands ||
        !workflowRecoveryLabels(`equip-stash:${sheet.viewer}:${sheet.gangId}`)
    )
        return null;
    return {
        kind: "changed",
        equipment: true,
        message:
            "An earlier equipment change may already have been saved. Check it in Equip before changing the stash.",
    };
}

export function plainClick(event: MouseEvent<HTMLAnchorElement>) {
    return (
        !event.defaultPrevented &&
        event.button === 0 &&
        !event.ctrlKey &&
        !event.metaKey &&
        !event.altKey &&
        !event.shiftKey
    );
}

export async function read(href: string, signal: AbortSignal) {
    const response = await fetch(href, {
        credentials: "same-origin",
        redirect: "error",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal,
    });
    if (response.status === 401) throw new SignInRequired();
    if (!response.ok) throw new Error("Read failed");
    return (await response.json()) as unknown;
}

async function readRoster(initial: Sheet, signal: AbortSignal) {
    const data = await read(initial.readHref, signal);
    if (!isSheetForSameGangAndViewer(data, initial))
        throw new Error("Unavailable roster");
    return data;
}

function closeUrl(section?: string) {
    const url = new URL(location.href);
    if (!url.hash && section && section !== "roster") url.hash = section;
    for (const key of [
        "rename",
        "status",
        "ransom",
        "sheet",
        "group",
        "counter",
        "label",
        ...stashActions,
    ])
        url.searchParams.delete(key);
    return url;
}

function actionAt(url: URL) {
    const key = url.searchParams.get("sheet");
    if (
        key === "cards" ||
        key === "budget" ||
        key === "clean" ||
        key === "founding"
    )
        return key;
    return null;
}

function tabFromSheetUrl(url: URL, sheet: Sheet) {
    if (stashTarget(url)) return "stash";
    const action = actionAt(url);
    if (action === "clean" || action === "founding") return "actions";
    if (detailTarget(sheet, url)) return "campaign";
    return tabFromCardAnchor(url.hash) ?? (url.hash.slice(1) || "roster");
}

type SheetTab =
    "roster" | "info" | "stash" | "actions" | "campaign" | "alliance";

function tabFromCardAnchor(anchor: string): SheetTab | null {
    switch (anchor) {
        case "#roster-alliance":
            return "alliance";
        case "#post-cycle":
        case "#n26-campaign-state":
            return "campaign";
        case "#roster-stash":
            return "stash";
        case "#roster-activities":
            return "actions";
        case "#gang-details":
            return "info";
        default:
            return null;
    }
}

export function useSheet(initial: Sheet, onReload?: () => void) {
    const [sheet, setSheet] = useState(initial);
    const [section, setSection] = useState(() =>
        tabFromSheetUrl(new URL(location.href), initial),
    );
    const recoveryKey = `n26:gang-sheet:${initial.viewer}:${initial.gangId}`;
    const [panel, setPanel] = useState<Panel | null>(() => {
        if (workflowRecoveryLabels(recoveryKey + ":details")) return null;
        const interrupted = recover(recoveryKey, initial);
        if (interrupted) return interrupted;
        if (stashTarget(new URL(location.href))) {
            const earlier = earlierEquipment(initial);
            if (earlier) return earlier;
        }
        if (initial.commands && validStash(initial.stashConfirmation))
            return {
                kind: "stash",
                data: initial.stashConfirmation,
                csrfToken: initial.csrfToken,
            };
        if (initial.commands && validRename(initial.renameDialog))
            return {
                kind: "rename",
                data: initial.renameDialog,
                csrfToken: initial.renameDialog.csrfToken || initial.csrfToken,
            };
        const confirmation = initial.confirmation;
        if (!confirmation) return null;
        // A pre-migration submission or Fighter Edit can still own this confirmation.
        const legacy = !!workflowRecoveryLabels(
            statusRecoveryKey(confirmation.data),
        );
        if (confirmation.data.recoveryOnly && !legacy) return null;
        return {
            kind: "status",
            confirmation,
            standalone: legacy || confirmation.cancelUrl !== initial.href,
        };
    });
    const [pending, setPending] = useState("");
    const [refreshing, setRefreshing] = useState(false);
    const request = useRef<AbortController | null>(null);
    const frozen = useRef(false);
    const cardBack = useRef<(() => void) | null>(null);
    const onCardBack = useCallback((handler: (() => void) | null) => {
        cardBack.current = handler;
    }, []);
    const trigger = useRef<HTMLElement | null>(null);
    const active = useRef(location.href);
    const restore = useRef<{
        id: string;
        top: number | null;
        stashIndex: number;
    } | null>(null);
    const opening = useRef(!!panel);

    const onFrozen = useCallback((value: boolean) => {
        frozen.current = value;
    }, []);
    function cancelRead() {
        request.current?.abort();
        request.current = null;
        setPending("");
    }
    function selectSection(id: string) {
        if (frozen.current || id === section) return;
        cancelRead();
        trigger.current = null;
        const url = closeUrl();
        url.hash = id === "roster" ? "" : id;
        history.pushState(history.state, "", url);
        active.current = location.href;
        setSection(id);
    }
    function close() {
        cancelRead();
        frozen.current = false;
        history.replaceState(history.state, "", closeUrl(section));
        active.current = location.href;
        setPanel(null);
    }
    function dismiss() {
        if (!frozen.current && !(panel?.kind === "changed" && panel.unreadable))
            close();
    }
    useLayoutEffect(() => {
        const target = restore.current;
        if (!target) return;
        restore.current = null;
        const card = document.getElementById(target.id);
        const menuButtons =
            target.id === "roster-stash"
                ? card?.querySelectorAll<HTMLButtonElement>(
                      'button[aria-haspopup="menu"]',
                  )
                : null;
        const element = trigger.current?.isConnected
            ? trigger.current
            : (menuButtons?.[
                  Math.min(target.stashIndex, menuButtons.length - 1)
              ] ??
              card?.querySelector<HTMLAnchorElement>(
                  'a[href*="?status="],a[href*="?ransom="]',
              ) ??
              card ??
              document.getElementById("roster-controls"));
        trigger.current = null;
        if (!element) return;
        if (target.top !== null) {
            window.scrollBy({
                top: element.getBoundingClientRect().top - target.top,
                behavior: "instant",
            });
        }
        element.focus({ preventScroll: true });
    }, [sheet]);

    const choices = useChoicePicker({
        source: sheet.commands
            ? {
                  scope: sheet.viewer + ":" + sheet.gangId,
                  gangHref: sheet.href,
                  href: sheet.href,
                  signInHref: sheet.signInHref,
                  title: sheet.name,
              }
            : null,
        blocked: () => !!(frozen.current || request.current || panel),
        async refresh(signal) {
            const data = await readRoster(initial, signal);
            if (signal.aborted) return;
            active.current = location.href;
            setSheet(data);
        },
    });
    const pickerHistory = useEffectEvent(() => choices.handleHistory());

    const refresh = useCallback(
        async (saved: boolean) => {
            if (request.current) request.current.abort();
            if (panel?.kind === "changed" && panel.unreadable) {
                try {
                    sessionStorage.removeItem(recoveryKey);
                } catch {
                    setPanel({
                        ...panel,
                        message:
                            "Unable to clear the confirmation. Check your browser’s storage settings and try again.",
                    });
                    return;
                }
            }
            const activeRead = new AbortController();
            request.current = activeRead;
            setRefreshing(true);
            setPending("refresh");
            setPanel(null);
            frozen.current = true;
            const url = new URL(location.href);
            const model =
                url.searchParams.get("status") ||
                url.searchParams.get("ransom");
            const current = trigger.current;
            const id = stashTarget(url)
                ? "roster-stash"
                : model && !current?.closest("#roster-activities")
                  ? `model-${model}`
                  : current?.closest("#n26-campaign-state")
                    ? "n26-campaign-state"
                    : current?.closest("#roster-activities") ||
                        actionAt(url) === "clean" ||
                        actionAt(url) === "founding"
                      ? "roster-activities"
                      : current?.closest("[role=region]")?.id ||
                        "roster-controls";
            const target = {
                id,
                stashIndex:
                    current && id === "roster-stash"
                        ? Array.from(
                              document.querySelectorAll<HTMLElement>(
                                  '#roster-stash button[aria-haspopup="menu"]',
                              ),
                          ).indexOf(current)
                        : -1,
                top: current?.isConnected
                    ? current.getBoundingClientRect().top
                    : null,
            };
            try {
                const data = await readRoster(initial, activeRead.signal);
                if (activeRead.signal.aborted) return;
                history.replaceState(history.state, "", closeUrl(section));
                active.current = location.href;
                restore.current = target;
                setSheet(data);
                frozen.current = false;
            } catch {
                if (!activeRead.signal.aborted)
                    setPanel({ kind: "failed", saved });
            } finally {
                if (request.current === activeRead) {
                    request.current = null;
                    setRefreshing(false);
                    setPending("");
                }
            }
        },
        [initial, panel, recoveryKey, section],
    );

    const open = useCallback(
        async (url: URL, push: boolean) => {
            if (!sheet.commands || frozen.current) return;
            request.current?.abort();
            const work = new AbortController();
            request.current = work;
            const kind = actionAt(url);
            const stash = stashTarget(url);
            const earlier = stash && earlierEquipment(sheet);
            const href = url.pathname + url.search;
            const rename = url.searchParams.get("rename");
            const detail =
                !kind &&
                !rename &&
                !url.searchParams.has("status") &&
                !url.searchParams.has("ransom")
                    ? detailTarget(sheet, url)
                    : null;
            setPanel(null);
            setPending(kind || detail?.href || href);
            try {
                let next: Panel;
                if (kind === "cards") {
                    if (!sheet.layout?.href) return;
                    next = {
                        kind,
                        groupId: url.searchParams.get("group") ?? undefined,
                    };
                } else if (kind) {
                    const decision =
                        kind === "founding"
                            ? foundingDecision(
                                  sheet,
                                  await read(
                                      sheet.commands.founding,
                                      work.signal,
                                  ),
                              )
                            : localDecision(sheet, kind);
                    next = decision
                        ? { kind: "action", decision }
                        : {
                              kind: "changed",
                              message:
                                  "This action has changed. Review the roster before continuing.",
                          };
                } else if (earlier) {
                    next = earlier;
                } else if (stash) {
                    const result = await read(href, work.signal);
                    if (
                        !object(result) ||
                        !validStash(result.stashConfirmation) ||
                        result.stashConfirmation.kind !== stash.kind ||
                        result.stashConfirmation.assignment !==
                            stash.assignment ||
                        typeof result.csrfToken !== "string" ||
                        !result.csrfToken
                    )
                        throw new Error("Unavailable stash item");
                    next = {
                        kind: "stash",
                        data: result.stashConfirmation,
                        csrfToken: result.csrfToken,
                    };
                } else if (detail) {
                    const to = new URL(detail.href, location.href);
                    if (detail.kind === "label")
                        to.searchParams.set("display", "sheet");
                    next = validateDetail(
                        sheet,
                        detail,
                        await read(to.pathname + to.search, work.signal),
                    );
                } else if (rename) {
                    const result = await read(href, work.signal);
                    if (
                        !object(result) ||
                        typeof result.csrfToken !== "string" ||
                        !validRename(result.renameDialog)
                    )
                        throw new Error("Unavailable model");
                    next = {
                        kind: "rename",
                        data: result.renameDialog,
                        csrfToken: result.csrfToken,
                    };
                } else {
                    const result = await read(href, work.signal);
                    if (
                        !object(result) ||
                        typeof result.csrfToken !== "string" ||
                        !validStatus(result.data)
                    )
                        throw new Error("Unavailable model");
                    next = {
                        kind: "status",
                        confirmation: {
                            data: result.data,
                            csrfToken: result.csrfToken,
                            cancelUrl: sheet.href,
                        },
                    };
                }
                if (work.signal.aborted) return;
                if (push) {
                    url.hash = location.hash;
                    history.pushState(history.state, "", url);
                }
                active.current = location.href;
                setPanel(next);
            } catch {
                if (!work.signal.aborted)
                    setPanel({
                        kind: "changed",
                        message:
                            "This action could not be loaded. Check your connection and review the roster.",
                    });
            } finally {
                if (request.current === work) {
                    request.current = null;
                    setPending("");
                }
            }
        },
        [sheet],
    );

    useEffect(() => {
        function navigate() {
            // Restore the exact manager URL, including its group and return target,
            // before allowing Back to replace a draft.
            if (cardBack.current) {
                history.pushState(history.state, "", active.current);
                cardBack.current();
                return;
            }
            if (pickerHistory()) return;
            if (frozen.current) {
                history.pushState(history.state, "", active.current);
                return;
            }
            const url = new URL(location.href);
            setSection(tabFromSheetUrl(url, sheet));
            if (
                url.searchParams.has("rename") ||
                url.searchParams.has("status") ||
                url.searchParams.has("ransom") ||
                actionAt(url) ||
                stashTarget(url) ||
                detailTarget(sheet, url)
            ) {
                void open(url, false);
            } else {
                cancelRead();
                setPanel(null);
                active.current = location.href;
            }
        }
        function restorePage(event: PageTransitionEvent) {
            if (event.persisted && initial.commands) {
                if (onReload) onReload();
                else window.location.reload();
            }
        }
        window.addEventListener("popstate", navigate);
        window.addEventListener("pageshow", restorePage);
        return () => {
            window.removeEventListener("popstate", navigate);
            window.removeEventListener("pageshow", restorePage);
            request.current?.abort();
        };
    }, [open, initial, sheet, onReload]);

    useEffect(() => {
        const url = new URL(location.href);
        if (!opening.current && (actionAt(url) || detailTarget(sheet, url)))
            void open(url, false);
        opening.current = true;
    }, [open, sheet]);

    function review() {
        void refresh(false);
    }
    const actions: Actions = {
        pending,
        openStash(event, button) {
            if (!plainClick(event)) return;
            const url = new URL(event.currentTarget.href);
            if (
                url.origin !== location.origin ||
                url.pathname !== location.pathname ||
                !stashTarget(url)
            )
                return;
            event.preventDefault();
            if (frozen.current) return;
            trigger.current = button;
            void open(url, true);
        },
        openStatus(event) {
            if (!plainClick(event)) return;
            event.preventDefault();
            if (frozen.current) return;
            trigger.current = event.currentTarget;
            void open(new URL(event.currentTarget.href), true);
        },
        openDetail(event, kind) {
            if (!plainClick(event)) return;
            const id = detailId(
                sheet,
                kind,
                event.currentTarget.getAttribute("href") ?? "",
            );
            if (!id) return;
            event.preventDefault();
            if (frozen.current) return;
            const url = closeUrl();
            url.searchParams.set(kind, id);
            trigger.current = event.currentTarget;
            void open(url, true);
        },
        beginInline() {
            if (frozen.current || request.current || panel) return false;
            trigger.current =
                document.activeElement instanceof HTMLElement
                    ? document.activeElement
                    : null;
            return true;
        },
        decide(kind, groupId) {
            if (frozen.current) return;
            trigger.current =
                document.activeElement instanceof HTMLElement
                    ? document.activeElement
                    : null;
            const url = closeUrl();
            url.searchParams.set("sheet", kind);
            if (groupId) url.searchParams.set("group", groupId);
            void open(url, true);
        },
        dismissBudget(signature) {
            setSheet((current) =>
                current.budget?.signature === signature
                    ? { ...current, budget: null }
                    : current,
            );
        },
        review,
    };
    const controls = {
        id: sheet.gangId,
        recoveryKey,
        onFrozen,
        onCardBack,
        review,
        onSaved(message: string) {
            if (message) showSuccessToast(message);
            void refresh(true);
        },
    };
    return {
        sheet,
        section,
        selectSection,
        actions,
        controls,
        panel,
        dismiss,
        refresh,
        refreshing,
        choices,
    };
}
