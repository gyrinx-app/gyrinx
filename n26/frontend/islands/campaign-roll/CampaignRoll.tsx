import { useEffect, useEffectEvent, useRef, useState } from "react";
import {
    Alert,
    Button,
    campaignViewHref,
    Dialog,
    FormActions,
    InlineGroup,
    Stack,
    Text,
} from "../../ui";
import { RollForm } from "./RollForm";
import {
    recoveryHref,
    validPrompt,
    validResult,
    type CampaignRollProps,
    type RollResult,
} from "./roll";

function rollLocation(href: string) {
    const url = new URL(href, location.href);
    if (url.origin !== location.origin || url.pathname !== location.pathname)
        return "";
    const query = url.searchParams;
    if (query.has("asset_roll")) return "result:" + query.get("asset_roll");
    if (query.has("starting"))
        return "starting:" + query.get("starting") + ":" + query.get("type");
    return query.has("roll") ? "pool:" + query.get("roll") : "";
}

function address(href: string, push = false) {
    const state = { ...history.state, htmx: false };
    if (push) {
        history.replaceState(state, "", location.href);
        history.pushState({ ...state, campaignRoll: true }, "", href);
    } else history.replaceState(state, "", href);
    window.dispatchEvent(new Event("n26:location-changed"));
}

function Result({
    result,
    open,
    close,
    opening,
    error,
}: {
    result: RollResult;
    open: (href: string) => void;
    close: () => void;
    opening: string;
    error: string;
}) {
    const { nextGang, again, draws, gangName } = result;
    return (
        <Dialog
            title={gangName ? "Assigned to " + gangName : "Added to the pool"}
            lead={result.table + " · " + result.die}
            pending={!!opening}
            onDismiss={close}
            onSubmit={(event) => event.preventDefault()}
        >
            <ol
                className="max-h-[40vh] divide-y divide-box-border overflow-y-auto"
                aria-label="Roll results"
            >
                {draws.map((draw, i) => (
                    <li key={i} className="flex items-baseline gap-3 py-2">
                        <Text
                            as="span"
                            variant="strong"
                            className="min-w-6 text-right tabular-nums"
                        >
                            {draw.face}
                        </Text>
                        <Text
                            as="span"
                            variant="body"
                            className="min-w-0 wrap-anywhere"
                        >
                            {draw.name}
                        </Text>
                    </li>
                ))}
            </ol>
            {error && (
                <Alert tone="error" dismissible={false}>
                    {error}
                </Alert>
            )}
            <FormActions className="border-t border-box-border pt-5">
                <InlineGroup>
                    <Button
                        onClick={close}
                        variant={again || nextGang ? "ghost" : "primary"}
                        disabled={!!opening}
                    >
                        Done
                    </Button>
                    {again && (
                        <Button
                            onClick={() => open(again)}
                            busy={opening === again}
                            disabled={!!opening}
                            variant={nextGang ? "default" : "primary"}
                        >
                            Roll again
                        </Button>
                    )}
                    {nextGang && (
                        <Button
                            onClick={() => open(nextGang.href)}
                            busy={opening === nextGang.href}
                            disabled={!!opening}
                            variant="primary"
                        >
                            Next gang · {nextGang.label}
                        </Button>
                    )}
                </InlineGroup>
            </FormActions>
        </Dialog>
    );
}

const unavailable =
    "The roll could not load. Try again or reload the campaign.";

