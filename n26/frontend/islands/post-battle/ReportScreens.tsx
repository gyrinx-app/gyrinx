import {
    useEffect,
    useEffectEvent,
    useLayoutEffect,
    useRef,
    useState,
} from "react";
import {
    Alert,
    Button,
    ButtonLink,
    InlineGroup,
    LiveRegion,
    PageFrame,
    Stack,
    showSuccessToast,
} from "../../ui";
import { PostBattle } from "./PostBattle";
import { PostBattleReceipt } from "./PostBattleReceipt";
import {
    address,
    readReport,
    reportTarget,
    type ReportPage,
} from "./readReport";

type Visit = {
    href: string;
    applied?: boolean;
    generation?: string;
    retry?: "offered" | "loading";
};

function replaceAddress(href: string) {
    history.replaceState({ ...history.state, htmx: false }, "", href);
    window.dispatchEvent(new Event("n26:location-changed"));
}

export function ReportScreens(initial: ReportPage) {
    const [page, setPage] = useState(initial);
    const [visit, setVisit] = useState<Visit | null>(null);
    const heading = useRef<HTMLHeadingElement>(null);
    const blocked = useRef(false);
    const [moved, setMoved] = useState(false);

    function open(href: string, generation?: string) {
        if (visit || blocked.current || !reportTarget(page, href)) return;
        // Pin a latest-results link to what the player actually saw before leaving.
        replaceAddress(address(page));
        history.pushState({ ...history.state, htmx: false }, "", href);
        window.dispatchEvent(new Event("n26:location-changed"));
        setVisit({ href, generation });
    }

    const pop = useEffectEvent(() => {
        // If edit access disappeared, an editor history entry can still
        // lead to the latest readable results. Never reuse the old draft.
        const href =
            !("action" in page) &&
            !page.editorHref &&
            location.pathname + "receipt/" === page.receiptHref
                ? page.receiptHref
                : location.pathname;
        if (
            !reportTarget(page, href) ||
            href === (visit?.href ?? address(page))
        )
            return;
        if (blocked.current || (visit?.applied && !visit.retry)) {
            // Do not detach an unconfirmed save or reopen an applied draft.
            history.pushState(
                { ...history.state, htmx: false },
                "",
                visit?.href ?? address(page),
            );
            return;
        }
        setVisit({ href });
    });
    useEffect(() => {
        window.addEventListener("popstate", pop);
        return () => window.removeEventListener("popstate", pop);
    }, []);
    useEffect(() => {
        if (!visit || visit.retry === "offered") return;
        const controller = new AbortController();
        void readReport(page, visit.href, controller.signal)
            .then((next) => {
                if (controller.signal.aborted) return;
                // Someone else may already have applied the correction and
                // started another one while we were loading the editor.
                if (
                    visit.generation &&
                    "action" in next &&
                    next.generation !== visit.generation
                ) {
                    setVisit({ href: page.receiptHref });
                    return;
                }
                replaceAddress(address(next));
                blocked.current = false;
                setPage(next);
                setVisit(null);
                setMoved(true);
                if (visit.applied)
                    showSuccessToast("Post-battle results applied.");
            })
            .catch(() => {
                if (!controller.signal.aborted)
                    setVisit({ ...visit, retry: "offered" });
            });
        return () => controller.abort();
    }, [visit, page]);

    useLayoutEffect(() => {
        if (visit && visit.retry !== "offered") return;
        if (!visit && !moved) return;
        document.title =
            (visit ? heading.current?.textContent : page.pageTitle) +
            " | Gyrinx";
        if (window.scrollY || window.scrollX) window.scrollTo(0, 0);
        heading.current?.focus({ preventScroll: true });
    }, [visit, page, moved]);

    if (visit?.retry) {
        return (
            <PageFrame
                headingRef={heading}
                breadcrumb={null}
                title={
                    visit.applied ? "Results applied" : "Post-battle results"
                }
            >
                <Stack>
                    <Alert tone="error" dismissible={false}>
                        {visit.applied
                            ? "The results were applied, but the receipt could not be loaded."
                            : "The report could not be loaded. Try again or open the page."}
                    </Alert>
                    <InlineGroup>
                        <Button
                            variant="primary"
                            disabled={visit.retry === "loading"}
                            busy={visit.retry === "loading"}
                            onClick={() =>
                                setVisit({ ...visit, retry: "loading" })
                            }
                        >
                            Try again
                        </Button>
                        <ButtonLink href={visit.href}>Open page</ButtonLink>
                    </InlineGroup>
                </Stack>
            </PageFrame>
        );
    }
    return (
        <>
            {visit && (
                <LiveRegion className="sr-only">
                    {visit.applied
                        ? "Results applied. Loading the receipt."
                        : "Loading the report…"}
                </LiveRegion>
            )}
            <div inert={!!visit} aria-busy={!!visit}>
                {"action" in page ? (
                    <PostBattle
                        {...page}
                        key={page.submissionKey}
                        headingRef={heading}
                        onRead={open}
                        onBlocked={(busy) => {
                            blocked.current = busy;
                        }}
                        onNavigate={(href) => {
                            blocked.current = false;
                            replaceAddress(href);
                            setVisit({ href, applied: true });
                        }}
                    />
                ) : (
                    <PostBattleReceipt
                        {...page}
                        key={page.sequence}
                        headingRef={heading}
                        onRead={open}
                        onBlocked={(busy) => {
                            blocked.current = busy;
                        }}
                    />
                )}
            </div>
        </>
    );
}
