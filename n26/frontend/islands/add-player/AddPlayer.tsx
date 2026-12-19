import {
    useCallback,
    useEffect,
    useRef,
    useState,
    type MouseEvent,
} from "react";
import {
    Badge,
    Button,
    ButtonLink,
    Dialog,
    Field,
    FormSection,
    useWorkflowForm,
    type WorkflowResult,
    Icon,
    SearchBar,
    SectionHeading,
    Stack,
    Text,
    StatusText,
    showSuccessToast,
    Textarea,
    UserLink,
    type BadgeMark,
} from "../../ui";

import { fieldErrors } from "../../http/command";
import { CommandActions } from "../../ui/CommandFormPage";
import {
    CommandConfirmation,
    type ConfirmActionProps,
} from "../../ui/Confirmation";

type Person = { name: string; href?: string; badge: string | null };
type Player = {
    id: string;
    person: Person;
    state: { label: string; color: "green" | "ink" | "orange" };
    removeHref: string;
};
type Found = { id: string; person: Person; note: string };

export type AddPlayerProps = {
    action: string;
    viewer: string;
    csrfToken: string;
    query: string;
    badges: Record<string, BadgeMark>;
    players: Player[];
    people: Found[];
    empty: string;
    result: string;
    removing:
        | (ConfirmActionProps & {
              command: NonNullable<ConfirmActionProps["command"]>;
          })
        | null;
    asking: {
        requestKey: string;
        id: string;
        name: string;
        title: string;
        lead: string;
    } | null;
    onNavigate?: (href: string) => void;
};

export function searchHref(action: string, query: string) {
    const trimmed = query.trim();
    if (!trimmed) return action;
    return `${action}?${new URLSearchParams({ q: trimmed })}`;
}

export function inviteHref(action: string, query: string, userId: string) {
    const params = new URLSearchParams();
    const trimmed = query.trim();
    if (trimmed) params.set("q", trimmed);
    params.set("invite", userId);
    return `${action}?${params}`;
}

function isRoster(
    value: unknown,
    action: string,
    viewer: string,
): value is AddPlayerProps {
    if (!value || typeof value !== "object") return false;
    const page = value as Partial<AddPlayerProps>;
    return (
        page.action === action &&
        page.viewer === viewer &&
        typeof page.csrfToken === "string" &&
        typeof page.query === "string" &&
        Array.isArray(page.players) &&
        Array.isArray(page.people) &&
        !!page.badges &&
        typeof page.result === "string" &&
        typeof page.empty === "string"
    );
}

function Invitation({
    page,
    asking,
    onDismiss,
    onUpdated,
    onReview,
    onPending,
}: {
    page: AddPlayerProps;
    asking: NonNullable<AddPlayerProps["asking"]>;
    onDismiss: () => void;
    onUpdated: (data: Record<string, unknown>) => boolean;
    onReview: () => void;
    onPending: (value: boolean) => void;
}) {
    const workflow = useWorkflowForm({
        values: {
            request_key: asking.requestKey,
            user: asking.id,
            message: "",
        },
        errors: {},
        csrfToken: page.csrfToken,
        onPending,
        commandHref: searchHref(page.action, page.query),
        recoveryKey: `n26:invite:${page.viewer}:${page.action}:${asking.id}`,
        interpret(status, data): WorkflowResult | null {
            if ((status === 422 || status === 409) && fieldErrors(data.errors))
                return {
                    kind: status === 409 ? "conflict" : "invalid",
                    errors: data.errors,
                };
            if (
                status === 200 &&
                data.requestKey === workflow.values.request_key &&
                onUpdated(data)
            )
                return { kind: "updated" };
            return null;
        },
    });
    const { values } = workflow;
    return (
        <Dialog
            title={asking.title}
            lead={asking.lead}
            pending={workflow.pending}
            onDismiss={onDismiss}
            onSubmit={workflow.save}
            formProps={{ method: "post", action: page.action }}
        >
            <input
                type="hidden"
                name="csrfmiddlewaretoken"
                value={page.csrfToken}
            />
            <input
                type="hidden"
                name="request_key"
                value={values.request_key}
            />
            <input type="hidden" name="user" value={values.user} />
            <FormSection boxed>
                <Field
                    label="Message"
                    htmlFor="invite-message"
                    description="Optional. Sent with the invitation."
                    errors={workflow.errors.message}
                >
                    <Textarea
                        name="message"
                        rows={3}
                        value={values.message}
                        disabled={workflow.frozen}
                        onChange={(event) => {
                            workflow.clearFieldError("message");
                            workflow.setValues({
                                ...values,
                                message: event.target.value,
                            });
                        }}
                    />
                </Field>
            </FormSection>
            <CommandActions
                workflow={workflow}
                inlineFields={["message"]}
                onDismiss={onDismiss}
                cancelUrl={searchHref(page.action, page.query)}
                onReview={
                    workflow.conflicted
                        ? () => workflow.review(onReview)
                        : undefined
                }
                submitLabel={
                    workflow.conflicted
                        ? "Review changes"
                        : workflow.uncertain
                          ? "Retry save"
                          : "Send invitation"
                }
            />
        </Dialog>
    );
}

