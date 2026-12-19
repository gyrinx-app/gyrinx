import { useEffect, useId, useRef, useState, type MouseEvent } from "react";
import {
    Alert,
    showSuccessToast,
    Button,
    ButtonLink,
    Dialog,
    FormActions,
    FormSection,
    Link,
    SectionHeading,
    SplitRow,
    Stack,
    StatusText,
    Text,
} from "../../ui";
import {
    CommandConfirmation,
    ConfirmationBody,
    type ConfirmActionProps,
} from "../../ui/Confirmation";
import {
    AdditionWorkflow,
    type CampaignAdditionProps,
} from "../../campaign-settings/CampaignAddition";

type Definition = { id: string; name: string; archive_href?: string };
type Kind = "counter" | "label";
export type Settings = {
    kind: "settings";
    action: string;
    viewer: string;
    counters: (Definition & { opening: number })[];
    labels: (Definition & { options: string[] })[];
    shared: string;
    archived: { id: string; kind: Kind; name: string; href: string }[];
    label: Extract<CampaignAdditionProps, { kind: "label" }>;
    counter: Extract<CampaignAdditionProps, { kind: "counter" }>;
};

function matches(data: unknown, initial: Settings): data is Settings {
    const page = data as Settings | undefined;
    return (
        page?.kind === "settings" &&
        page.action === initial.action &&
        page.viewer === initial.viewer &&
        Array.isArray(page.counters) &&
        Array.isArray(page.labels) &&
        Array.isArray(page.archived) &&
        page.counter?.action === initial.counter.action &&
        page.label?.action === initial.label.action &&
        !!page.counter.requestKey &&
        !!page.label.requestKey
    );
}

const keys = ["add", "archive", "unarchive"] as const;
function currentAction() {
    const query = new URLSearchParams(location.search);
    for (const key of keys) {
        const id = query.get(key);
        if (id) return key + "=" + id;
    }
    return "";
}

function hrefFor(action: string) {
    const url = new URL(location.href);
    for (const key of keys) url.searchParams.delete(key);
    if (action) {
        const [key, id] = action.split("=");
        url.searchParams.set(key, id);
    }
    return url;
}

