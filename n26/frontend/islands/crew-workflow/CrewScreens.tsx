import {
    type MouseEvent,
    useCallback,
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import {
    Alert,
    Button,
    ButtonLink,
    Callout,
    InlineGroup,
    Stack,
    showSuccessToast,
} from "../../ui";
import { CrewSheet, isSheet, type CrewSheetProps } from "./CrewSheet";
import {
    CrewWorkflow,
    isEditor,
    type CrewSave,
    type CrewWorkflowProps,
} from "./CrewWorkflow";

export type CrewPage = CrewWorkflowProps | CrewSheetProps;

type Visit = {
    screen: "editor" | "cards";
    history: "push" | "replace" | "pop";
    saved?: CrewSave;
    review?: boolean;
};

function href(page: CrewPage) {
    return page.kind === "cards" ? page.sheetHref : page.action;
}

function target(page: CrewPage, screen: Visit["screen"]) {
    return screen === "cards"
        ? page.sheetHref
        : page.kind === "cards"
          ? page.editorHref
          : page.action;
}

function isLocal(url: string) {
    return (
        url.startsWith("/") &&
        new URL(url, window.location.href).origin === window.location.origin
    );
}

function matches(page: CrewPage, next: CrewPage) {
    return (
        next.battleUrl === page.battleUrl &&
        next.campaignUrl === page.campaignUrl &&
        [next.campaignName, next.battleName, next.gangName].every(
            (name) => typeof name === "string",
        ) &&
        next.sheetHref === page.sheetHref &&
        typeof next.confirmed === "boolean" &&
        (next.revision === null
            ? next.kind !== "cards"
            : Number.isSafeInteger(next.revision) && next.revision > 0)
    );
}

async function readCrew(
    page: CrewPage,
    visit: Visit,
    signal: AbortSignal,
): Promise<CrewPage> {
    const cards = visit.screen === "cards";
    const url = cards
        ? page.sheetHref
        : page.displayHref + (visit.review ? "?recover=1" : "");
    if (!url || !isLocal(url)) throw new Error();
    const response = await fetch(url, {
        credentials: "same-origin",
        redirect: "error",
        cache: "no-store",
        headers: { Accept: "application/json" },
        signal,
    });
    if (
        !response.ok ||
        !response.headers.get("Content-Type")?.includes("application/json")
    )
        throw new Error();
    const next: unknown = await response.json();
    const fresh = cards ? isSheet(next) && next : isEditor(next) && next;
    if (fresh) {
        if (!matches(page, fresh)) throw new Error();
        if (
            fresh.kind === "cards" &&
            !fresh.editorHref &&
            !fresh.displayHref &&
            !fresh.recoveryKey &&
            fresh.confirmed
        )
            return fresh;
        if (
            !page.recoveryKey ||
            fresh.recoveryKey !== page.recoveryKey ||
            fresh.displayHref !== page.displayHref ||
            target(fresh, "editor") !== target(page, "editor")
        )
            throw new Error();
        if (
            fresh.kind !== "cards" &&
            (!isLocal(fresh.commandHref) ||
                !isLocal(fresh.signInHref) ||
                (page.kind !== "cards" &&
                    (fresh.commandHref !== page.commandHref ||
                        fresh.values.request_key ===
                            page.values.request_key)) ||
                fresh.values.request_key === visit.saved?.requestKey)
        )
            throw new Error();
        return fresh;
    }
    throw new Error();
}

function savedMessage(saved: CrewSave) {
    return saved.receipt.drawn.length
        ? saved.message +
              " Drawn models: " +
              saved.receipt.drawn.join(", ") +
              "."
        : saved.message;
}

function plainClick(event: MouseEvent<HTMLAnchorElement>) {
    return (
        event.button === 0 &&
        !event.defaultPrevented &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.shiftKey &&
        !event.altKey
    );
}

export function CrewScreens(initial: CrewPage) {
    const [page, setPage] = useState(initial);
    const [visit, setVisit] = useState<Visit | null>(null);
    const [failed, setFailed] = useState(false);
    const [notice, setNotice] = useState("");
    const [feedback, setFeedback] = useState<CrewSave>();
    const [unsaved, setUnsaved] = useState<Record<string, string>>();
    const query = useRef("");
    const blocked = useRef(false);
    const draft = useRef<{
        page: CrewWorkflowProps;
        values: Record<string, string>;
    } | null>(null);
    const content = useRef<HTMLDivElement>(null);
    const problem = useRef<HTMLDivElement>(null);
    const focus = useRef("");
    const remember = useCallback(
        (frozen: boolean, values: Record<string, string> | null) => {
            blocked.current = frozen;
            if (page.kind !== "cards")
                draft.current = values ? { page, values } : null;
        },
        [page],
    );

    function open(
        screen: Visit["screen"],
        event: MouseEvent<HTMLAnchorElement>,
    ) {
        if (!plainClick(event)) return;
        event.preventDefault();
        if (!blocked.current && !visit) setVisit({ screen, history: "push" });
    }
    function review(url: string) {
        if (page.kind !== "cards" && url === page.action + "?recover=1") {
            draft.current = null;
            setVisit({ screen: "editor", history: "replace", review: true });
        } else window.location.assign(url);
    }
    useEffect(() => {
        function pop() {
            const screen =
                location.pathname === page.sheetHref ? "cards" : "editor";
            if (location.pathname !== target(page, screen)) return;
            if (location.pathname === href(page) && !visit) return;
            // A pending command owns its exact payload until the server confirms
            // the outcome. Going back must not turn it into another draw.
            if (blocked.current || visit?.saved || visit?.review) {
                history.replaceState(null, "", href(page));
                return;
            }
            setFailed(false);
            setVisit({ screen, history: "pop" });
        }
        window.addEventListener("popstate", pop);
        return () => window.removeEventListener("popstate", pop);
    }, [page, visit]);
    useEffect(() => {
        if (!visit || failed) return;
        const controller = new AbortController();
        const { saved, screen } = visit;
        async function show(current: Visit) {
            const fresh = await readCrew(page, current, controller.signal);
            if (controller.signal.aborted) return;
            const revision = fresh.revision ?? 0;
            const minimum = saved?.receipt.revision ?? page.revision ?? 0;
            if (
                revision < minimum ||
                (saved &&
                    revision === minimum &&
                    fresh.confirmed !== (saved.receipt.action === "save"))
            )
                throw new Error();

            let next = fresh;
            let message = "";
            let previous: Record<string, string> | undefined;
            if (saved) {
                draft.current = null;
                if (revision > minimum) {
                    message =
                        savedMessage(saved) +
                        " The crew has since changed. You’re viewing the latest revision.";
                } else {
                    if (fresh.kind === "cards")
                        showSuccessToast(savedMessage(saved));
                    else {
                        fresh.values.random_count = saved.count;
                        fresh.values.random_role = saved.role;
                    }
                }
            } else if (
                fresh.kind !== "cards" &&
                draft.current &&
                !current.review &&
                !fresh.readOnly
            ) {
                // Retain the roster the player actually edited. Don't apply
                // their draft to a different saved revision.
                previous = draft.current.values;
                const older = draft.current.page;
                next = { ...older, csrfToken: fresh.csrfToken };
                if (revision > (older.revision ?? 0)) {
                    next.initialConflict = true;
                    next.current = fresh.current;
                    next.errors = {
                        __all__: [
                            "The saved crew has changed. Review it before saving your changes.",
                        ],
                    };
                } else {
                    message = "You’re editing your unsaved changes.";
                }
            }
            const url = href(next);
            if (current.history === "push" && location.pathname !== url)
                history.pushState(null, "", url);
            else if (current.history !== "pop")
                history.replaceState(null, "", url);
            document.title =
                next.kind === "cards"
                    ? next.gangName + " crew — " + next.battleName + " | Gyrinx"
                    : "Choose crew — " + next.gangName + " | Gyrinx";
            blocked.current = false;
            focus.current =
                saved && screen === "editor" ? saved.receipt.action : "heading";
            setNotice(message);
            setUnsaved(previous);
            setFeedback(revision === minimum ? saved : undefined);
            setPage(next);
            setVisit(null);
        }
        show(visit).catch(() => {
            if (!controller.signal.aborted) setFailed(true);
        });
        return () => controller.abort();
    }, [visit, failed, page]);
    useLayoutEffect(() => {
        if (failed) {
            problem.current?.focus();
            return;
        }
        if (!focus.current) return;
        const heading = focus.current === "heading";
        const selector = heading
            ? "h1"
            : 'button[value="' + focus.current + '"]';
        const el = content.current?.querySelector<HTMLElement>(selector);
        if (el) {
            if (heading) el.tabIndex = -1;
            el.focus({ preventScroll: true });
            if (heading && window.scrollY) window.scrollTo(0, 0);
        }
        focus.current = "";
    }, [page, failed]);

    return (
        <div ref={content}>
            {failed && visit && (
                <Alert
                    tabIndex={-1}
                    tone="warning"
                    dismissible={false}
                    ref={problem}
                    className="mb-4"
                >
                    <Stack>
                        <p>
                            {visit.saved && savedMessage(visit.saved) + " "}
                            We couldn’t load the crew. Check your connection and
                            access to this battle.
                        </p>
                        <InlineGroup>
                            <Button onClick={() => setFailed(false)}>
                                Retry loading crew
                            </Button>
                            {!visit.saved && !visit.review && (
                                <Button
                                    onClick={() => {
                                        if (visit.history === "pop")
                                            history.replaceState(
                                                null,
                                                "",
                                                href(page),
                                            );
                                        setFailed(false);
                                        setVisit(null);
                                    }}
                                >
                                    Cancel
                                </Button>
                            )}
                            <ButtonLink href={target(page, visit.screen)!}>
                                Open crew page
                            </ButtonLink>
                            <ButtonLink href={page.battleUrl}>
                                Back to battle
                            </ButtonLink>
                        </InlineGroup>
                    </Stack>
                </Alert>
            )}
            {notice && !visit && <Callout className="mb-4">{notice}</Callout>}
            {page.kind === "cards" ? (
                <CrewSheet
                    page={page}
                    onEdit={(event) => open("editor", event)}
                    busy={!!visit && !failed}
                />
            ) : (
                <CrewWorkflow
                    {...page}
                    key={page.values.request_key}
                    refreshing={!!visit}
                    reading={!!visit?.saved && !failed}
                    readFailed={!!visit?.saved && failed}
                    saved={feedback}
                    unsaved={unsaved}
                    initialQuery={query.current}
                    onQuery={(value) => {
                        query.current = value;
                    }}
                    onState={remember}
                    onNavigate={review}
                    onCards={(event) => open("cards", event)}
                    onSaved={(saved) =>
                        setVisit({
                            saved,
                            screen:
                                saved.receipt.action === "save"
                                    ? "cards"
                                    : "editor",
                            history:
                                saved.receipt.action === "save"
                                    ? "push"
                                    : "replace",
                        })
                    }
                />
            )}
        </div>
    );
}