function Named({
    person,
    badges,
}: {
    person: Person;
    badges: AddPlayerProps["badges"];
}) {
    return (
        <UserLink
            name={person.name}
            href={person.href}
            badge={person.badge ? badges[person.badge] : null}
        />
    );
}

export function AddPlayer({
    onNavigate = (href) => window.location.assign(href),
    ...props
}: AddPlayerProps) {
    const [query, setQuery] = useState(props.query);
    const [page, setPage] = useState(props);
    const {
        query: applied,
        people,
        result,
        badges,
        players,
        empty,
        asking,
        removing,
    } = page;
    const [notice, setNotice] = useState("");
    const [searching, setSearching] = useState(false);
    const submitting = useRef(false);
    const dialogUrl = useRef(location.href);
    const returning = useRef("");
    const search = useRef<HTMLDivElement>(null);
    const returnToSearch = useRef(false);
    useEffect(() => {
        if (returnToSearch.current) {
            returnToSearch.current = false;
            search.current?.querySelector("input")?.focus();
        }
    }, [page]);

    const generation = useRef(0);
    type Read = { href: string; push: boolean; generation: number };
    const inflight = useRef(false);
    const queued = useRef<Read | null>(null);
    const debounce = useRef(0);
    const navigate = useRef(onNavigate);
    navigate.current = onNavigate;

    // Run one read at a time. A keystroke, history change or command retires
    // older results immediately, including failures and queued requests.
    const enqueue = useCallback(
        (href: string, push: boolean) => {
            queued.current = { href, push, generation: generation.current };
            if (inflight.current) return;
            inflight.current = true;
            setSearching(true);
            async function read(job: Read) {
                try {
                    const response = await fetch(job.href, {
                        credentials: "same-origin",
                        headers: { Accept: "application/json" },
                    });
                    const result: unknown = await response.json();
                    if (job.generation !== generation.current) return;
                    if (
                        !response.ok ||
                        !isRoster(result, props.action, props.viewer)
                    ) {
                        navigate.current(job.href);
                        return;
                    }
                    setPage(result);
                    const params = new URL(job.href, location.href)
                        .searchParams;
                    const missing = params.has("remove") && !result.removing;
                    const gone = params.has("invite") && !result.asking;
                    returnToSearch.current = missing || gone;
                    setNotice(
                        missing
                            ? "This player is no longer in the campaign."
                            : gone
                              ? "That account is no longer available."
                              : "",
                    );
                    const here = location.pathname + location.search;
                    if (job.push && here !== job.href)
                        history.pushState(
                            result.asking || result.removing
                                ? { players: here }
                                : null,
                            "",
                            job.href,
                        );
                    dialogUrl.current = location.href;
                } catch {
                    if (job.generation === generation.current)
                        navigate.current(job.href);
                }
            }
            async function drain() {
                while (queued.current) {
                    const job = queued.current;
                    queued.current = null;
                    if (job.generation === generation.current) await read(job);
                }
                inflight.current = false;
                setSearching(false);
            }
            void drain();
        },
        [props.action, props.viewer],
    );

    useEffect(() => {
        function onPop() {
            const href = location.pathname + location.search;
            if (submitting.current) {
                history.pushState({ players: href }, "", dialogUrl.current);
                return;
            }
            const handled = returning.current === href;
            returning.current = "";
            if (handled) return;
            setPage((current) => ({
                ...current,
                asking: null,
                removing: null,
            }));
            window.clearTimeout(debounce.current);
            const next =
                new URLSearchParams(window.location.search).get("q") ?? "";
            generation.current += 1;
            setQuery(next);
            enqueue(href, false);
        }
        window.addEventListener("popstate", onPop);
        return () => {
            window.removeEventListener("popstate", onPop);
            window.clearTimeout(debounce.current);
            generation.current++;
            queued.current = null;
        };
    }, [enqueue]);

    function change(value: string) {
        setQuery(value);
        setNotice("");
        // Retire older results immediately, including when clearing the field.
        generation.current++;
        window.clearTimeout(debounce.current);
        const trimmed = value.trim();
        if (trimmed === applied) return;
        debounce.current = window.setTimeout(
            () => enqueue(searchHref(props.action, trimmed), true),
            300,
        );
    }

    function searchNow() {
        window.clearTimeout(debounce.current);
        generation.current += 1;
        enqueue(searchHref(props.action, query.trim()), true);
    }

    function open(event: MouseEvent<HTMLAnchorElement>, href: string) {
        if (
            event.button ||
            event.ctrlKey ||
            event.metaKey ||
            event.shiftKey ||
            event.altKey ||
            event.defaultPrevented
        )
            return;
        event.preventDefault();
        window.clearTimeout(debounce.current);
        generation.current++;
        setQuery(applied);
        enqueue(href, true);
    }
    function close(next: AddPlayerProps) {
        generation.current++;
        queued.current = null;
        setPage({ ...next, asking: null, removing: null });
        setNotice("");
        const href = searchHref(next.action, next.query);
        if (history.state?.players === href) {
            returning.current = href;
            history.back();
        } else history.replaceState(null, "", href);
    }
    function onUpdated(data: Record<string, unknown>) {
        if (
            !isRoster(data.roster, props.action, props.viewer) ||
            data.roster.query !== applied ||
            typeof data.notice !== "string"
        )
            return false;
        returnToSearch.current = true;
        close(data.roster);
        showSuccessToast(data.notice);
        return true;
    }
    function onReview() {
        generation.current++;
        enqueue(location.pathname + location.search, false);
    }
    function onPending(value: boolean) {
        submitting.current = value;
    }
    function onDismiss() {
        close(page);
    }

    return (
        <Stack spacing="page">
            <section>
                <Stack spacing="compact">
                    <SectionHeading level={2} variant="supporting-label">
                        In this campaign
                    </SectionHeading>
                    {players.length > 0 ? (
                        <ul className="flex flex-col">
                            {players.map((player) => (
                                <li
                                    key={player.removeHref}
                                    className="flex items-center gap-3 border-b border-box-border/50 py-2 last:border-b-0"
                                >
                                    <span className="min-w-0 flex-1">
                                        <Named
                                            person={player.person}
                                            badges={badges}
                                        />
                                    </span>
                                    <Badge color={player.state.color}>
                                        {player.state.label}
                                    </Badge>
                                    <ButtonLink
                                        href={player.removeHref}
                                        onClick={(event) => {
                                            const params =
                                                new URLSearchParams();
                                            if (applied)
                                                params.set("q", applied);
                                            params.set("remove", player.id);
                                            open(
                                                event,
                                                `${page.action}?${params}`,
                                            );
                                        }}
                                        size="sm"
                                        variant="ghost"
                                        className="shrink-0"
                                        aria-label={`Remove ${player.person.name}`}
                                        title={`Remove ${player.person.name}`}
                                    >
                                        <span className="n26-icon-only">
                                            <Icon name="x" className="size-4" />
                                        </span>
                                    </ButtonLink>
                                </li>
                            ))}
                        </ul>
                    ) : (
                        <Text variant="supporting">{empty}</Text>
                    )}
                </Stack>
            </section>
            <section>
                <Stack spacing="standard">
                    <SectionHeading level={2} variant="supporting-label">
                        Invite somebody
                    </SectionHeading>
                    <div
                        className="flex w-full max-w-xl items-center gap-2"
                        ref={search}
                        onKeyDown={(event) => {
                            if (event.key !== "Enter") return;
                            if (!(event.target instanceof HTMLInputElement))
                                return;
                            searchNow();
                        }}
                    >
                        <div className="min-w-0 flex-1">
                            <SearchBar
                                value={query}
                                onChange={change}
                                label="Search by username"
                            />
                        </div>
                        <Button
                            type="button"
                            variant="primary"
                            className="shrink-0"
                            busy={searching}
                            onClick={searchNow}
                        >
                            Search
                        </Button>
                    </div>
                    {notice && <StatusText>{notice}</StatusText>}
                    {people.length > 0 ? (
                        <ul className="flex flex-col">
                            {people.map((person) => (
                                <li
                                    key={person.id}
                                    className="flex items-center gap-3 border-b border-box-border/50 py-2 last:border-b-0"
                                >
                                    <span className="min-w-0 flex-1">
                                        <Named
                                            person={person.person}
                                            badges={badges}
                                        />
                                    </span>
                                    {person.note ? (
                                        <Text variant="supporting">
                                            {person.note}
                                        </Text>
                                    ) : (
                                        <ButtonLink
                                            onClick={(event) =>
                                                open(
                                                    event,
                                                    inviteHref(
                                                        page.action,
                                                        applied,
                                                        person.id,
                                                    ),
                                                )
                                            }
                                            href={inviteHref(
                                                props.action,
                                                applied,
                                                person.id,
                                            )}
                                            size="sm"
                                            variant="primary"
                                            className="shrink-0"
                                        >
                                            Invite
                                        </ButtonLink>
                                    )}
                                </li>
                            ))}
                        </ul>
                    ) : (
                        <Text variant="supporting">{result}</Text>
                    )}
                </Stack>
            </section>
            {asking && (
                <Invitation
                    key={asking.requestKey}
                    page={page}
                    asking={asking}
                    onDismiss={onDismiss}
                    onUpdated={onUpdated}
                    onReview={onReview}
                    onPending={onPending}
                />
            )}
            {removing && (
                <CommandConfirmation
                    key={removing.command.requestKey}
                    page={removing}
                    command={removing.command}
                    dialog={{
                        href: `${removing.action}?${new URLSearchParams({ roster: "1", q: applied })}`,
                        onDismiss,
                        onUpdated,
                        onReview,
                        onPending,
                    }}
                />
            )}
        </Stack>
    );
}
