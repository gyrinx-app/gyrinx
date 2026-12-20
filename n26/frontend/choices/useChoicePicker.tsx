import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type MouseEvent,
    type ReactNode,
} from "react";
import { Alert, Button, ButtonLink, BusyControlScope, StatusText } from "../ui";
import { ChoiceScreens } from "./ChoiceScreens";
import type { ChoiceWorkflowProps as Page } from "./ChoiceWorkflow";
import { choicePath, localUrl, readChoice, SignInRequired } from "./choicePage";

type Source = {
    scope: string;
    gangHref: string;
    signInHref: string;
    href: string;
    title: string;
    editHref?: string;
};
type Visit =
    { target: URL; history: boolean; control?: string } | { notice: string };
type Point = {
    key: string;
    top: number;
    title: string;
    href: string;
    section?: string;
    path?: string;
    linkTop?: number;
};

// The model navigation key and picker scope both identify the player and gang.
function modelChoices(
    page: { navigationKey: string; gangHref: string; signInHref: string },
    href: string,
    title: string,
    tabs: readonly { href: string }[],
): Source | null {
    if (!tabs.length || !page.navigationKey.startsWith("equip:")) return null;
    return {
        scope: page.navigationKey.slice("equip:".length),
        gangHref: page.gangHref,
        signInHref: page.signInHref,
        href,
        title,
        editHref: tabs.find(
            (tab) => tab.href && localUrl(tab.href).pathname.endsWith("/edit/"),
        )?.href,
    };
}

export function useModelPicker({
    page,
    href,
    title,
    tabs,
    blocked,
    refresh,
    openScreen,
}: {
    page: { navigationKey: string; gangHref: string; signInHref: string };
    href: string;
    title: string;
    tabs: readonly { href: string }[];
    blocked: () => boolean;
    refresh: (signal: AbortSignal) => Promise<void>;
    openScreen: (href: string, previous?: string) => void;
}) {
    return useChoicePicker({
        source: modelChoices(page, href, title, tabs),
        blocked,
        refresh,
        depart(target, previous) {
            // The switcher can name a different fighter. ModelScreens checks
            // the returned account, gang and fighter before changing screens.
            if (
                !/\/fighters\/[^/]+\/(edit|equip|options)\/$/.test(
                    target.pathname,
                )
            )
                return false;
            openScreen(target.href, previous);
            return true;
        },
    });
}

