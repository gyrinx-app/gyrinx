import {
    useCallback,
    useEffect,
    useEffectEvent,
    useRef,
    useState,
} from "react";
import { ChoiceHost, useModelPicker } from "../../choices/useChoicePicker";
import { useInlineChanges } from "../../card-actions/useInlineChanges";
import type { ModelNavigation } from "../../equipment/types";
import { SignInRequired } from "../../equipment/equipmentRead";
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
    reason: "saved" | "review" | "card";
    failed?: boolean;
    signIn?: boolean;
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
                "This fighter’s options changed. Review the current options before saving.",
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

function readCurrent(
    page: ModelOptionsProps,
    previousKey: string,
    signal: AbortSignal,
) {
    return readOptions(
        {
            navigationKey: page.navigationKey,
            gangHref: page.gangHref,
            previousKey,
        },
        page.action.split("?")[0],
        signal,
    );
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

    const [formKey, setFormKey] = useState(initial.values.request_key);
    const returnStep = useRef<string | null>(null);
    const storage =
        page.modelKey && page.card
            ? page.navigationKey + ":card:" + page.modelKey
            : "";
    const changes = useInlineChanges({
        storage,
        csrfToken: page.csrfToken,
        signInHref: page.signInHref,
        refreshSession: async () =>
            (await readCurrent(page, formKey, new AbortController().signal))
                .csrfToken,
        begin() {
            if (locked.current || visit || navigation.pending) return false;
            returnStep.current =
                document.activeElement?.getAttribute("data-counter-step") ??
                null;
            return true;
        },
        saved(notice) {
            setVisit({ reason: "card", message: notice });
        },
        review() {
            setVisit({ reason: "card" });
        },
    });

    const returning = useRef(false);
    const showCard = useCallback(
        (fresh: ModelOptionsProps) => {
            const draft = drafts.get(fresh.recoveryKey);
            const current = restore(fresh, draft);
            // Keep a draft's controls mounted until the quote needs replacing.
            if (!draft || current.conflict || current.removed)
                setFormKey(fresh.values.request_key);
            setMessage("");
            setPage(current);
        },
        [drafts],
    );
    const screen = {
        page,
        href: page.action,
        title: page.name + " options",
        tabs: page.tabs,
        blocked: () =>
            locked.current || !!visit || !!changes.job || navigation.pending,
        async refresh(signal: AbortSignal) {
            const fresh = await readCurrent(page, formKey, signal);
            if (signal.aborted) return;
            returning.current = true;
            showCard(fresh);
            document.title = fresh.name + " options | Gyrinx";
        },
        openScreen: navigation.open,
    };
    const choices = useModelPicker(screen);
    const back = useEffectEvent(() => {
        if (navigation.dialogs.handleHistory(screen) || choices.handleHistory())
            return;
        if (locked.current || visit || changes.job) {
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
                const fresh = await readCurrent(
                    page,
                    formKey,
                    controller.signal,
                );
                if (controller.signal.aborted) return;
                if (fresh.values.request_key === current.submitted?.request_key)
                    throw new Error();
                history.replaceState(
                    { ...history.state, htmx: false },
                    "",
                    current.reason === "card" ? address.current : fresh.action,
                );
                window.dispatchEvent(new Event("n26:location-changed"));
                document.title = fresh.name + " options | Gyrinx";
                if (current.reason === "card") {
                    // The card command did not save the form. Keep the original
                    // signed quote even when the rest of the card has changed.
                    if (current.message) showSuccessToast(current.message);
                    showCard(fresh);
                    setVisit(undefined);
                    return;
                }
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
                setFormKey(fresh.values.request_key);
                setPage(fresh);
                setVisit(undefined);
            } catch (error) {
                if (!controller.signal.aborted)
                    setVisit({
                        ...current,
                        failed: true,
                        retry: false,
                        signIn: error instanceof SignInRequired,
                    });
            }
        }
        void load(visit);
        return () => controller.abort();
    }, [page, visit, drafts, formKey, showCard]);

    useEffect(() => {
        if (returning.current) {
            returning.current = false;
            return;
        }
        if (!message && page === initial) return;
        const step = returnStep.current;
        returnStep.current = null;
        const target =
            step &&
            Array.from(
                document.querySelectorAll<HTMLButtonElement>(
                    "[data-counter-step]",
                ),
            ).find(
                (button) =>
                    button.dataset.counterStep === step && !button.disabled,
            );
        if (target) target.focus({ preventScroll: true });
        else if (message && focusSave.current) {
            focusSave.current.focus({ preventScroll: true });
        } else {
            heading.current?.focus({ preventScroll: true });
        }
    }, [page, initial, message]);

    function open(href: string) {
        if (!visit && !changes.job && !locked.current && !navigation.pending)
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
    const problemLoading = navigation.feedback(
        !!visit || !!changes.job,
        open,
        page.signInHref,
    );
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
                        {visit.signIn ? (
                            <ButtonLink
                                href={page.signInHref}
                                target="_blank"
                                rel="noopener"
                                size="sm"
                                variant="ghost"
                            >
                                Sign in again
                            </ButtonLink>
                        ) : (
                            <ButtonLink
                                href={page.action}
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
        <ChoiceHost choices={choices} busyControl={navigation.dialogs.control}>
            {problemLoading}
            {changes.dialog}
            <ModelOptions
                key={formKey}
                {...page}
                tabs={navigation.tabs(page.tabs, open)}
                live={{
                    onCardLink(event) {
                        if (page.card)
                            navigation.dialogs.open(
                                event,
                                { card: page.card, tabs: page.tabs },
                                screen,
                            );
                    },
                    cardControls: {
                        onTally(assignment, change, name, href) {
                            changes.send({
                                href,
                                title: `${name} ${change > 0 ? "+1" : "−1"}`,
                                counter: assignment,
                                fields: {
                                    source: "model",
                                    gang: page.values.gang,
                                    model: page.modelKey!,
                                    card_key: storage,
                                    change: String(change),
                                },
                            });
                        },
                        onChoiceVisibility: changes.dismiss,
                        pendingTally: changes.job?.counter,
                        pendingChoice: changes.job?.href,
                    },
                    reading:
                        visit?.reason ??
                        (changes.job ? "card" : undefined) ??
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
                        if (!navigation.pending && !choices.showing)
                            address.current = location.href;
                        locked.current = frozen;
                        if (frozen || visit || changes.job) return;
                        if (values)
                            drafts.set(page.recoveryKey, {
                                groups: page.groups,
                                values,
                            });
                        else drafts.delete(page.recoveryKey);
                    },
                }}
            />
        </ChoiceHost>
    );
}
