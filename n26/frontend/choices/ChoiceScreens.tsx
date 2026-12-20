import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
    type RefObject,
} from "react";
import { Alert, Button, ButtonLink, StatusText } from "../ui";
import {
    ChoiceWorkflow,
    type ChoiceWorkflowProps as Page,
} from "./ChoiceWorkflow";
import { choicePath, localUrl, readChoice, SignInRequired } from "./choicePage";

type Refresh = (next: Page) => void;
type Point = { left: number; top: number };
type Visit = {
    target: URL;
    saved?: Refresh;
    restore?: Point;
    trigger?: HTMLElement;
    row?: HTMLLIElement;
    redirectedFrom?: Set<string>;
};

export type ChoiceNavigation = {
    origin?: Omit<Origin, "exit">;
    heading: RefObject<HTMLHeadingElement | null>;
    follow: (href: string) => void;
    saved: (
        href: string,
        refresh: Refresh,
        trigger: HTMLElement | null,
    ) => void;
    loading: boolean;
    lock: (value: boolean, hold?: () => void) => void;
    stamp: (href: string) => void;
};

function viewport() {
    return { left: scrollX, top: scrollY };
}

// A page that opens the picker can keep its own draft mounted while the
// player works through choices, rolls and arrivals.
type Exit = (
    target: URL,
    method: "push" | "pop" | "replace",
    saved: boolean,
) => boolean;

type Origin = { href: string; title: string; editHref?: string; exit: Exit };

