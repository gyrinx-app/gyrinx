import {
    useEffect,
    useEffectEvent,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import type { ActionWorkflowProps } from "../../action-workflow/ActionWorkflow";
import {
    Alert,
    ButtonLink,
    Dialog,
    StatusText,
    showSuccessToast,
} from "../../ui";

type Step = {
    href: string;
    returnTo: string;
    fighterId: string;
    fromHistory: boolean;
    version: number;
};

export type OpenAction = (
    event: MouseEvent<HTMLAnchorElement>,
    fighterId: string,
) => void;

type Loaded = {
    Workflow: typeof import("../../action-workflow/ActionWorkflow").ActionWorkflow;
    props: ActionWorkflowProps;
};

function sameAction(href: string, current: string) {
    const url = new URL(href, location.href);
    const base = new URL(current, location.href);
    return (
        url.origin === location.origin &&
        new URL("../", url).pathname === new URL("../", base).pathname
    );
}

async function readStep(href: string, signal: AbortSignal) {
    const response = await fetch(href, {
        signal,
        credentials: "same-origin",
        redirect: "error",
        headers: { Accept: "application/json" },
    });
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (typeof data?.nextUrl === "string" && data.nextUrl) {
        if (
            new URL(data.nextUrl, location.href).href ===
            new URL(href, location.href).href
        )
            throw new Error();
        const notice = data.notices?.[0]?.text;
        return {
            nextUrl: data.nextUrl as string,
            notice: typeof notice === "string" ? notice : "",
        };
    }
    const props = data?.props as ActionWorkflowProps | undefined;
    if (
        !props?.values?.target_id ||
        !props.commandHref ||
        !props.recoveryHref ||
        !props.csrfToken ||
        !props.facts?.stage ||
        !Array.isArray(props.facts.steps) ||
        !Array.isArray(props.facts.changes) ||
        !Array.isArray(props.facts.receipt) ||
        !Array.isArray(props.fields) ||
        !Array.isArray(props.hiddenFields) ||
        !props.recoveryKey ||
        !props.action ||
        !sameAction(props.action, href)
    ) {
        throw new Error();
    }
    return { props };
}

function ActionDialog({
    step,
    navigate,
    close,
    saving,
}: {
    step: Step;
    navigate: (href: string, redirect?: { notice: string }) => void;
    close: (message?: string, savedHref?: string | null) => void;
    saving: (href: string | null) => void;
}) {
    const [loaded, setLoaded] = useState<Loaded>();
    const [failed, setFailed] = useState(false);
    const follow = useEffectEvent(navigate);
    useEffect(() => {
        const controller = new AbortController();
        const { signal } = controller;
        Promise.all([
            readStep(step.href, signal),
            import("../../action-workflow/ActionWorkflow"),
        ])
            .then(([page, { ActionWorkflow }]) => {
                if (signal.aborted) return;
                if (page.nextUrl) follow(page.nextUrl, { notice: page.notice });
                else if (page.props)
                    setLoaded({ Workflow: ActionWorkflow, props: page.props });
            })
            .catch(() => {
                if (!signal.aborted) setFailed(true);
            });
        return () => controller.abort();
    }, [step.href]);

    if (!loaded)
        return (
            <Dialog
                title="Fighter action"
                closeLabel="Close"
                onDismiss={() => close()}
                onSubmit={(event) => event.preventDefault()}
            >
                {failed ? (
                    <>
                        <Alert tone="error" dismissible={false}>
                            Could not load this action. Open the full page to
                            check its current step.
                        </Alert>
                        <ButtonLink href={step.href}>Open full page</ButtonLink>
                    </>
                ) : (
                    <StatusText>Loading action…</StatusText>
                )}
            </Dialog>
        );

    const { Workflow, props } = loaded;
    const { stage, done_href } = props.facts;
    const draft =
        !["undo", "done", "reopen", "by-hand"].includes(stage) &&
        !props.facts.correction;
    return (
        <Workflow
            {...props}
            onNavigate={(href) => {
                if (href === done_href || href === props.postCycleHref) close();
                else navigate(href);
            }}
            dialog={{
                fromHistory: step.fromHistory,
                onPending: (pending) =>
                    saving(pending ? props.recoveryHref : null),
                dismiss: (recovering, confirmed) =>
                    close(
                        draft && !recovering && !confirmed
                            ? `Resume ${props.title} from ${props.modelName}’s row.`
                            : undefined,
                        confirmed,
                    ),
                saved: (href, facts, notices) => {
                    const award = facts.counterAward;
                    if (
                        facts.state === "completed" &&
                        award &&
                        !facts.rolls.length
                    ) {
                        close(
                            `${props.modelName} gained ${award.amount} ${award.name}.`,
                            href,
                        );
                    } else if (facts.state === "cancelled") {
                        close(`${props.title} cancelled.`, null);
                    } else if (facts.state === "undone") {
                        close(
                            notices.join(" ") || `${props.title} undone.`,
                            null,
                        );
                    } else navigate(href);
                },
            }}
        />
    );
}

// Each open dialog gets one history entry. Its URL is the real action page
// so reload, copied links and interrupted saves use the same recovery flow.
export function useActionDialog(refresh: () => void, busy: boolean) {
    const [home] = useState(() => location.pathname);
    const [step, setStep] = useState<Step | null>(null);
    const dirty = useRef(false);
    const savingAt = useRef<string | null>(null);
    const trigger = useRef<HTMLAnchorElement | null>(null);
    const returning = useRef<Step | null>(null);
    const message = useRef("");
    const restore = useEffectEvent(() => {
        // Back during a write must keep the same mounted command until its
        // outcome is known. Otherwise we would discard a late reply.
        if (step && savingAt.current) {
            window.history.pushState(
                { ...window.history.state, postCycle: step },
                "",
                savingAt.current,
            );
            return;
        }
        const previous = window.history.state?.postCycle as Step | undefined;
        if (
            previous &&
            new URL(previous.returnTo, location.href).pathname === home
        ) {
            setStep({ ...previous, href: location.href });
        } else if (step) {
            returning.current = step;
            setStep(null);
            if (dirty.current) refresh();
            if (message.current) showSuccessToast(message.current);
            message.current = "";
            dirty.current = false;
        }
    });
    useEffect(() => {
        const pop = () => restore();
        window.addEventListener("popstate", pop);
        return () => window.removeEventListener("popstate", pop);
    }, []);

    // The loading dialog and the final form have different lifetimes.
    // Restore focus only once the old dialog has closed and the row is current.
    useEffect(() => {
        const previous = returning.current;
        if (busy || step || !previous) return;
        const target = trigger.current?.isConnected
            ? trigger.current
            : document.getElementById(
                  previous.fromHistory
                      ? "close-action-history"
                      : `fighter-${previous.fighterId}`,
              );
        target?.focus({ preventScroll: true });
        returning.current = null;
        trigger.current = null;
    }, [busy, step]);

    function open(href: string, fighterId: string, started = false) {
        dirty.current = started;
        const next = {
            href,
            version: 0,
            fighterId,
            returnTo: location.href,
            fromHistory:
                new URLSearchParams(location.search).get("actions") ===
                "recorded",
        };
        window.history.pushState(
            { ...window.history.state, postCycle: next },
            "",
            href,
        );
        setStep(next);
    }

    const openLink: OpenAction = (event, fighterId) => {
        if (
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.ctrlKey ||
            event.shiftKey ||
            event.altKey
        )
            return;
        event.preventDefault();
        if (!busy) {
            trigger.current = event.currentTarget;
            open(event.currentTarget.href, fighterId);
        }
    };

    function close(notice = "", savedHref?: string | null) {
        // Forward must lead to the saved result, never to the submitted form
        // or its recovery URL. Cancelled and undone actions have no result page.
        if (step && savedHref !== undefined) {
            const next =
                savedHref && sameAction(savedHref, step.href)
                    ? { ...step, href: savedHref }
                    : null;
            window.history.replaceState(
                { ...window.history.state, postCycle: next },
                "",
                next?.href ?? step.returnTo,
            );
        }
        message.current = notice;
        window.history.back();
    }

    function navigate(href: string, redirect?: { notice: string }) {
        if (!step) return;
        // A Resume link can now lead to an action completed in another tab.
        if (redirect) dirty.current = true;
        if (new URL(href, location.href).pathname === home) {
            dirty.current = true;
            if (redirect?.notice)
                window.dispatchEvent(
                    new CustomEvent("toast", {
                        detail: {
                            message: redirect.notice,
                            variant: "info",
                            duration: 4000,
                        },
                    }),
                );
            close("", null);
        } else if (sameAction(href, step.href)) {
            const next = { ...step, href, version: step.version + 1 };
            window.history.replaceState(
                { ...window.history.state, postCycle: next },
                "",
                href,
            );
            setStep(next);
        } else window.location.assign(href);
    }

    return {
        openLink,
        open,
        dialog: step && (
            <ActionDialog
                key={step.version}
                step={step}
                close={close}
                navigate={navigate}
                saving={(href) => {
                    savingAt.current = href;
                    if (href) dirty.current = true;
                }}
            />
        ),
    };
}
