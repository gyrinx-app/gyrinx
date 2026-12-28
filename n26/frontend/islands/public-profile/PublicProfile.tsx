import { useState, useRef, useEffect } from "react";
import {
    PageFrame,
    InlineGroup,
    Stack,
    Button,
    ButtonLink,
    Icon,
    Link,
    MenuButton,
    MenuLink,
    SearchBar,
    SectionHeading,
    Text,
    StatusText,
    Alert,
    Badge,
} from "../../ui";
import { Share } from "../../ui/Share";
import { Pagination, type PaginationData } from "../../ui/Pagination";
import { GangListRow, type GangItem } from "../../ui/RecordListing";
import { ProfileSettings, type Settings } from "./ProfileSettings";
import { ProfilePin } from "./ProfilePin";

type Choice = { label: string; href: string; current: boolean };
type Row = {
    id: string;
    name: string;
    href: string;
    pinKey: string;
    pinned: boolean;
    detail?: string;
    state?: string;
    stars?: number;
};
type Listing = {
    base: string;
    state: { tab: string; category: string; sort: string; q: string };
    groups: { edition: string; items: (Choice & { count: number })[] }[];
    title: string;
    empty: string;
    newHref: string;
    gang: boolean;
    total: number;
    matches: number;
    rows: (Row | (Row & GangItem))[];
    sorts: Choice[];
    pages: PaginationData | null;
    pinUrl: string;
};
export type PublicProfileProps = {
    name: string;
    joined: string;
    staff: boolean;
    badge: string;
    badgeLabel: string;
    bio: string;
    location: string;
    picture: string;
    contacts: { text: string; href: string }[];
    settings: Settings | null;
    shareUrl: string;
    actions: { label: string; href: string }[];
    impersonate: string;
    next: string;
    csrfToken: string;
    listing: Listing;
};

function Contents({ groups }: { groups: Listing["groups"] }) {
    const [open, toggle] = useState(false);
    const trigger = useRef<HTMLButtonElement>(null);
    return (
        <div
            className="md:sticky md:top-16 md:self-start"
            onKeyDown={(event) => {
                if (open && event.key === "Escape") {
                    toggle(false);
                    trigger.current?.focus();
                }
            }}
        >
            <div className="md:hidden">
                <Button
                    ref={trigger}
                    size="sm"
                    variant="ghost"
                    aria-expanded={open}
                    aria-controls="profile-contents"
                    onClick={() => toggle(!open)}
                >
                    <Icon name="menu" />
                    Contents
                    <Icon name="chevron-down" />
                </Button>
            </div>
            <nav
                id="profile-contents"
                aria-label="Profile contents"
                className={
                    open
                        ? "space-y-4 py-3 md:py-0"
                        : "hidden space-y-4 md:block"
                }
            >
                {groups.map((g) => (
                    <div key={g.edition}>
                        <Text variant="supporting-label" className="mb-1 px-3">
                            {g.edition}
                        </Text>
                        {g.items.map((item) => (
                            <Link
                                key={item.href}
                                href={item.href}
                                aria-current={item.current ? "page" : undefined}
                                tone={item.current ? "accent" : "current"}
                                underline="none"
                                className={
                                    "flex w-full items-center justify-between gap-2 border-l-2 px-3 py-2 hover:bg-ink-500/5 " +
                                    (item.current
                                        ? "border-accent bg-accent/10 font-semibold"
                                        : "border-transparent")
                                }
                                trailing={
                                    <Text as="span" variant="supporting">
                                        {item.count}
                                    </Text>
                                }
                            >
                                {item.label}
                            </Link>
                        ))}
                    </div>
                ))}
            </nav>
        </div>
    );
}

