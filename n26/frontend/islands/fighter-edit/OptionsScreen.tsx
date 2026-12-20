import { useEffect, useEffectEvent, useRef, useState } from "react";
import type { ModelNavigation } from "../../equipment/types";
import {
    Button,
    ButtonLink,
    Alert,
    InlineGroup,
    Stack,
    showSuccessToast,
    Text,
} from "../../ui";
import {
    ModelOptions,
    selectedKeys,
    type ModelOptionsProps,
} from "./ModelOptions";
import { readOptions } from "./readOptions";

type Refresh = {
    reason: "saved" | "review";
    failed?: boolean;
    retry?: boolean;
    message?: string;
    submitted?: ModelOptionsProps["values"];
};

export type OptionDraft = Pick<ModelOptionsProps, "values" | "groups">;

// Only restore choices on their original fighter. Retain the signed snapshot
// that was open when editing began so Django can still detect a stale price.
function restore(
    page: ModelOptionsProps,
    draft?: OptionDraft,
): ModelOptionsProps {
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

export function OptionsScreen({
    initial,
    drafts,
    navigation,
}: {
    initial: ModelOptionsProps;
    drafts: Map<string, OptionDraft>;
    navigation: ModelNavigation;
}) {
    const [page, setPage] = useState(() =>
        restore(initial, drafts.get(initial.recoveryKey)),
    );
    const [visit, setVisit] = useState<Refresh>();
    const [message, setMessage] = useState("");
    const locked = useRef(false);
    const address = useRef(location.href);
    const problem = useRef<HTMLDivElement>(null);
    const focusSave = useRef<HTMLButtonElement>(null);
    const heading = useRef<HTMLHeadingElement>(null);

    const back = useEffectEvent(() => {
        if (locked.current || visit) {
            history.pushState(
                { ...history.state, htmx: false },
                "",
                address.current,
            );
            return;
        }
        if (navigation.pending || location.pathname !== page.action)
            navigation.open(location.href, address.current);
        else address.current = location.href;
    });
    useEffect(() => {
        window.addEventListener("popstate", back);
        return () => window.removeEventListener("popstate", back);
    }, []);

    useEffect(() => {
        if (!visit) return;
        if (visit.failed) {
            problem.current?.focus();
            return;
        }
        const controller = new AbortController();
        async function load(current: Refresh) {
            try {
                const fresh = await readOptions(
                    {
                        navigationKey: page.navigationKey,
                        gangHref: page.gangHref,
                        previousKey: page.values.request_key,
                    },
                    page.action.split("?")[0],
                    controller.signal,
                );
                if (controller.signal.aborted) return;
                if (fresh.values.request_key === current.submitted?.request_key)
                    throw new Error();
                history.replaceState(
                    { ...history.state, htmx: false },
                    "",
                    fresh.action,
                );
                window.dispatchEvent(new Event("n26:location-changed"));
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
                setPage(fresh);
                setVisit(undefined);
            } catch {
                if (!controller.signal.aborted)
                    setVisit({ ...current, failed: true, retry: false });
            }
        }
        void load(visit);
        return () => controller.abort();
    }, [page, visit]);

    useEffect(() => {
        if (!message && page === initial) return;
        if (message && focusSave.current) {
            focusSave.current.focus({ preventScroll: true });
        } else {
            heading.current?.focus({ preventScroll: true });
        }
    }, [page, initial, message]);

    function open(href: string) {
        if (!visit && !locked.current && !navigation.pending)
            navigation.open(href);
    }
    function refresh(
        reason: "saved" | "review",
        confirmation?: string,
        submitted?: ModelOptionsProps["values"],
    ) {
        drafts.delete(page.recoveryKey);
        if (confirmation) showSuccessToast(confirmation);
        setVisit({ reason, message: confirmation, submitted });
    }
    const problemLoading = navigation.feedback(!!visit, open, page.signInHref);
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
                    <Text variant="body">
                        {visit.message
                            ? visit.message +
                              " The updated options could not be loaded."
                            : "The options could not be loaded."}
                    </Text>
                    <InlineGroup>
                        <ButtonLink
                            href={page.action}
                            size="sm"
                            variant="ghost"
                        >
                            Open page
                        </ButtonLink>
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
        <>
            {problemLoading}
            <ModelOptions
                key={page.values.request_key}
                {...page}
                tabs={navigation.tabs(page.tabs, open)}
                live={{
                    reading:
                        visit?.reason ??
                        (navigation.pending || problemLoading
                            ? "switch"
                            : undefined),
                    busy:
                        navigation.switching ||
                        (!!visit && !visit.failed && !visit.retry),
                    error,
                    message,
                    heading,
                    focusSave,
                    open,
                    onSaved: (result, submitted) =>
                        refresh("saved", result, submitted),
                    review: () => refresh("review"),
                    editing(frozen, values) {
                        // Save stamps the recovery URL inside the form, independently of the parent.
                        if (!navigation.pending)
                            address.current = location.href;
                        locked.current = frozen;
                        if (frozen || visit) return;
                        if (values)
                            drafts.set(page.recoveryKey, {
                                groups: page.groups,
                                values,
                            });
                        else drafts.delete(page.recoveryKey);
                    },
                }}
            />
        </>
    );
}