// The parent keeps its draft mounted. The picker owns its URL and any further
// choices until it hands back to the parent for a fresh read.
export function useChoicePicker({
    source,
    blocked,
    refresh,
    depart,
}: {
    source: Source | null;
    blocked: () => boolean;
    refresh: (signal: AbortSignal) => Promise<void>;
    depart?: (target: URL, previous?: string) => boolean;
}) {
    const [page, setPage] = useState<Page>();
    const [status, setStatus] = useState("");
    const [visit, setVisit] = useState<Visit>();
    const [failure, setFailure] = useState<{ visit: Visit; signIn: boolean }>();
    const warning = useRef<HTMLDivElement>(null);
    const point = useRef<Point | undefined>(undefined);
    const restore = useRef(false);
    const busy = !!visit || !!failure;
    const showing = !!page;

    function remember(key: string, link?: HTMLAnchorElement) {
        if (!source) return;
        point.current = {
            key,
            top: scrollY,
            title: document.title,
            href: location.href,
            path: link?.pathname,
            linkTop: link?.getBoundingClientRect().top,
            section: link?.closest<HTMLElement>(
                '[id^="model-"],[role="region"]',
            )?.id,
        };
    }
    function open(event: MouseEvent, key?: string) {
        if (
            !source ||
            event.defaultPrevented ||
            event.button !== 0 ||
            event.metaKey ||
            event.altKey ||
            event.ctrlKey ||
            event.shiftKey ||
            !(event.target instanceof Element)
        )
            return;
        const link = event.target.closest<HTMLAnchorElement>("a[href]");
        if (
            !link ||
            !event.currentTarget.contains(link) ||
            link.target ||
            link.hasAttribute("download")
        )
            return;
        const target = new URL(link.href, location.href);
        if (
            !choicePath(target, source.gangHref) ||
            target.searchParams.has("dialog")
        )
            return;
        event.preventDefault();
        if (blocked() || busy || showing) return;
        remember(key ?? target.pathname, link);
        setVisit({ target, history: false, control: link.dataset.busyId });
    }

    // Called by the owning page's popstate handler before it handles its own URLs.
    function handleHistory() {
        if (!source) return false;
        if (showing) return true;
        const target = new URL(location.href);
        const pending = visit ?? failure?.visit;
        if (pending && "notice" in pending) {
            // The parent must finish reading the current card before another
            // history entry can take over its controls.
            returnAddress("push", source.href);
            return true;
        }
        if (!choicePath(target, source.gangHref)) {
            if (!pending) return false;
            setVisit(undefined);
            setFailure(undefined);
            restore.current =
                target.pathname === localUrl(source.href).pathname;
            return restore.current;
        }
        if (blocked() || busy) {
            history.pushState(
                { ...history.state, htmx: false },
                "",
                point.current?.href ?? source.href,
            );
            return true;
        }
        // Back may reopen a picker after its model tab was remounted.
        const prior = point.current;
        if (
            !prior ||
            !(prior.path === target.pathname || history.state?.choiceEntry > 0)
        ) {
            point.current = {
                key: target.pathname,
                path: target.pathname,
                title: document.title,
                top: scrollY,
                href: prior?.href ?? localUrl(source.href).href,
            };
        }
        setVisit({ target, history: true });
        return true;
    }
    function returnAddress(method: "push" | "replace", fallback?: string) {
        const state = { ...history.state, htmx: false, choiceEntry: undefined };
        const href = point.current?.href ?? fallback;
        if (!href) return;
        if (method === "push") history.pushState(state, "", href);
        else history.replaceState(state, "", href);
    }
    function exit(
        target: URL,
        method: "push" | "pop" | "replace",
        saved: boolean,
    ) {
        const origin = point.current;
        if (!source || !origin) return false;
        if (target.pathname !== localUrl(source.href).pathname) {
            // A lasting injury can require review on Edit. Let the tab
            // controller store the current draft before opening that screen.
            if (!depart?.(target, method === "pop" ? origin.href : undefined))
                return false;
            if (method !== "pop") returnAddress("replace");
            document.title = origin.title;
            setPage(undefined);
            return true;
        }
        if (method !== "pop") returnAddress(method);
        document.title = origin.title;
        window.dispatchEvent(new Event("n26:location-changed"));
        setPage(undefined);
        setVisit({ notice: saved ? "Choice saved." : "" });
        return true;
    }

    const load = useEffectEvent(async (request: Visit, signal: AbortSignal) => {
        if (!source) throw new Error();
        if ("target" in request) {
            const { target } = request;
            const next = await readChoice(
                target,
                {
                    gangHref: source.gangHref,
                    values: { request_key: "", __choice_scope: source.scope },
                },
                signal,
            );
            if (signal.aborted) return;
            if (next instanceof URL) {
                if (next.pathname !== localUrl(source.href).pathname)
                    throw new Error();
                if (request.history) returnAddress("replace");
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
            setPage(next);
        } else {
            await refresh(signal);
            if (signal.aborted) return;
            setStatus(request.notice);
            restore.current = true;
        }
        setVisit(undefined);
    });
    useEffect(() => {
        if (!visit) return;
        const controller = new AbortController();
        void load(visit, controller.signal).catch((error) => {
            if (controller.signal.aborted) return;
            if ("target" in visit && visit.history) returnAddress("replace");
            setFailure({ visit, signIn: error instanceof SignInRequired });
            setVisit(undefined);
        });
        return () => controller.abort();
    }, [visit]);
    const focusOrigin = useEffectEvent(() => {
        const origin = point.current;
        if (!origin || blocked()) return;
        const row = Array.from(
            document.querySelectorAll<HTMLElement>("[data-choice-key]"),
        ).find((el) => el.dataset.choiceKey === origin.key);
        const link = Array.from(
            document.querySelectorAll<HTMLAnchorElement>("a[href]"),
        ).find((el) => el.pathname === origin.key);
        const section = origin.section
            ? document.getElementById(origin.section)
            : null;
        const field =
            row?.querySelector<HTMLElement>("a,button:not(:disabled)") ??
            link ??
            section?.querySelector<HTMLElement>(
                "h2[tabindex],button:not(:disabled),a[href]",
            ) ??
            document.querySelector<HTMLElement>(
                "[data-choice-fallback], main h1[tabindex]",
            );
        const top =
            link && origin.linkTop !== undefined
                ? scrollY + link.getBoundingClientRect().top - origin.linkTop
                : origin.top;
        if (top !== scrollY) window.scrollTo({ top, behavior: "instant" });
        field?.focus({ preventScroll: true });
    });
    useLayoutEffect(() => {
        if (failure) warning.current?.focus();
        if (showing) {
            document
                .querySelector<HTMLElement>("[data-choice-picker] h1")
                ?.focus({ preventScroll: true });
            if (scrollY) window.scrollTo({ top: 0, behavior: "instant" });
        } else if (restore.current && !busy) {
            restore.current = false;
            focusOrigin();
        }
    }, [failure, showing, busy]);

    const feedback = (
        <>
            <StatusText as="span" variant="inherit" className="sr-only">
                {visit ? "Loading choices…" : status}
            </StatusText>
            {failure && source && (
                <Alert
                    ref={warning}
                    aria-label="Choices unavailable"
                    className="mb-4 scroll-mt-24"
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
                            href={source.signInHref}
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
                            href={source.href}
                        >
                            Open page
                        </ButtonLink>
                    )}
                </Alert>
            )}
        </>
    );
    const picker =
        page && source ? (
            <div data-choice-picker="">
                <ChoiceScreens
                    {...page}
                    origin={{
                        href:
                            page.values.returning ||
                            page.values.next ||
                            source.href,
                        title: source.title,
                        editHref: source.editHref,
                        exit,
                    }}
                />
            </div>
        ) : null;
    return {
        open,
        remember,
        handleHistory,
        showing,
        control: visit && "target" in visit ? visit.control : undefined,
        picker,
        busy,
        feedback,
        reload(notice: string) {
            setVisit({ notice });
        },
    };
}

export function ChoiceHost({
    choices,
    children,
    busyControl,
}: {
    choices: ReturnType<typeof useChoicePicker>;
    busyControl?: string | null;
    children: ReactNode;
}) {
    return (
        <>
            {choices.picker}
            {choices.feedback}
            <div
                data-busy="off"
                hidden={choices.showing}
                inert={choices.busy}
                aria-busy={choices.busy}
                onClick={choices.open}
            >
                <BusyControlScope
                    value={choices.control ?? busyControl ?? null}
                >
                    {children}
                </BusyControlScope>
            </div>
        </>
    );
}