function Collection({
    initial,
    csrfToken,
}: {
    initial: Listing;
    csrfToken: string;
}) {
    const [list, setList] = useState(initial);
    const [query, setQuery] = useState(initial.state.q);
    const [failed, fail] = useState(false);
    const pending = query.trim() !== list.state.q;
    const url = new URL(list.base, window.location.origin);
    url.search = new URLSearchParams({
        ...list.state,
        q: query.trim(),
    }).toString();
    const href = url.pathname + url.search;
    useEffect(() => {
        if (!pending) return;
        const controller = new AbortController();
        const timer = window.setTimeout(async () => {
            try {
                const response = await fetch(href, {
                    headers: { Accept: "application/json" },
                    signal: controller.signal,
                });
                if (!response.ok) throw new Error();
                const next: Listing = await response.json();
                if (controller.signal.aborted) return;
                setList(next);
                setQuery(next.state.q);
                window.history.replaceState(window.history.state, "", href);
            } catch {
                if (!controller.signal.aborted) fail(true);
            }
        }, 250);
        return () => {
            window.clearTimeout(timer);
            controller.abort();
        };
    }, [href, pending]);
    return (
        <Stack>
            <div className="flex items-center justify-between gap-2">
                <SectionHeading level={2}>
                    <Text
                        as="span"
                        variant="supporting"
                        className="mr-2 md:hidden"
                    >
                        {list.state.tab.toUpperCase()}
                    </Text>
                    {list.title}
                </SectionHeading>
                {list.newHref && (
                    <ButtonLink size="sm" variant="primary" href={list.newHref}>
                        New
                    </ButtonLink>
                )}
            </div>
            <div className="flex items-center gap-2">
                <div className="min-w-0 flex-1 [&_[role=search]]:max-w-none [&>div]:max-w-none">
                    <SearchBar
                        value={query}
                        onChange={(v) => {
                            fail(false);
                            setQuery(v.slice(0, 200));
                        }}
                        label={
                            list.title === "Campaign Gangs"
                                ? "Search gangs"
                                : "Search " + list.title.toLowerCase()
                        }
                    />
                </div>
                {list.gang && list.total > 1 && (
                    <MenuButton
                        size="sm"
                        label="Sort by"
                        disabled={pending}
                        trigger={
                            <span className="inline-flex items-center gap-1 whitespace-nowrap">
                                {list.sorts.find((s) => s.current)?.label}
                                <Icon name="chevron-down" className="size-4" />
                            </span>
                        }
                    >
                        {list.sorts.map((sort) => (
                            <MenuLink key={sort.href} href={sort.href}>
                                {sort.label}
                                {sort.current && (
                                    <Icon name="check" label="Selected" />
                                )}
                            </MenuLink>
                        ))}
                    </MenuButton>
                )}
            </div>
            {failed ? (
                <Alert tone="error" dismissible={false}>
                    Search failed. <Link href={href}>Retry search</Link>
                </Alert>
            ) : pending ? (
                <StatusText>Searching…</StatusText>
            ) : (
                <>
                    {list.state.q && (
                        <StatusText>
                            {list.matches
                                ? list.matches + " of " + list.total
                                : "No matching " +
                                  list.title.toLowerCase() +
                                  "."}
                        </StatusText>
                    )}
                    {!list.total && <Text variant="muted">{list.empty}</Text>}
                    {list.rows.length > 0 && (
                        <ul className="@container divide-y divide-box-border border-y border-box-border">
                            {list.rows.map((row) => {
                                const pin = row.pinKey ? (
                                    <ProfilePin
                                        actionUrl={list.pinUrl}
                                        csrfToken={csrfToken}
                                        edition={list.state.tab}
                                        recordKey={row.pinKey}
                                        name={row.name}
                                        pinned={row.pinned}
                                    />
                                ) : row.pinned ? (
                                    <Icon
                                        name="pin"
                                        className="size-4 fill-current"
                                        label="Pinned"
                                    />
                                ) : null;
                                return (
                                    <li key={row.id}>
                                        {"models" in row ? (
                                            <GangListRow
                                                layout="profile"
                                                gang={row}
                                                trailing={pin}
                                            />
                                        ) : (
                                            <div className="flex items-center justify-between gap-3 py-3">
                                                <div className="min-w-0">
                                                    <Text variant="name">
                                                        <Link
                                                            href={row.href}
                                                            tone="current"
                                                            className="wrap-anywhere"
                                                        >
                                                            {row.name}
                                                        </Link>
                                                    </Text>
                                                    <Text variant="supporting">
                                                        {[row.detail, row.state]
                                                            .filter(Boolean)
                                                            .join(" · ")}
                                                    </Text>
                                                </div>
                                                <div className="flex items-center gap-2">
                                                    {row.stars !==
                                                        undefined && (
                                                        <Text
                                                            variant="supporting"
                                                            className="flex items-center gap-1"
                                                        >
                                                            <Icon
                                                                name="star"
                                                                label="Stars"
                                                            />
                                                            {row.stars}
                                                        </Text>
                                                    )}
                                                    {pin}
                                                </div>
                                            </div>
                                        )}
                                    </li>
                                );
                            })}
                        </ul>
                    )}
                    {list.pages && <Pagination pages={list.pages} />}
                </>
            )}
        </Stack>
    );
}