export function CampaignSettings(
    initial: Settings & { onPending?: (pending: boolean) => void },
) {
    const [settings, setSettings] = useState(initial);
    const [action, setAction] = useState(currentAction);
    const [confirmation, setConfirmation] = useState<ConfirmActionProps | null>(
        null,
    );
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [revision, setRevision] = useState(0);
    const submitting = useRef(false);
    const [verb, id] = action.split("=");
    const focusPrefix = useId() + "-addition-";
    const returnFocusId = focusPrefix + id;
    const create =
        verb === "add" && (id === "counter" || id === "label")
            ? settings[id]
            : null;
    const href =
        verb === "archive"
            ? [...settings.counters, ...settings.labels].find(
                  (item) => item.id === id,
              )?.archive_href
            : verb === "unarchive"
              ? settings.archived.find((item) => item.id === id)?.href
              : undefined;
    function change(next: string) {
        setAction(next);
        setConfirmation(null);
        setError("");
        setNotice("");
    }
    function open(event: MouseEvent<HTMLAnchorElement>, next: string) {
        if (
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey ||
            event.button
        )
            return;
        event.preventDefault();
        if (submitting.current) return;
        history.pushState(history.state, "", hrefFor(next));
        change(next);
    }
    function close() {
        history.replaceState(history.state, "", hrefFor(""));
        change("");
    }
    useEffect(() => {
        function restore() {
            if (submitting.current) {
                history.replaceState(history.state, "", hrefFor(action));
                return;
            }
            if (currentAction() !== action) change(currentAction());
        }
        window.addEventListener("popstate", restore);
        return () => window.removeEventListener("popstate", restore);
    }, [action]);

    useEffect(() => {
        if (!action || create) return;
        const controller = new AbortController();
        async function load() {
            try {
                if (!href) throw new Error();
                const response = await fetch(href, {
                    headers: { Accept: "application/json" },
                    cache: "no-store",
                    redirect: "error",
                    signal: controller.signal,
                });
                if (!response.ok) throw new Error();
                const page = await response.json();
                if (
                    page?.action !== href ||
                    page.cancelUrl !== settings.action ||
                    (page.submitLabel &&
                        (!page.command?.requestKey ||
                            page.command.viewer !== settings.viewer))
                )
                    throw new Error();
                if (!controller.signal.aborted) setConfirmation(page);
            } catch {
                if (!controller.signal.aborted)
                    setError(
                        "Could not load these details. Check the latest counters and labels.",
                    );
            }
        }
        void load();
        return () => controller.abort();
    }, [action, create, href, settings.action, settings.viewer, revision]);

    async function review() {
        if (submitting.current) return;
        submitting.current = true;
        setError("");
        setConfirmation(null);
        try {
            const response = await fetch(settings.action, {
                headers: { Accept: "application/json" },
                cache: "no-store",
                redirect: "error",
            });
            if (!response.ok) throw new Error();
            const page: unknown = await response.json();
            if (!matches(page, initial)) throw new Error();
            setSettings(page);
            if (
                !create &&
                !(verb === "archive"
                    ? [...page.counters, ...page.labels].some(
                          (item) => item.id === id && item.archive_href,
                      )
                    : page.archived.some((item) => item.id === id))
            ) {
                close();
                setNotice(
                    "The settings have changed. Check the latest counters and labels.",
                );
            } else setRevision((n) => n + 1);
        } catch {
            setError("Could not load the latest settings. Try again.");
        } finally {
            submitting.current = false;
        }
    }
    const dialog = {
        returnFocusId,
        onPending: (value: boolean) => {
            submitting.current = value;
            initial.onPending?.(value);
        },
        onDismiss: () => {
            if (!submitting.current) close();
        },
        onReview: review,
        onUpdated: (data: Record<string, unknown>) => {
            if (
                !matches(data.settings, initial) ||
                typeof data.notice !== "string"
            )
                return false;
            setSettings(data.settings);
            close();
            showSuccessToast(data.notice);
            return true;
        },
    };

    function active(kind: Kind) {
        const items = kind === "counter" ? settings.counters : settings.labels;
        return (
            <FormSection boxed>
                <SplitRow>
                    <SectionHeading level={2}>
                        {kind === "counter" ? "Counters" : "Labels"}
                    </SectionHeading>
                    <ButtonLink
                        size="sm"
                        variant="primary"
                        href={settings[kind].action}
                        onClick={(event) => open(event, "add=" + kind)}
                    >
                        {settings[kind].submitLabel}
                    </ButtonLink>
                </SplitRow>
                {items.length ? (
                    <ul className="divide-y divide-box-border">
                        {items.map((item) => (
                            <li
                                key={item.id}
                                className="py-3 first:pt-0 last:pb-0"
                            >
                                <SplitRow>
                                    <div className="min-w-0 break-words">
                                        <Text variant="small">{item.name}</Text>
                                        <Text variant="supporting">
                                            {"opening" in item
                                                ? "Starting value " +
                                                  item.opening
                                                : item.options.join(" · ")}
                                        </Text>
                                    </div>
                                    {archive(item)}
                                </SplitRow>
                            </li>
                        ))}
                    </ul>
                ) : (
                    <Text variant="supporting">
                        {kind === "counter"
                            ? "No campaign counters."
                            : "No campaign labels."}
                    </Text>
                )}
            </FormSection>
        );
    }

    function archive(item: Definition) {
        return item.archive_href ? (
            <Link
                id={focusPrefix + item.id}
                href={item.archive_href}
                aria-label={"Archive " + item.name}
                onClick={(event) => open(event, "archive=" + item.id)}
            >
                Archive
            </Link>
        ) : null;
    }

    return (
        <Stack spacing="roomy">
            {notice && (
                <Alert tone="warning" dismissible={false}>
                    {notice}
                </Alert>
            )}
            {active("counter")}
            {active("label")}
            {settings.shared && (
                <Text variant="supporting">{settings.shared}</Text>
            )}
            {settings.archived.length > 0 && (
                <FormSection boxed title="Archived">
                    <ul className="divide-y divide-box-border">
                        {settings.archived.map((item) => (
                            <li
                                key={item.id}
                                className="py-3 first:pt-0 last:pb-0"
                            >
                                <SplitRow>
                                    <Text
                                        variant="small"
                                        className="min-w-0 break-words"
                                    >
                                        {item.name}{" "}
                                        <Text as="span" variant="supporting">
                                            {item.kind}
                                        </Text>
                                    </Text>
                                    <Link
                                        id={focusPrefix + item.id}
                                        href={item.href}
                                        aria-label={"Unarchive " + item.name}
                                        onClick={(event) =>
                                            open(event, "unarchive=" + item.id)
                                        }
                                    >
                                        Unarchive
                                    </Link>
                                </SplitRow>
                            </li>
                        ))}
                    </ul>
                </FormSection>
            )}
            {error || (action && !create && !confirmation) ? (
                <Dialog
                    title="Counters and labels"
                    returnFocusId={returnFocusId}
                    onSubmit={(event) => event.preventDefault()}
                    onDismiss={dialog.onDismiss}
                >
                    {error ? (
                        <Alert tone="warning" dismissible={false}>
                            {error}
                        </Alert>
                    ) : (
                        <StatusText>Loading details…</StatusText>
                    )}
                    <FormActions>
                        <Button variant="ghost" onClick={dialog.onDismiss}>
                            Cancel
                        </Button>
                        {error && (
                            <Button variant="primary" onClick={review}>
                                Review settings
                            </Button>
                        )}
                    </FormActions>
                </Dialog>
            ) : create ? (
                <AdditionWorkflow
                    key={create.requestKey}
                    {...create}
                    dialog={dialog}
                />
            ) : confirmation?.command ? (
                <CommandConfirmation
                    key={confirmation.command.requestKey}
                    page={confirmation}
                    command={confirmation.command}
                    dialog={{
                        ...dialog,
                        href: confirmation.action + "?settings=1",
                    }}
                />
            ) : confirmation ? (
                <Dialog
                    title={confirmation.title}
                    returnFocusId={returnFocusId}
                    onSubmit={(event) => event.preventDefault()}
                    onDismiss={dialog.onDismiss}
                >
                    <ConfirmationBody props={confirmation} />
                    <FormActions>
                        <Button variant="ghost" onClick={dialog.onDismiss}>
                            {confirmation.cancelLabel}
                        </Button>
                    </FormActions>
                </Dialog>
            ) : null}
        </Stack>
    );
}
