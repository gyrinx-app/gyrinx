import {
    useCallback,
    useEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import { showSuccessToast } from "../../ui";
import type { HireDecision, HireProps, HireValues } from "./types";

function decision(
    data: unknown,
    url: URL,
    page: HireProps,
): data is HireDecision {
    if (typeof data !== "object" || !data) return false;
    const answer = data as Partial<HireDecision>;
    const values = answer.values;
    if (
        !values ||
        !Object.keys(page.values).every(
            (key) => typeof values[key as keyof HireValues] === "string",
        ) ||
        !values.request_key ||
        !values.review ||
        !values.profile_name ||
        values.profile !== url.searchParams.get("hire") ||
        values.list !== page.scope ||
        !/^-?\d+$/.test(values.quoted) ||
        answer.recoveryKey !== page.recoveryKey ||
        answer.commandHref !== page.commandHref ||
        typeof answer.csrfToken !== "string" ||
        !answer.csrfToken ||
        !answer.back ||
        answer.action !== answer.back ||
        !answer.signInHref
    )
        return false;
    const listing = new URL(answer.back, location.href);
    const login = new URL(answer.signInHref, location.href);
    const keys: unknown = JSON.parse(values.selection);
    const labels: unknown = JSON.parse(values.choice_names);
    const selected: unknown = JSON.parse(
        url.searchParams.get("selection") || "[]",
    );
    return (
        listing.origin === location.origin &&
        listing.pathname === url.pathname &&
        login.origin === location.origin &&
        [keys, labels, selected].every(
            (group) =>
                Array.isArray(group) &&
                group.every((v) => typeof v === "string"),
        ) &&
        Array.isArray(selected) &&
        Array.isArray(keys) &&
        selected.every((key) => keys.includes(key))
    );
}

export function useHire(page: HireProps, onReload?: () => void) {
    const [figures, setFigures] = useState(page.figures);
    const [question, setQuestion] = useState<
        (HireDecision & Pick<HireProps, "confirmation" | "errors">) | null
    >(page);
    const [pendingHref, setPendingHref] = useState("");
    const [failure, setFailure] = useState<URL | null>(null);
    const pending = useRef<AbortController | null>(null);
    const active = useRef(location.href);
    const locked = useRef(false);
    const editing = useRef<HireValues | undefined>(undefined);
    const opener = useRef<HTMLAnchorElement | null>(null);
    const freeze = useCallback((value: boolean) => {
        locked.current = value;
    }, []);
    const dismiss = useCallback((back?: string) => {
        pending.current?.abort();
        pending.current = null;
        setPendingHref("");
        setFailure(null);
        setQuestion(null);
        if (back) history.replaceState(history.state, "", back);
        active.current = location.href;
        locked.current = false;
        if (opener.current?.isConnected)
            opener.current.focus({ preventScroll: true });
        opener.current = null;
    }, []);

    const read = useCallback(
        async (url: URL, push: boolean, draft?: HireValues) => {
            pending.current?.abort();
            const task = new AbortController();
            const source = location.href;
            const trigger = push ? opener.current : null;
            // The player can change options or filter this row out during the read.
            const current = () =>
                !task.signal.aborted &&
                location.href === source &&
                (!trigger ||
                    (trigger.isConnected && trigger.href === url.href));
            pending.current = task;
            editing.current = draft;
            setPendingHref(url.pathname + url.search);
            setFailure(null);
            try {
                const response = await fetch(url.pathname + url.search, {
                    headers: { Accept: "application/json" },
                    credentials: "same-origin",
                    redirect: "error",
                    signal: task.signal,
                });
                if (!response.ok) throw new Error("Offer unavailable");
                const data: unknown = await response.json();
                if (!current()) return;
                if (!decision(data, url, page))
                    throw new Error("Invalid offer");
                if (draft) {
                    data.values.name = draft.name;
                    data.values.rate = draft.rate;
                    if (draft.paid !== draft.quoted)
                        data.values.paid = draft.paid;
                }
                if (push) history.pushState(history.state, "", url);
                active.current = location.href;
                locked.current = false;
                setQuestion({ ...data, confirmation: true, errors: {} });
            } catch {
                if (current()) {
                    locked.current = false;
                    setFailure(url);
                }
            } finally {
                if (pending.current === task) {
                    setPendingHref("");
                    pending.current = null;
                }
            }
        },
        [page],
    );

    useEffect(() => {
        function restore() {
            if (locked.current) {
                history.pushState(history.state, "", active.current);
                return;
            }
            const url = new URL(location.href);
            if (url.searchParams.has("hire")) void read(url, false);
            else dismiss();
        }
        const resume = (event: PageTransitionEvent) => {
            if (event.persisted) {
                if (onReload) onReload();
                else window.location.reload();
            }
        };
        window.addEventListener("popstate", restore);
        window.addEventListener("pageshow", resume);
        return () => {
            pending.current?.abort();
            window.removeEventListener("popstate", restore);
            window.removeEventListener("pageshow", resume);
        };
    }, [dismiss, read, onReload]);

    function open(event: MouseEvent<HTMLAnchorElement>) {
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        const url = new URL(event.currentTarget.href);
        if (
            url.origin !== location.origin ||
            url.pathname !== location.pathname ||
            !url.searchParams.get("hire")
        )
            return;
        event.preventDefault();
        if (locked.current) return;
        opener.current = event.currentTarget;
        void read(url, true);
    }

    function review(draft: HireValues) {
        const url = new URL(location.href);
        if (url.searchParams.get("hire") !== draft.profile) {
            dismiss(page.back);
            return;
        }
        locked.current = true;
        void read(url, false, draft);
    }

    return {
        figures,
        setFigures,
        question,
        pendingHref,
        open,
        freeze,
        review,
        failure,
        dismiss: () => dismiss(question?.back ?? page.back),
        retry: () => {
            if (failure)
                void read(
                    failure,
                    failure.href !== location.href,
                    editing.current,
                );
        },
        leaving: () => {
            // Back from Equip or a required choice should restore the catalogue.
            history.replaceState(
                history.state,
                "",
                question?.back ?? page.back,
            );
            active.current = location.href;
        },
        saved: (message: string) => {
            dismiss(question?.back ?? page.back);
            showSuccessToast(message);
        },
    };
}