export function PublicProfile(p: PublicProfileProps) {
    const [editing, edit] = useState<"photo" | "settings" | null>(null);
    useEffect(() => {
        function restore(event: PageTransitionEvent) {
            if (event.persisted && p.settings) window.location.reload();
        }
        window.addEventListener("pageshow", restore);
        return () => window.removeEventListener("pageshow", restore);
    }, [p.settings]);
    const avatar = p.picture ? (
        <img
            src={p.picture}
            alt={p.name}
            className="size-14 rounded-full object-cover sm:size-18"
        />
    ) : (
        <span className="grid size-14 place-items-center rounded-full bg-ink-100 sm:size-18 dark:bg-ink-800">
            <Icon name="circle-user" className="size-7" />
        </span>
    );
    return (
        <div className="max-w-5xl space-y-4">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                {p.settings ? (
                    <Button
                        variant="ghost"
                        compact
                        aria-label="Edit profile picture"
                        onClick={() => edit("photo")}
                    >
                        {avatar}
                    </Button>
                ) : (
                    avatar
                )}
                <div className="min-w-0 flex-1 basis-3/5">
                    <PageFrame
                        breadcrumb={null}
                        title={<span className="wrap-anywhere">{p.name}</span>}
                        mark={
                            p.badge ? (
                                <span
                                    className="n26-icon-inline [--n26-icon-size:1em]"
                                    role="img"
                                    aria-label={p.badgeLabel}
                                    title={p.badgeLabel}
                                >
                                    <img src={p.badge} alt="" />
                                </span>
                            ) : undefined
                        }
                        className="space-y-1"
                    >
                        <Text
                            variant="supporting"
                            className="flex flex-wrap items-center gap-x-2"
                        >
                            Joined {p.joined}{" "}
                            {p.staff && <Badge color="green">Staff</Badge>}
                            {p.location && (
                                <span className="inline-flex items-center gap-1 wrap-anywhere">
                                    <Icon
                                        name="map-pin"
                                        className="size-4 shrink-0"
                                        label="Location"
                                    />
                                    {p.location}
                                </span>
                            )}
                        </Text>
                    </PageFrame>
                </div>
                <InlineGroup>
                    <Share
                        url={p.shareUrl}
                        message="Profile link copied."
                        size="sm"
                        variant="ghost"
                        compact={false}
                    />
                    {p.settings && (
                        <Button
                            size="sm"
                            variant="ghost"
                            aria-label="Profile settings"
                            onClick={() => edit("settings")}
                        >
                            <Icon name="cog" className="size-5" />
                        </Button>
                    )}
                    {p.actions.map((a) => (
                        <ButtonLink
                            key={a.href}
                            href={a.href}
                            size="sm"
                            variant="primary"
                        >
                            {a.label}
                        </ButtonLink>
                    ))}
                    {p.impersonate && (
                        <form method="post" action={p.impersonate}>
                            <input
                                type="hidden"
                                name="csrfmiddlewaretoken"
                                value={p.csrfToken}
                            />
                            <input type="hidden" name="next" value={p.next} />
                            <Button type="submit" size="sm" variant="danger">
                                Impersonate this user
                            </Button>
                        </form>
                    )}
                </InlineGroup>
            </div>
            {p.bio && (
                <Text
                    variant="body"
                    className="whitespace-pre-wrap wrap-anywhere"
                >
                    {p.bio}
                </Text>
            )}
            {p.contacts.length > 0 && (
                <ul
                    className="flex flex-wrap gap-x-4 gap-y-1"
                    aria-label="Social links"
                >
                    {p.contacts.map((c, i) => (
                        <li key={i} className="min-w-0 wrap-anywhere">
                            <Text variant="small">
                                {c.href ? (
                                    <Link
                                        href={c.href}
                                        rel="nofollow ugc noopener noreferrer"
                                    >
                                        {c.text}
                                    </Link>
                                ) : (
                                    c.text
                                )}
                            </Text>
                        </li>
                    ))}
                </ul>
            )}
            <div className="grid gap-2 border-t border-box-border pt-2 md:grid-cols-[13rem_minmax(0,1fr)] md:gap-7 md:pt-5">
                <Contents groups={p.listing.groups} />
                <Collection initial={p.listing} csrfToken={p.csrfToken} />
            </div>
            {editing && p.settings && (
                <ProfileSettings
                    settings={p.settings}
                    picture={p.picture}
                    csrfToken={p.csrfToken}
                    photo={editing === "photo"}
                    onDismiss={() => edit(null)}
                />
            )}
        </div>
    );
}
