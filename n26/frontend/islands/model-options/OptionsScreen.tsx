import { useEffect, useRef, useState } from "react";
import {
    Button,
    ButtonLink,
    Alert,
    InlineGroup,
    Stack,
    showSuccessToast,
} from "../../ui";
import {
    ModelOptions,
    selectedKeys,
    type ModelOptionsProps,
} from "./ModelOptions";
import { readOptions } from "./readOptions";

type Visit = {
    href: string;
    reason: "switch" | "history" | "saved" | "review";
    position: number;
    failed?: boolean;
    retry?: boolean;
    message?: string;
    submitted?: ModelOptionsProps["values"];
};

type Draft = Pick<ModelOptionsProps, "values" | "groups">;

// Only restore choices on their original fighter. Retain the signed snapshot
// that was open when editing began so Django can still detect a stale price.
function restore(page: ModelOptionsProps, draft?: Draft): ModelOptionsProps {
    if (!draft) return page;
    if (JSON.stringify(page.groups) === JSON.stringify(draft.groups))
        return { ...page, values: draft.values };
    return {
        ...page,
        values: draft.values,
        errors: {
            __all__: [
                "This fighter’s options changed while you were away. Review the current options before saving.",
            ],
        },
        conflict: {
            name: page.name,
            options: page.groups
                .filter((g) => g.visible)
                .flatMap((g) =>
                    g.options.filter((o) => o.checked).map((o) => o.name),
                ),
        },
    };
}

export function OptionsScreen(
    initial: ModelOptionsProps & { onNavigate?: (url: string) => void },
) {
    const [page, setPage] = useState(initial);
    const [visit, setVisit] = useState<Visit | null>(null);
    const [message, setMessage] = useState("");
    const drafts = useRef(new Map<string, Draft>());
    const locked = useRef(false);
    const position = useRef<number>(history.state?.optionsPosition ?? 0);
    const problem = useRef<HTMLDivElement>(null);
    const focusSave = useRef<HTMLButtonElement>(null);
    const container = useRef<HTMLDivElement>(null);

    useEffect(() => {
        function back(event: PopStateEvent) {
            const target = location.pathname;
            const index = event.state?.optionsPosition ?? 0;
            if (position.current === index && target === page.action && !visit)
                return;
            // Never leave a pending or interrupted command under a different
            // fighter's URL. Return to its own entry without dropping history.
            if (
                locked.current ||
                visit?.reason === "saved" ||
                visit?.reason === "review"
            ) {
                if (position.current !== index)
                    history.go(position.current - index);
                return;
            }
            setVisit({ href: target, position: index, reason: "history" });
        }
        window.addEventListener("popstate", back);
        return () => window.removeEventListener("popstate", back);
    }, [page, visit]);

    useEffect(() => {
        if (!visit) return;
        if (visit.failed) {
            problem.current?.focus();
            return;
        }
        const controller = new AbortController();
        async function load(current: Visit) {
            try {
                const fresh = await readOptions(
                    page,
                    current.href,
                    controller.signal,
                );
                if (controller.signal.aborted) return;
                if (fresh.values.request_key === current.submitted?.request_key)
                    throw new Error();
                const next = restore(
                    fresh,
                    drafts.current.get(fresh.recoveryKey),
                );
                const state = {
                    ...history.state,
                    htmx: false,
                    optionsPosition: current.position,
                };
                if (current.reason === "switch")
                    history.pushState(state, "", fresh.action);
                else history.replaceState(state, "", fresh.action);
                position.current = current.position;
                document.title = fresh.name + " options | Gyrinx";
                // A recovered receipt describes the original payment. The
                // refreshed card may already include someone else's later edit.
                const previous =
                    current.submitted &&
                    selectedKeys(current.submitted.selection);
                const choices = selectedKeys(fresh.values.selection);
                const changed =
                    previous &&
                    (previous.length !== choices.length ||
                        previous.some((key) => !choices.includes(key)));
                setMessage(
                    changed
                        ? current.message +
                              " The choices have since changed. You’re viewing the current options."
                        : (current.message ?? ""),
                );
                setPage(next);
                setVisit(null);
            } catch {
                if (!controller.signal.aborted)
                    setVisit({ ...current, failed: true, retry: false });
            }
        }
        void load(visit);
        return () => controller.abort();
    }, [page, visit]);

    useEffect(() => {
        if (page === initial) return;
        if (message && focusSave.current) {
            focusSave.current.focus({ preventScroll: true });
        } else {
            const title = container.current?.querySelector("h1");
            if (title) {
                title.tabIndex = -1;
                title.focus();
            }
        }
    }, [page, initial, message]);

    if (!initial.modelKey) return <ModelOptions {...initial} />;
    function open(href: string) {
        if (!visit && !locked.current && href !== page.action)
            setVisit({
                href,
                reason: "switch",
                position: position.current + 1,
            });
    }
    function refresh(
        reason: "saved" | "review",
        confirmation?: string,
        submitted?: ModelOptionsProps["values"],
    ) {
        drafts.current.delete(page.recoveryKey);
        if (confirmation) showSuccessToast(confirmation);
        setVisit({
            href: page.action.split("?")[0],
            reason,
            position: position.current,
            message: confirmation,
            submitted,
        });
    }
    const error =
        visit && (visit.failed || visit.retry) ? (
            <Alert
                ref={problem}
                aria-label="Options unavailable"
                tabIndex={-1}
                tone="warning"
                dismissible={false}
                className="my-3 scroll-mt-24"
            >
                <Stack spacing="compact">
                    <p>
                        {visit.message
                            ? visit.message +
                              " The updated options could not be loaded."
                            : "The options could not be loaded."}
                    </p>
                    <InlineGroup>
                        {visit.reason === "switch" ? (
                            <Button
                                type="button"
                                size="sm"
                                variant="ghost"
                                onClick={() => setVisit(null)}
                            >
                                Cancel
                            </Button>
                        ) : (
                            <ButtonLink
                                href={visit.href}
                                size="sm"
                                variant="ghost"
                            >
                                Open page
                            </ButtonLink>
                        )}
                        <Button
                            type="button"
                            size="sm"
                            busy={visit.retry}
                            disabled={visit.retry}
                            onClick={() =>
                                setVisit({
                                    ...visit,
                                    failed: false,
                                    retry: true,
                                })
                            }
                        >
                            Retry load
                        </Button>
                    </InlineGroup>
                </Stack>
            </Alert>
        ) : null;
    return (
        <div ref={container}>
            {visit &&
                (visit.reason === "switch" || visit.reason === "history") &&
                error}
            <ModelOptions
                key={page.values.request_key}
                {...page}
                live={{
                    reading: visit?.reason,
                    busy: !!visit && !visit.failed && !visit.retry,
                    error:
                        visit &&
                        (visit.reason === "saved" || visit.reason === "review")
                            ? error
                            : null,
                    message,
                    focusSave,
                    open,
                    onSaved: (result, submitted) =>
                        refresh("saved", result, submitted),
                    review: () => refresh("review"),
                    editing(frozen, values) {
                        locked.current = frozen;
                        if (frozen || visit) return;
                        if (values)
                            drafts.current.set(page.recoveryKey, {
                                groups: page.groups,
                                values,
                            });
                        else drafts.current.delete(page.recoveryKey);
                    },
                }}
            />
        </div>
    );
}
