import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import { useInlineChanges } from "../../card-actions/useInlineChanges";
import { ChoiceScreens } from "../../choices/ChoiceScreens";
import type { ChoiceWorkflowProps as Page } from "../../choices/ChoiceWorkflow";
import {
    choicePath,
    localUrl,
    readChoice,
    SignInRequired,
} from "../../choices/choicePage";
import {
    Alert,
    Button,
    ButtonLink,
    StatusText,
    type CardChoiceControl,
} from "../../ui";
import {
    readTerritory,
    type ChoiceContext,
    type TerritoryRead,
} from "./territoryRead";

type Visit = { target: URL; history: boolean } | { notice: string };
type Point = { key: string; top: number; title: string; href: string };

export function useTerritoryChoices(
    context: ChoiceContext | null,
    title: string,
    blocked: boolean,
    update: (read: TerritoryRead) => void,
) {
    const [picker, setPicker] = useState<Page>();
    const [status, setStatus] = useState("");
    const [visit, setVisit] = useState<Visit>();
    const [failure, setFailure] = useState<{ visit: Visit; signIn: boolean }>();
    const warning = useRef<HTMLDivElement>(null);
    const origin = useRef<Point | undefined>(undefined);
    const restore = useRef(false);
    const inline = useInlineChanges({
        storage: context?.key ?? "",
        csrfToken: context?.csrfToken ?? "",
        signInHref: context?.signInHref,
        refreshSession: context
            ? async () => (await readTerritory(context)).choiceContext.csrfToken
            : undefined,
        begin: () => !blocked && !visit && !failure && !picker,
        saved: (notice) => setVisit({ notice }),
        review: () => setVisit({ notice: "" }),
    });
    const busy = !!inline.job || !!visit || !!failure;
    function remember(key: string) {
        origin.current = {
            key,
            top: scrollY,
            title: document.title,
            href: location.href,
        };
    }
    function toggle(choice: CardChoiceControl) {
        const href = choice.restoreHref || choice.dismissHref;
        if (!context || !href || busy || blocked) return;
        remember(choice.key);
        inline.send({
            href,
            title:
                (choice.restoreHref ? "Restore " : "Dismiss ") + choice.label,
            fields: {
                back: choice.back,
                source: "territory",
                card_key: context.key,
                ...(choice.restoreHref
                    ? { dismissal: context.dismissals[choice.key] }
                    : {}),
            },
        });
    }
    function choose(
        event: MouseEvent<HTMLAnchorElement>,
        choice: CardChoiceControl,
    ) {
        if (
            !context ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.altKey ||
            event.ctrlKey ||
            event.shiftKey
        )
            return;
        const target = localUrl(event.currentTarget.href);
        if (!choicePath(target, context.gangHref)) return;
        event.preventDefault();
        if (blocked || busy) return;
        remember(choice.key);
        setVisit({ target, history: false });
    }
    function exit(
        target: URL,
        method: "push" | "pop" | "replace",
        saved: boolean,
    ) {
        const point = origin.current;
        if (
            !point ||
            !context ||
            target.pathname !== localUrl(context.detailUrl).pathname
        )
            return false;
        if (method !== "pop") {
            const state = {
                ...history.state,
                htmx: false,
                choiceEntry: undefined,
            };
            if (method === "push") history.pushState(state, "", point.href);
            else history.replaceState(state, "", point.href);
        }
        document.title = point.title;
        window.dispatchEvent(new Event("n26:location-changed"));
        setPicker(undefined);
        setVisit({ notice: saved ? "Choice saved." : "" });
        return true;
    }

    const resume = useEffectEvent(() => {
        if (!context || picker) return;
        const target = new URL(location.href);
        if (!choicePath(target, context.gangHref)) {
            // A second Back can return to the territory before a Forward read completes.
            if (visit && "target" in visit) {
                restore.current = true;
                setVisit(undefined);
            }
            return;
        }
        const point = origin.current;
        if (blocked || busy || !point) {
            history.pushState(
                { ...history.state, htmx: false },
                "",
                point?.href ?? context.detailUrl,
            );
            return;
        }
        origin.current = { ...point, top: scrollY };
        setVisit({ target, history: true });
    });
    useLayoutEffect(() => {
        if (picker || !context) return;
        window.addEventListener("popstate", resume);
        return () => window.removeEventListener("popstate", resume);
    }, [picker, context]);

    const deliver = useEffectEvent((data: TerritoryRead, notice: string) => {
        restore.current = true;
        update(data);
        setStatus(notice);
    });
    useEffect(() => {
        if (!context || !visit) return;
        const controller = new AbortController();
        const { signal } = controller;
        async function load(current: ChoiceContext, request: Visit) {
            if ("target" in request) {
                const { target } = request;
                const next = await readChoice(
                    target,
                    {
                        gangHref: current.gangHref,
                        values: {
                            request_key: "",
                            __choice_scope: current.scope,
                        },
                    },
                    signal,
                );
                if (signal.aborted) return;
                if (next instanceof URL) {
                    if (next.pathname !== localUrl(current.detailUrl).pathname)
                        throw new Error();
                    if (request.history)
                        history.replaceState(
                            { ...history.state, htmx: false },
                            "",
                            origin.current!.href,
                        );
                    setVisit({ notice: "" });
                    return;
                }
                if (!request.history)
                    history.pushState(
                        { ...history.state, htmx: false, choiceEntry: 0 },
                        "",
                        target,
                    );
                document.title =
                    (next.blocks
                        ? next.title
                        : next.title + " — " + next.gangName) + " | Gyrinx";
                window.dispatchEvent(new Event("n26:location-changed"));
                setPicker(next);
            } else {
                const data = await readTerritory(current, signal);
                if (signal.aborted) return;
                deliver(data, request.notice);
            }
            setVisit(undefined);
        }
        void load(context, visit).catch((error) => {
            if (signal.aborted) return;
            if ("target" in visit && visit.history)
                history.replaceState(
                    { ...history.state, htmx: false },
                    "",
                    origin.current!.href,
                );
            setFailure({ visit, signIn: error instanceof SignInRequired });
            setVisit(undefined);
        });
        return () => controller.abort();
    }, [context, visit]);
    useLayoutEffect(() => {
        if (failure) warning.current?.focus();
        if (picker) {
            document
                .querySelector<HTMLElement>("[data-territory-picker] h1")
                ?.focus({ preventScroll: true });
            if (scrollY) window.scrollTo({ top: 0, behavior: "instant" });
        } else if (restore.current && !busy) {
            restore.current = false;
            if (blocked) return;
            const point = origin.current;
            const row = Array.from(
                document.querySelectorAll<HTMLElement>(
                    "[data-territory-choice]",
                ),
            ).find((el) => el.dataset.territoryChoice === point?.key);
            const field =
                row?.querySelector<HTMLElement>("a,button:not(:disabled)") ??
                document.querySelector<HTMLElement>(
                    "#n26-territory-boons input:not(:disabled)",
                );
            if (point && point.top !== scrollY)
                window.scrollTo({ top: point.top, behavior: "instant" });
            field?.focus({ preventScroll: true });
        }
    }, [failure, picker, busy, blocked]);

    const feedback = (
        <>
            {inline.dialog}
            <StatusText as="span" variant="inherit" className="sr-only">
                {visit ? "Loading choices…" : status}
            </StatusText>
            {failure && context && (
                <Alert
                    ref={warning}
                    tabIndex={-1}
                    tone="error"
                    dismissible={false}
                >
                    {"notice" in failure.visit &&
                        failure.visit.notice &&
                        "Saved. "}
                    {failure.signIn
                        ? "Sign in again to see the current choices."
                        : "Could not load the current choices."}{" "}
                    <Button
                        size="sm"
                        onClick={() => {
                            setVisit(
                                "target" in failure.visit
                                    ? { ...failure.visit, history: false }
                                    : failure.visit,
                            );
                            setFailure(undefined);
                        }}
                    >
                        Try again
                    </Button>{" "}
                    {failure.signIn && (
                        <ButtonLink
                            size="sm"
                            href={context.signInHref}
                            target="_blank"
                            rel="noopener"
                        >
                            Sign in again
                        </ButtonLink>
                    )}
                    {"target" in failure.visit ? (
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                                restore.current = true;
                                setFailure(undefined);
                            }}
                        >
                            Stay here
                        </Button>
                    ) : (
                        <ButtonLink
                            size="sm"
                            variant="ghost"
                            href={context.detailUrl}
                        >
                            Open territory
                        </ButtonLink>
                    )}
                </Alert>
            )}
        </>
    );
    return {
        picker:
            picker && context ? (
                <div data-territory-picker="">
                    <ChoiceScreens
                        {...picker}
                        origin={{ href: context.detailUrl, title, exit }}
                    />
                </div>
            ) : null,
        choose,
        busy,
        feedback,
        controls: context
            ? {
                  csrfToken: context.csrfToken,
                  frozen: busy || blocked,
                  pendingChoice: inline.job?.href,
                  onChoiceVisibility: toggle,
              }
            : null,
    };
}
