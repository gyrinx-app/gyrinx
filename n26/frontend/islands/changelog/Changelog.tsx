import {
    useLayoutEffect,
    useRef,
    type ComponentProps,
    type MouseEvent,
} from "react";
import {
    Badge,
    BadgeLink,
    Breadcrumbs,
    Link,
    PageFrame,
    RichText,
    SectionHeading,
    Text,
    changelogRecipe,
    navlistSidebarRecipe,
    type RichTextNode,
} from "../../ui";

// Same session keys as the Cotton navlist, so the menu keeps its place
// when a reader moves between the index and an entry.
const SCROLL_KEY = "n26-changelog";

export type ChangelogTag = {
    name: string;
    href: string;
    color: string;
};

export type ChangelogFilter = ChangelogTag & { current: boolean };

export type ChangelogEntrySummary = {
    id: string;
    title: string;
    date: string;
    href: string;
    tags: ChangelogTag[];
    body: RichTextNode[];
};

export type ChangelogSidebarItem = {
    flairs: Array<{
        text: string;
        colour: ComponentProps<typeof Badge>["color"];
        pulse: boolean;
    }>;
    title: string;
    date: string;
    href: string;
    current: boolean;
};

export type ChangelogProps = {
    kind: "index" | "entry";
    title: string;
    lead: string;
    leadDate: string;
    breadcrumb: Array<{ label: string; href?: string }> | null;
    filters: ChangelogFilter[];
    empty: string;
    entries: ChangelogEntrySummary[];
    body: RichTextNode[];
    tags: ChangelogTag[];
    sidebar: ChangelogSidebarItem[];
};

function storedScroll(key: string) {
    try {
        return sessionStorage.getItem(key);
    } catch {
        return null;
    }
}

function writeScroll(key: string, value: string) {
    try {
        sessionStorage.setItem(key, value);
    } catch {
        // Blocked storage throws. The menu still works from the top.
    }
}

function forgetScroll(key: string) {
    try {
        sessionStorage.removeItem(key);
    } catch {
        // Same blocked-storage case as writeScroll.
    }
}

function rememberScroll(
    event: MouseEvent<HTMLElement>,
    nav: HTMLElement | null,
) {
    const target = event.target;
    if (!nav || !(target instanceof Element) || !target.closest("a")) return;
    writeScroll(`cotton-navlist:${SCROLL_KEY}`, String(nav.scrollTop));
    writeScroll(`cotton-navlist-armed:${SCROLL_KEY}`, "1");
}

function ChangelogSidebar({ items }: { items: ChangelogSidebarItem[] }) {
    const ref = useRef<HTMLElement>(null);
    useLayoutEffect(() => {
        const nav = ref.current;
        if (!nav) return;
        const armed = `cotton-navlist-armed:${SCROLL_KEY}`;
        if (!storedScroll(armed)) return;
        nav.scrollTop = Number(
            storedScroll(`cotton-navlist:${SCROLL_KEY}`) || 0,
        );
        forgetScroll(armed);
    }, []);
    return (
        <aside className="hidden lg:block">
            <nav
                ref={ref}
                aria-label="Changelog entries"
                data-navlist=""
                className={`${navlistSidebarRecipe.nav} sticky top-24 max-h-[70vh] overflow-y-auto divide-y divide-box-border`}
                onClick={(event) => rememberScroll(event, ref.current)}
            >
                {items.map((item) => (
                    <a
                        key={item.href}
                        href={item.href}
                        aria-current={item.current ? "page" : undefined}
                        className={
                            item.current
                                ? navlistSidebarRecipe.current
                                : navlistSidebarRecipe.item
                        }
                    >
                        <span className={navlistSidebarRecipe.label}>
                            <span className="flex min-w-0 flex-col">
                                <span className="flex flex-wrap items-center gap-x-3.5 gap-y-1">
                                    <span>{item.title}</span>
                                    {item.flairs.length > 0 && (
                                        <span className="n26-changelog-flairs -ml-1.5 inline-flex max-w-full items-center gap-2">
                                            {item.flairs.map((flair, index) => (
                                                <span
                                                    key={index}
                                                    className={
                                                        flair.pulse
                                                            ? "inline-flex min-w-0 rounded-control n26-changelog-flair-pulse"
                                                            : "inline-flex min-w-0 rounded-control"
                                                    }
                                                >
                                                    <Badge color={flair.colour}>
                                                        {flair.text}
                                                    </Badge>
                                                </span>
                                            ))}
                                        </span>
                                    )}
                                </span>
                                <Text as="span" variant="caption">
                                    {item.date}
                                </Text>
                            </span>
                        </span>
                    </a>
                ))}
            </nav>
        </aside>
    );
}

