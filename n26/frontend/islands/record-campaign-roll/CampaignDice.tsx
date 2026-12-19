import {
    useCallback,
    useEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { Alert, showSuccessToast } from "../../ui";
import { isForm, isResult, type DicePage } from "./dice";
import { RecordCampaignRoll } from "./RecordCampaignRoll";
import { RecordedRoll, type RecordedRollProps } from "./RecordedRoll";

function address(href: string, push = false) {
    const state = { ...history.state, htmx: false };
    if (push) {
        history.replaceState(state, "", location.href);
        history.pushState(state, "", href);
    } else history.replaceState(state, "", href);
    window.dispatchEvent(new Event("n26:location-changed"));
}

export function CampaignDice(initial: DicePage) {
    const [page, setPage] = useState(initial);
    const heading = useRef<HTMLHeadingElement>(null);
    const moving = useRef(false);
    const writing = useRef(false);
    const retrying = useRef(false);
    const onRetry = useCallback((value: boolean) => {
        retrying.current = value;
    }, []);
    const read = useRef<AbortController | null>(null);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState("");

    useEffect(() => {
        if (!moving.current) return;
        moving.current = false;
        document.title = page.title + " | Gyrinx";
        heading.current?.focus({ preventScroll: true });
        if (window.scrollY || window.scrollX) window.scrollTo(0, 0);
    }, [page]);

    function onPending(value: boolean) {
        writing.current = value;
    }

    function onSaved(result: RecordedRollProps, message: string) {
        if (page.kind === "new") {
            // Back should return to the last result, never to a submitted form.
            address(result.href);
            moving.current = true;
        }
        setError("");
        setPage(result);
        showSuccessToast(message);
    }

    async function open(href: string, push: boolean) {
        if (writing.current || retrying.current) {
            if (!push) address(page.href, true);
            return;
        }
        read.current?.abort();
        const request = new AbortController();
        read.current = request;
        setLoading(true);
        setError("");
        try {
            const response = await fetch(href, {
                credentials: "same-origin",
                redirect: "error",
                headers: { Accept: "application/json" },
                cache: "no-store",
                signal: request.signal,
            });
            const next: unknown = await response.json();
            if (request.signal.aborted) return;
            if (
                !response.ok ||
                (!isForm(next, page) && !isResult(next, page)) ||
                next.href !== href
            )
                throw new Error();
            if (push) address(href, true);
            moving.current = true;
            setPage(next);
        } catch {
            if (request.signal.aborted) return;
            if (!push) address(page.href);
            setError("The roll could not be loaded. Try again.");
        } finally {
            if (!request.signal.aborted) {
                setLoading(false);
                read.current = null;
            }
        }
    }
    const restore = useEffectEvent(() => {
        const href = location.pathname + location.search;
        if (href === page.href && !read.current) return;
        void open(href, false);
    });
    useEffect(() => {
        const pop = () => restore();
        window.addEventListener("popstate", pop);
        return () => {
            read.current?.abort();
            window.removeEventListener("popstate", pop);
        };
    }, []);

    const actions = {
        headingRef: heading,
        onPending,
        onSaved,
        onRetry,
    };
    return (
        <>
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
            <div aria-busy={loading} inert={loading}>
                {page.kind === "new" ? (
                    <RecordCampaignRoll
                        key={page.source.requestKey}
                        page={page}
                        {...actions}
                    />
                ) : (
                    <RecordedRoll
                        key={page.href}
                        page={page}
                        {...actions}
                        loading={loading}
                        onRepeat={() => void open(page.againUrl, true)}
                    />
                )}
            </div>
        </>
    );
}
