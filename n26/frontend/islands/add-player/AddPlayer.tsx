import {
    useCallback,
    useEffect,
    useRef,
    useState,
    type FormEvent,
} from "react";
import {
    Badge,
    Button,
    ButtonLink,
    Dialog,
    Field,
    FormActions,
    Icon,
    SearchBar,
    SectionHeading,
    Stack,
    Text,
    Textarea,
    UserLink,
    type BadgeMark,
} from "../../ui";

type Person = { name: string; href?: string; badge: string | null };
type Player = {
    person: Person;
    state: { label: string; color: "green" | "ink" | "orange" };
    removeHref: string;
};
type Found = { id: string; person: Person; note: string };

export type AddPlayerProps = {
    action: string;
    csrfToken: string;
    query: string;
    badges: Record<string, BadgeMark>;
    players: Player[];
    people: Found[];
    empty: string;
    result: string;
    asking: {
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

/** Read the players island embedded in a full page response. */
export function readPlayerPage(html: string): AddPlayerProps | null {
    const document = new DOMParser().parseFromString(html, "text/html");
    const host = document.querySelector('[data-react-name="add-player"]');
    const id = host?.getAttribute("data-react-props");
    const script = id ? document.getElementById(id) : null;
    if (!script?.textContent) return null;
    try {
        return JSON.parse(script.textContent) as AddPlayerProps;
    } catch {
        return null;
    }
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
    const [applied, setApplied] = useState(props.query);
    const [people, setPeople] = useState(props.people);
    const [result, setResult] = useState(props.result);
    const [badges, setBadges] = useState(props.badges);
    const [players, setPlayers] = useState(props.players);
    const [empty, setEmpty] = useState(props.empty);
    const [asking, setAsking] = useState(props.asking);
    const [note, setNote] = useState("");
    const [pending, setPending] = useState(false);
    const [searching, setSearching] = useState(false);
    const submitting = useRef(false);
    const generation = useRef(0);
    const inflight = useRef(false);
    const flying = useRef<string | null>(null);
    const flyingGeneration = useRef(0);
    const queued = useRef<{
        href: string;
        push: boolean;
        generation: number;
    } | null>(null);
    const skipDebounce = useRef(false);
    const debounce = useRef(0);
    const action = useRef(props.action);
    const navigate = useRef(onNavigate);
    const pump = useRef<() => void>(() => {});
    action.current = props.action;
    navigate.current = onNavigate;

    const enqueue = useCallback((href: string, push: boolean) => {
        const job = { href, push, generation: generation.current };
        // The read already in flight is this same search. A duplicate would
        // only repeat it. A newer generation must still be queued: Enter
        // retires the in-flight read, and dropping the replacement leaves
        // the old results in place.
        if (
            flying.current === href &&
            flyingGeneration.current === job.generation &&
            !queued.current
        ) {
            return;
        }
        queued.current = job;
        pump.current();
    }, []);

    useEffect(() => {
        pump.current = () => {
            if (inflight.current) return;
            const job = queued.current;
            if (!job) return;
            queued.current = null;
            // The name may have changed while this search waited. Starting it
            // under the newer generation would publish the old results, or
            // navigate there if the read failed.
            if (job.generation !== generation.current) {
                if (queued.current) pump.current();
                else setSearching(false);
                return;
            }
            const id = job.generation;
            inflight.current = true;
            flying.current = job.href;
            flyingGeneration.current = id;
            setSearching(true);
            void (async () => {
                try {
                    const response = await fetch(job.href, {
                        credentials: "same-origin",
                    });
                    const page = readPlayerPage(await response.text());
                    if (id !== generation.current) return;
                    if (!response.ok || !page) {
                        navigate.current(job.href);
                        return;
                    }
                    setPeople(page.people);
                    setResult(page.result);
                    setBadges(page.badges);
                    setPlayers(page.players);
                    setEmpty(page.empty);
                    setAsking(page.asking);
                    setApplied(page.query);
                    if (job.push) {
                        const here = `${window.location.pathname}${window.location.search}`;
                        if (here !== job.href)
                            history.pushState(null, "", job.href);
                    }
                } catch {
                    if (id === generation.current) navigate.current(job.href);
                } finally {
                    inflight.current = false;
                    flying.current = null;
                    if (queued.current) pump.current();
                    else setSearching(false);
                }
            })();
        };
    });

    useEffect(() => {
        function restored(event: PageTransitionEvent) {
            if (!event.persisted) return;
            submitting.current = false;
            setPending(false);
        }
        window.addEventListener("pageshow", restored);
        return () => window.removeEventListener("pageshow", restored);
    }, []);

    useEffect(() => {
        function onPop() {
            const href = `${window.location.pathname}${window.location.search}`;
            const next =
                new URLSearchParams(window.location.search).get("q") ?? "";
            skipDebounce.current = true;
            generation.current += 1;
            setQuery(next);
            enqueue(href, false);
        }
        window.addEventListener("popstate", onPop);
        return () => window.removeEventListener("popstate", onPop);
    }, [enqueue]);

    useEffect(() => {
        if (skipDebounce.current) {
            skipDebounce.current = false;
            return;
        }
        const trimmed = query.trim();
        if (trimmed === applied) return;
        // A newer keystroke retires the previous read before its debounce.
        generation.current += 1;
        window.clearTimeout(debounce.current);
        debounce.current = window.setTimeout(() => {
            enqueue(searchHref(action.current, trimmed), true);
        }, 300);
        return () => window.clearTimeout(debounce.current);
    }, [query, applied, enqueue]);

    function searchNow() {
        window.clearTimeout(debounce.current);
        generation.current += 1;
        enqueue(searchHref(action.current, query.trim()), true);
    }

    function onSubmit(event: FormEvent) {
        if (submitting.current) {
            event.preventDefault();
            return;
        }
        submitting.current = true;
        setPending(true);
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
                                onChange={setQuery}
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
                <Dialog
                    title={asking.title}
                    lead={asking.lead}
                    pending={pending}
                    onDismiss={() =>
                        onNavigate(searchHref(props.action, applied))
                    }
                    onSubmit={onSubmit}
                    formProps={{ method: "post", action: props.action }}
                >
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={props.csrfToken}
                    />
                    <input type="hidden" name="user" value={asking.id} />
                    <Field label="Message" htmlFor="invite-message">
                        <Textarea
                            name="message"
                            rows={3}
                            value={note}
                            onChange={(event) => setNote(event.target.value)}
                        />
                    </Field>
                    <FormActions>
                        <ButtonLink
                            href={searchHref(props.action, applied)}
                            variant="ghost"
                        >
                            Cancel
                        </ButtonLink>
                        <Button
                            type="submit"
                            variant="success"
                            busy={pending}
                            disabled={pending}
                        >
                            Send invitation
                        </Button>
                    </FormActions>
                </Dialog>
            )}
        </Stack>
    );
}
