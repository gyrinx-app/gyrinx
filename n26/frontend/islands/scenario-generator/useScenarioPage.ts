import { useEffect, useEffectEvent, useRef, useState } from "react";
import { fieldErrors } from "../../http/command";
import { QUERY_CHANGE } from "../../runtime/useQueryHref";
import type { SaveScenarioProps } from "../../scenarios/SaveScenario";
import { showSuccessToast } from "../../ui";
import type { ScenarioPage } from "./ScenarioGenerator";
import type { Attachment } from "./ScenarioDialog";

type Read = "generate" | "reroll" | "open" | "choose" | "restore" | "log";
const networkError = "The scenario could not load. Try again.";

function address(href: string, replace: boolean) {
    const state = { ...history.state, htmx: false };
    history.replaceState(state, "", location.href);
    if (replace) history.replaceState(state, "", href);
    else history.pushState(state, "", href);
    window.dispatchEvent(new Event(QUERY_CHANGE));
}

export function useScenarioPage(initial: ScenarioPage) {
    const [page, setPage] = useState(initial);
    const [log, setLog] = useState<SaveScenarioProps>();
    const [attachment, setAttachment] = useState<Attachment>();
    const [error, setError] = useState("");
    const [rerollErrors, setRerollErrors] = useState<string[]>([]);
    const [errors, setErrors] = useState(initial.picks.errors);
    const [loading, setLoading] = useState<Read>();
    const [lost, setLost] = useState(false);
    const pending = useRef<AbortController | null>(null);
    const focus = useRef("");
    const [target, setTarget] = useState("");

    useEffect(() => {
        if (!target) return;
        const element = document.getElementById(target);
        element?.focus({ preventScroll: true });
        element?.scrollIntoView({ block: "nearest" });
        setTarget("");
    }, [target]);

    function stop() {
        pending.current?.abort();
        pending.current = null;
        setLoading(undefined);
    }

    async function read(href: string, mode: Read, after = "") {
        if (mode === "generate" && pending.current) return;
        stop();
        const controller = new AbortController();
        pending.current = controller;
        setLoading(mode);
        setRerollErrors([]);
        setError("");
        try {
            const response = await fetch(href, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
                signal: controller.signal,
            });
            const data = await response.json();
            if (controller.signal.aborted) return;
            const validation: unknown = data?.errors;
            if (response.status === 422 && fieldErrors(validation)) {
                if (mode === "generate") {
                    setErrors(validation);
                    setTarget("scenario-errors");
                } else if (mode === "reroll" && validation.reroll_set) {
                    setRerollErrors(validation.reroll_set);
                } else {
                    setError(
                        Object.values(validation).flat()[0] ?? networkError,
                    );
                }
                return;
            }
            if (!response.ok) throw new Error();
            if (mode === "log") {
                if (
                    !data?.requestKey ||
                    typeof data.action !== "string" ||
                    new URL(data.action, location.href).origin !==
                        location.origin ||
                    new URL(data.action, location.href).pathname !==
                        new URL(href, location.href).pathname ||
                    !data.csrfToken ||
                    !data.scenario?.rows ||
                    !data.name?.label
                )
                    throw new Error();
                setLog(data);
                return;
            }
            if (
                data?.generatorUrl !== initial.generatorUrl ||
                typeof data.href !== "string" ||
                new URL(data.href, location.href).origin !== location.origin ||
                new URL(data.href, location.href).pathname !==
                    initial.generatorUrl ||
                !Array.isArray(data.picks?.tables) ||
                !Array.isArray(data.results)
            )
                throw new Error();
            const next: ScenarioPage = data;
            if (mode === "open" && !next.dialog && !next.reroll) {
                setError(
                    "This option is no longer available. Reload the scenario to check your choices.",
                );
                return;
            }
            if (mode === "choose" && !next.dialog) {
                setError(
                    "This battle is no longer available. Your scenario is unchanged.",
                );
                setTarget("scenario-errors");
            }
            if (mode !== "restore") {
                const choosing =
                    mode === "open" || (mode === "choose" && next.dialog);
                address(
                    choosing ? href : next.href,
                    mode === "choose" || mode === "reroll",
                );
            }
            setLost(false);
            setLog(undefined);
            setPage(next);
            setErrors(next.picks.errors);
            if (mode === "generate" || mode === "reroll" || mode === "restore")
                setAttachment(undefined);
            if (after) setTarget(after);
        } catch {
            if (controller.signal.aborted) return;
            if (mode === "restore") setLost(true);
            if (mode === "log" || mode === "open" || mode === "generate")
                setTarget("scenario-errors");
            setError(networkError);
        } finally {
            if (pending.current === controller) stop();
        }
    }

    const restore = useEffectEvent(() => {
        void read(location.pathname + location.search, "restore");
    });
    useEffect(() => {
        window.addEventListener("popstate", restore);
        return () => {
            window.removeEventListener("popstate", restore);
            pending.current?.abort();
        };
    }, []);

    function dismiss() {
        stop();
        setError("");
        setLog(undefined);
        if (page.dialog || page.reroll) {
            address(page.href, true);
            setPage({ ...page, dialog: null, reroll: null });
        }
        if (focus.current) setTarget(focus.current);
        focus.current = "";
    }
    function open(url: string, id: string, mode: "open" | "log" = "open") {
        focus.current = id;
        void read(url, mode);
    }
    function connected(result: Attachment) {
        setAttachment(result);
        dismiss();
        showSuccessToast(result.message);
    }
    return {
        page,
        log,
        attachment,
        lost,
        loading,
        errors,
        error,
        read,
        dismiss,
        rerollErrors,
        open,
        connected,
        clear: () => {
            setError("");
            setErrors({});
            setRerollErrors([]);
        },
    };
}