/** One owner for direct links, both campaign tables and the next roll. */
export function CampaignRoll(initial: CampaignRollProps) {
    const [recovery] = useState(() => recoveryHref(initial));
    const [page, setPage] = useState<CampaignRollProps | null>(() =>
        recovery && rollLocation(recovery) !== rollLocation(location.href)
            ? null
            : initial,
    );
    const [opening, setOpening] = useState("");
    const [error, setError] = useState("");
    const read = useRef<AbortController | null>(null);
    const writing = useRef("");
    const trigger = useRef<HTMLElement | null>(null);

    function focusTable() {
        const source = trigger.current;
        const id =
            page?.prompt?.gangId || page?.result?.gangId ? "gangs" : "assets";
        requestAnimationFrame(() => {
            if (document.querySelector("dialog[open]")) return;
            if (source?.isConnected) source.focus({ preventScroll: true });
            else {
                const section = document.getElementById(id);
                if (section) {
                    if (!section.hasAttribute("tabindex"))
                        section.tabIndex = -1;
                    section.focus({ preventScroll: true });
                }
            }
        });
    }

    async function load(href: string, mode: "open" | "replace" | "restore") {
        if (writing.current) return;
        const recovery = recoveryHref(initial);
        const url = campaignViewHref(recovery || href);
        const expected = rollLocation(url);
        if (!expected) throw new Error("Missing roll");
        read.current?.abort();
        const controller = new AbortController();
        read.current = controller;
        setOpening(href);
        setError("");
        const before = location.href;
        try {
            const response = await fetch(url, {
                headers: { Accept: "application/json" },
                redirect: "error",
                cache: "no-store",
                signal: controller.signal,
            });
            if (!response.ok) throw new Error(unavailable);
            const next: CampaignRollProps = await response.json();
            if (controller.signal.aborted || location.href !== before) return;
            if (
                next.href !== initial.href ||
                next.recoveryKey !== initial.recoveryKey ||
                !next.csrfToken ||
                (next.prompt &&
                    (!validPrompt(next.prompt) ||
                        next.prompt.action !== next.action ||
                        rollLocation(next.prompt.href) !== expected)) ||
                (next.result &&
                    (!validResult(next.result) ||
                        rollLocation(next.result.href) !== expected)) ||
                (!next.prompt && !next.result && !next.unavailable)
            )
                throw new Error(unavailable);
            if (mode !== "restore" || recovery) address(url, mode === "open");
            setPage(next);
        } catch (problem) {
            if (controller.signal.aborted || location.href !== before) return;
            if (mode === "open") throw problem;
            setError(unavailable);
        } finally {
            if (read.current === controller) {
                read.current = null;
                setOpening("");
            }
        }
    }
    const opened = useEffectEvent(
        (request: { href: string; opening?: Promise<void> }) => {
            trigger.current =
                document.activeElement instanceof HTMLElement
                    ? document.activeElement
                    : null;
            request.opening = load(request.href, "open");
        },
    );
    const restore = useEffectEvent(() => {
        if (writing.current) {
            // Retain the exact in-flight command until it has a known outcome.
            address(writing.current, true);
            return;
        }
        read.current?.abort();
        setPage(null);
        setError("");
        setOpening("");
        if (rollLocation(location.href)) void load(location.href, "restore");
        else if (page?.prompt || page?.result) focusTable();
    });
    const resume = useEffectEvent(() => {
        if (recovery && rollLocation(recovery) !== rollLocation(location.href))
            void load(recovery, "replace");
    });
    useEffect(() => {
        const listener = (event: Event) =>
            opened((event as CustomEvent).detail);
        const back = () => restore();
        window.addEventListener("n26:campaign-roll", listener);
        window.addEventListener("popstate", back);
        resume();
        return () => {
            read.current?.abort();
            window.removeEventListener("n26:campaign-roll", listener);
            window.removeEventListener("popstate", back);
        };
    }, []);
    function close() {
        if (writing.current || read.current) return;
        setPage(null);
        setError("");
        if (history.state?.campaignRoll) history.back();
        else address(campaignViewHref(initial.href));
        focusTable();
    }
    function saved(result: RollResult, notice: string) {
        address(campaignViewHref(result.href));
        setPage({
            ...initial,
            prompt: null,
            action: "",
            result,
            unavailable: "",
        });
        window.dispatchEvent(
            new CustomEvent("toast", {
                detail: { message: notice, variant: "success", duration: 4000 },
            }),
        );
    }
    if (page?.result)
        return (
            <Result
                result={page.result}
                open={(href) => void load(href, "replace")}
                close={close}
                opening={opening}
                error={error}
            />
        );
    if (page && (page.prompt || (page.action && recoveryHref(page))))
        return (
            <RollForm
                key={page.prompt?.requestKey ?? page.action}
                page={page}
                onSaved={saved}
                onPending={(pending) => {
                    writing.current = pending ? location.href : "";
                }}
                onChange={(prompt) =>
                    setPage({ ...page, prompt, unavailable: "" })
                }
                onDismiss={close}
                opening={!!opening}
                openPool={(href) => void load(href, "replace")}
                error={error}
            />
        );
    if (page?.unavailable || error)
        return (
            <Dialog
                title="Roll unavailable"
                onDismiss={close}
                onSubmit={(event) => event.preventDefault()}
            >
                <Stack>
                    <Text variant="body">{error || page?.unavailable}</Text>
                    <FormActions>
                        <Button onClick={close}>Close</Button>
                    </FormActions>
                </Stack>
            </Dialog>
        );
    return null;
}
