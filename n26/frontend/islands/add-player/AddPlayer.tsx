import { useEffect, useRef, useState, type FormEvent } from "react";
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
    const [note, setNote] = useState("");
    const [pending, setPending] = useState(false);
    const submitting = useRef(false);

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
        const trimmed = query.trim();
        if (trimmed === props.query) return;
        const timer = window.setTimeout(() => {
            onNavigate(searchHref(props.action, trimmed));
        }, 300);
        return () => window.clearTimeout(timer);
    }, [query, props.query, props.action, onNavigate]);

    function searchNow() {
        onNavigate(searchHref(props.action, query));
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
                    {props.players.length > 0 ? (
                        <ul className="flex flex-col">
                            {props.players.map((player) => (
                                <li
                                    key={player.removeHref}
                                    className="flex items-center gap-3 border-b border-box-border/50 py-2 last:border-b-0"
                                >
                                    <span className="min-w-0 flex-1">
                                        <Named
                                            person={player.person}
                                            badges={props.badges}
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
                        <Text variant="supporting">{props.empty}</Text>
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
                            onClick={searchNow}
                        >
                            Search
                        </Button>
                    </div>
                    {props.people.length > 0 ? (
                        <ul className="flex flex-col">
                            {props.people.map((person) => (
                                <li
                                    key={person.id}
                                    className="flex items-center gap-3 border-b border-box-border/50 py-2 last:border-b-0"
                                >
                                    <span className="min-w-0 flex-1">
                                        <Named
                                            person={person.person}
                                            badges={props.badges}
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
                                                props.query,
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
                        <Text variant="supporting">{props.result}</Text>
                    )}
                </Stack>
            </section>
            {props.asking && (
                <Dialog
                    title={props.asking.title}
                    lead={props.asking.lead}
                    pending={pending}
                    onDismiss={() =>
                        onNavigate(searchHref(props.action, props.query))
                    }
                    onSubmit={onSubmit}
                    formProps={{ method: "post", action: props.action }}
                >
                    <input
                        type="hidden"
                        name="csrfmiddlewaretoken"
                        value={props.csrfToken}
                    />
                    <input type="hidden" name="user" value={props.asking.id} />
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
                            href={searchHref(props.action, props.query)}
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