export function ChoiceScreens(initial: Page & { origin?: Origin }) {
    const exitAfterRead = useEffectEvent((target: URL, saved: boolean) =>
        initial.origin?.exit(target, "replace", saved),
    );
    const [page, setPage] = useState(initial);
    const [generation, setGeneration] = useState(0);
    const [visit, setVisit] = useState<Visit>();
    const [failure, setFailure] = useState<{ visit: Visit; signIn: boolean }>();
    const heading = useRef<HTMLHeadingElement>(null);
    const warning = useRef<HTMLDivElement>(null);
    const locked = useRef(false);
    const remember = useRef<(() => void) | undefined>(undefined);
    const address = useRef(location.href);
    const position = useRef<Point | undefined>(undefined);
    const focus = useRef<HTMLElement | null>(null);
    const row = useRef<{ item: HTMLLIElement; top: number } | null>(null);
    const positions = useRef(new Map<number, Point>());
    const entry = useRef(0);
    const pending = !!visit || !!failure;

    function stamp(href: string) {
        history.replaceState(
            { ...history.state, htmx: false, choiceEntry: entry.current },
            "",
            href,
        );
        address.current = location.href;
    }

    function open(
        href: string,
        saved?: Refresh,
        submitter?: HTMLElement | null,
    ) {
        const target = localUrl(href);
        if (!choicePath(target, page.gangHref)) {
            if (!initial.origin?.exit(target, "push", !!saved))
                location.assign(target.href);
            return;
        }
        const trigger =
            submitter ??
            (document.activeElement instanceof HTMLElement
                ? document.activeElement
                : undefined);
        positions.current.set(entry.current, viewport());
        // Once a command is confirmed a reload must show its destination,
        // even if the following read never arrives.
        if (saved) {
            if (location.pathname === target.pathname) stamp(target.href);
            else push(target);
        }
        setVisit({
            target,
            saved,
            trigger,
            row: trigger?.closest("li") ?? undefined,
        });
    }
    function push(target: URL) {
        entry.current += 1;
        history.pushState(
            { ...history.state, htmx: false, choiceEntry: entry.current },
            "",
            target,
        );
        address.current = location.href;
    }

    const restore = useEffectEvent(() => {
        if (locked.current || visit?.saved || failure?.visit.saved) {
            history.pushState(
                { ...history.state, htmx: false, choiceEntry: entry.current },
                "",
                address.current,
            );
            return;
        }
        const target = new URL(location.href);
        if (!choicePath(target, page.gangHref)) {
            if (!visit) remember.current?.();
            initial.origin?.exit(target, "pop", false);
            return;
        }
        const destination = history.state?.choiceEntry ?? 0;
        if (
            destination === entry.current &&
            target.href.split("#")[0] === address.current.split("#")[0] &&
            !pending
        )
            return;
        if (!visit) {
            positions.current.set(entry.current, viewport());
            remember.current?.();
        }
        entry.current = destination;
        setFailure(undefined);
        setVisit({
            target,
            restore: positions.current.get(destination) ?? { left: 0, top: 0 },
        });
    });
    useLayoutEffect(() => {
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, []);

    useEffect(() => {
        if (!visit) return;
        const controller = new AbortController();
        const { signal } = controller;
        const { target, saved, restore, trigger } = visit;
        void readChoice(target, page, signal)
            .then((next) => {
                if (signal.aborted) return;
                if (next instanceof URL) {
                    if (!choicePath(next, page.gangHref)) {
                        if (!exitAfterRead(next, !!saved))
                            location.replace(next.href);
                        return;
                    }
                    // Another tab may have settled a whole batch of questions.
                    const seen = new Set(visit.redirectedFrom).add(target.href);
                    if (seen.has(next.href)) throw new Error();
                    setVisit({ ...visit, target: next, redirectedFrom: seen });
                    return;
                }
                if (!saved && !restore) push(target);
                else stamp(target.href);
                window.dispatchEvent(new Event("n26:location-changed"));
                document.title =
                    (next.blocks
                        ? next.title
                        : next.title + " — " + next.gangName) + " | Gyrinx";
                const same =
                    saved &&
                    page.action === next.action &&
                    page.recoveryKey === next.recoveryKey;
                if (same) {
                    saved(next);
                    if (visit.row) {
                        row.current = {
                            item: visit.row,
                            top: visit.row.getBoundingClientRect().top,
                        };
                        focus.current = trigger ?? null;
                    }
                } else setGeneration((v) => v + 1);
                position.current = restore;
                setPage(next);
                setVisit(undefined);
            })
            .catch((error) => {
                if (signal.aborted) return;
                if (restore) stamp(address.current);
                setFailure({ visit, signIn: error instanceof SignInRequired });
                setVisit(undefined);
            });
        return () => controller.abort();
    }, [visit, page]);

    useLayoutEffect(() => {
        if (visit) return;
        if (failure) {
            warning.current?.focus();
            return;
        }
        const anchor = row.current;
        row.current = null;
        if (anchor?.item.isConnected) {
            const delta = anchor.item.getBoundingClientRect().top - anchor.top;
            if (delta) window.scrollBy({ top: delta, behavior: "instant" });
            if (
                !focus.current?.isConnected ||
                focus.current.matches(":disabled")
            )
                focus.current = anchor.item.querySelector(
                    "button:not(:disabled)",
                );
            focus.current?.focus({ preventScroll: true });
            focus.current = null;
            return;
        }
        if (focus.current?.isConnected && focus.current !== document.body) {
            focus.current.focus({ preventScroll: true });
            focus.current = null;
            return;
        }
        if (page === initial) return;
        heading.current?.focus({ preventScroll: true });
        const point = position.current;
        position.current = undefined;
        if (point || scrollX || scrollY)
            window.scrollTo({
                ...(point ?? { left: 0, top: 0 }),
                behavior: "instant",
            });
    }, [page, visit, failure, initial]);

    function signIn(target: URL) {
        const url = localUrl(page.signInHref);
        url.searchParams.set(
            "next",
            target.pathname + target.search + target.hash,
        );
        return url.href;
    }
    return (
        <div data-busy="off">
            <StatusText as="span" variant="inherit" className="sr-only">
                {visit ? "Loading choices…" : ""}
            </StatusText>
            {failure && (
                <Alert
                    ref={warning}
                    className="mb-6"
                    tabIndex={-1}
                    tone="error"
                    dismissible={false}
                >
                    {failure.visit.saved && "Saved. "}
                    {failure.signIn
                        ? "Sign in again to see these choices."
                        : "Could not load the next choices."}{" "}
                    <Button
                        size="sm"
                        onClick={() => {
                            setVisit(failure.visit);
                            setFailure(undefined);
                        }}
                    >
                        Try again
                    </Button>{" "}
                    {failure.signIn ? (
                        <ButtonLink
                            size="sm"
                            href={signIn(failure.visit.target)}
                        >
                            Sign in
                        </ButtonLink>
                    ) : (
                        <ButtonLink size="sm" href={failure.visit.target.href}>
                            Open page
                        </ButtonLink>
                    )}
                    {!failure.visit.saved && (
                        <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => {
                                focus.current = failure.visit.trigger ?? null;
                                setFailure(undefined);
                            }}
                        >
                            Stay here
                        </Button>
                    )}
                </Alert>
            )}
            <div aria-busy={!!visit} inert={pending}>
                <ChoiceWorkflow
                    key={generation}
                    {...page}
                    navigation={{
                        heading,
                        origin: initial.origin,
                        follow: (href) => open(href),
                        saved: open,
                        loading: pending,
                        lock: (value, hold) => {
                            locked.current = value;
                            remember.current = hold;
                        },
                        stamp,
                    }}
                />
            </div>
        </div>
    );
}