function EntryTags({ tags }: { tags: ChangelogTag[] }) {
    if (!tags.length) return null;
    return (
        <div className={changelogRecipe.tags}>
            {tags.map((tag) => (
                <BadgeLink
                    key={tag.href}
                    href={tag.href}
                    color={tag.color}
                    solid
                >
                    {tag.name}
                </BadgeLink>
            ))}
        </div>
    );
}

function Summary({ entry }: { entry: ChangelogEntrySummary }) {
    return (
        <div className={changelogRecipe.entry}>
            <div className={changelogRecipe.row}>
                <SectionHeading
                    level={3}
                    variant="strong"
                    className={changelogRecipe.title}
                >
                    <Link href={entry.href} tone="current">
                        {entry.title}
                    </Link>
                </SectionHeading>
                {entry.date && (
                    <span className={changelogRecipe.date}>{entry.date}</span>
                )}
            </div>
            <EntryTags tags={entry.tags} />
            <RichText
                content={entry.body}
                className={changelogRecipe.summary}
            />
        </div>
    );
}

function leadFor(props: ChangelogProps) {
    if (!props.leadDate) return props.lead;
    return <time dateTime={props.leadDate}>{props.lead}</time>;
}

export function Changelog(props: ChangelogProps) {
    const recipe = changelogRecipe;
    return (
        <div className="grid items-start gap-8 lg:grid-cols-[15rem_minmax(0,1fr)]">
            <ChangelogSidebar items={props.sidebar} />
            {props.kind === "index" ? (
                <PageFrame
                    className="flex min-w-0 flex-col gap-6"
                    title={props.title}
                    lead={props.lead}
                    breadcrumb={null}
                >
                    <nav
                        aria-label="Filter by tag"
                        className="flex flex-wrap gap-2"
                    >
                        {props.filters.map((filter) => (
                            <BadgeLink
                                key={filter.href + filter.name}
                                href={filter.href}
                                color={filter.color}
                                solid={filter.current}
                                current={filter.current}
                            >
                                {filter.name}
                            </BadgeLink>
                        ))}
                    </nav>
                    <section className={recipe.section}>
                        {props.entries.length ? (
                            <div className={recipe.list}>
                                {props.entries.map((entry) => (
                                    <Summary key={entry.id} entry={entry} />
                                ))}
                            </div>
                        ) : (
                            <p className={recipe.empty}>{props.empty}</p>
                        )}
                    </section>
                </PageFrame>
            ) : (
                <article className="min-w-0">
                    <PageFrame
                        className=""
                        title={props.title}
                        lead={leadFor(props)}
                        breadcrumb={
                            props.breadcrumb && (
                                <Breadcrumbs items={props.breadcrumb} />
                            )
                        }
                    >
                        {props.tags.length > 0 && (
                            <div className="mt-3 flex flex-wrap gap-1.5">
                                {props.tags.map((tag) => (
                                    <BadgeLink
                                        key={tag.href}
                                        href={tag.href}
                                        color={tag.color}
                                        solid
                                    >
                                        {tag.name}
                                    </BadgeLink>
                                ))}
                            </div>
                        )}
                        <RichText
                            content={props.body}
                            className={`${recipe.body} changelog-prose`}
                        />
                    </PageFrame>
                </article>
            )}
        </div>
    );
}
