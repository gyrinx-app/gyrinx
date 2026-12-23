import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
    Button,
    Icon,
    Input,
    Link,
    ReactMark,
    StatusText,
    Text,
} from "../../ui";

type NavComponent = {
    slug: string;
    href: string;
    current: boolean;
    reactLabel: string;
    reactNames: string[];
    parts: number;
    term: string;
    examples: { title: string; href: string; react: boolean }[];
};

type Destination = { label: string; href: string; current?: boolean };

type Family = {
    name: string;
    scope: string;
    href: string;
    components: NavComponent[];
};

type Level = {
    name: string;
    href: string;
    current: boolean;
    families: Family[];
};

export type GalleryNavProps = {
    pages: Destination[];
    standalone: Destination[];
    shell: Destination;
    levels: Level[];
    query?: string;
    focused?: boolean;
};

const link =
    "flex items-center gap-2 rounded-control px-3 py-1.5 hover:bg-ink-500/10 focus-ring";

const childLink = "block px-6 py-1.5 wrap-anywhere";

function searchTerm(value: string) {
    return value.trim().toLowerCase().replaceAll("-", " ");
}

function searchExamples(
    { levels, standalone }: GalleryNavProps,
    query: string,
) {
    // Short fragments and connecting words match dozens of unrelated examples.
    if (query.length < 3 || ["and", "the", "with"].includes(query))
        return false;

    // Keep exact component and import names focused on their API links.
    if (standalone.some(({ label }) => searchTerm(label) === query))
        return false;
    const entries = levels.flatMap(({ families }) =>
        families.flatMap(({ components }) => components),
    );
    return !entries.some(
        ({ slug, reactNames }) =>
            searchTerm(slug) === query ||
            reactNames.some((name) => searchTerm(name) === query),
    );
}

function matchingComponents(
    components: NavComponent[],
    query: string,
    showExamples: boolean,
) {
    return components.flatMap((entry) => {
        const examples = showExamples
            ? entry.examples.filter(({ title }) =>
                  searchTerm(title).includes(query),
              )
            : [];
        return examples.length || searchTerm(entry.term).includes(query)
            ? [{ ...entry, examples }]
            : [];
    });
}

function PageLink({
    page,
    external,
}: {
    page: Destination;
    external?: boolean;
}) {
    return (
        <a
            href={page.href}
            aria-current={page.current ? "page" : undefined}
            className={`${link} ${page.current ? "nav-current" : ""}`}
        >
            <Text as="span" variant="small-label">
                {page.label}
            </Text>
            {external && (
                <Icon
                    name="external-link"
                    className="size-3.5"
                    strokeWidth={2}
                />
            )}
        </a>
    );
}

function ComponentLinks({
    entry,
    query,
}: {
    entry: NavComponent;
    query: string;
}) {
    const match = entry.reactNames.find((name) => name.toLowerCase() === query);
    return (
        <li>
            <a
                href={entry.href}
                aria-current={entry.current ? "page" : undefined}
                title={entry.reactLabel || undefined}
                className={`${link} ${entry.current ? "nav-current" : ""}`}
            >
                <Text as="span" variant="small" className="break-words">
                    {entry.slug}
                </Text>
                {entry.reactLabel && <ReactMark label={entry.reactLabel} />}
                {entry.parts > 0 && (
                    <Text as="span" variant="caption" className="ml-auto">
                        +{entry.parts}
                    </Text>
                )}
            </a>
            {match && (
                <Link href={entry.href + "#" + match} className={childLink}>
                    <Text as="span" variant="fine">
                        <code>{match}</code>
                    </Text>
                </Link>
            )}
            {entry.examples.map(({ title, href, react }) => (
                <Link key={href} href={href} className={childLink}>
                    <Text as="span" variant="small">
                        {title}
                    </Text>{" "}
                    <Text as="span" variant="caption" className="block">
                        {react ? "React code" : "Cotton code"}
                    </Text>
                </Link>
            ))}
        </li>
    );
}

function LevelLinks({ level, query }: { level: Level; query: string }) {
    const count = level.families.reduce(
        (n, family) => n + family.components.length,
        0,
    );
    return (
        <details className="group" open={Boolean(query) || level.current}>
            <summary className={`${link} cursor-pointer list-none py-2`}>
                <Icon
                    name="chevron-right"
                    className="size-3.5 group-open:rotate-90"
                />
                <Text as="span" variant="small-emphasis">
                    {level.name}
                </Text>
                <Text
                    as="span"
                    variant="caption"
                    className="ml-auto tabular-nums"
                >
                    {count}
                </Text>
            </summary>
            <div className="mb-3 ml-4 border-l border-box-border pl-1">
                <a href={level.href} className={link}>
                    <Text as="span" variant="supporting">
                        {level.name} overview
                    </Text>
                </a>
                {level.families.map((family, index) => (
                    <div key={family.href}>
                        {family.scope &&
                            family.scope !==
                                level.families[index - 1]?.scope && (
                                <Text
                                    variant="eyebrow"
                                    className="mx-3 mt-4 border-t border-box-border pt-3"
                                >
                                    {family.scope}
                                </Text>
                            )}
                        <a href={family.href} className={`${link} mt-1`}>
                            <Text as="span" variant="compactLabel">
                                {family.name}
                            </Text>
                        </a>
                        <ul>
                            {family.components.map((entry) => (
                                <ComponentLinks
                                    key={entry.slug}
                                    entry={entry}
                                    query={query}
                                />
                            ))}
                        </ul>
                    </div>
                ))}
            </div>
        </details>
    );
}

const collapseKey = "n26-catalogue-collapsed";

function SidebarToggle() {
    const [collapsed, setCollapsed] = useState(() => {
        try {
            return localStorage.getItem(collapseKey) === "true";
        } catch {
            return false;
        }
    });
    const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
    return (
        <Button
            size="sm"
            variant="ghost"
            compact
            aria-controls="catalogue-content"
            aria-expanded={!collapsed}
            aria-label={label}
            title={label}
            onClick={() => {
                setCollapsed(!collapsed);
                try {
                    localStorage.setItem(collapseKey, String(!collapsed));
                } catch {
                    // The sidebar still works without storage.
                }
            }}
        >
            <Icon
                name={collapsed ? "chevron-right" : "chevron-left"}
                className="size-5"
            />
            {!collapsed && "Collapse"}
        </Button>
    );
}

// Mirror the order of the links in the native fallback in designsystem/base.html.
export function GalleryNav(props: GalleryNavProps) {
    const toggle = document.getElementById("catalogue-toggle");
    const [query, setQuery] = useState(props.query ?? "");
    const filterRef = useRef<HTMLInputElement>(null);
    const navRef = useRef<HTMLElement>(null);
    const needle = searchTerm(query);
    const showExamples = searchExamples(props, needle);
    const standalone = needle
        ? props.standalone.filter(({ label }) =>
              label.toLowerCase().includes(needle),
          )
        : [];
    const levels = props.levels
        .map((level) => ({
            ...level,
            families: level.families
                .map((family) => ({
                    ...family,
                    components: matchingComponents(
                        family.components,
                        needle,
                        showExamples,
                    ),
                }))
                .filter((family) => family.components.length > 0),
        }))
        .filter((level) => level.families.length > 0);

    useLayoutEffect(() => {
        if (props.focused) filterRef.current?.focus();
    }, [props.focused]);

    useEffect(() => {
        const nav = navRef.current!;
        const panel = nav.closest<HTMLElement>("[popover]");
        const showCurrent = () => {
            const current = nav.querySelector('[aria-current="page"]');
            if (!current || !nav.clientHeight) return;
            const bounds = nav.getBoundingClientRect();
            const item = current.getBoundingClientRect();
            if (item.top < bounds.top || item.bottom > bounds.bottom) {
                nav.scrollTop +=
                    item.top - bounds.top - (bounds.height - item.height) / 2;
            }
        };
        showCurrent();
        if (!panel) return;
        const desktop = window.matchMedia("(min-width: 64rem)");
        const onResize = () => {
            if (panel.matches(":popover-open")) panel.hidePopover();
            if (desktop.matches) showCurrent();
        };
        const onToggle = () => {
            if (panel.matches(":popover-open")) showCurrent();
        };
        panel.addEventListener("toggle", onToggle);
        desktop.addEventListener("change", onResize);
        return () => {
            panel.removeEventListener("toggle", onToggle);
            desktop.removeEventListener("change", onResize);
        };
    }, []);

    return (
        <>
            <div className="border-b border-box-border px-4 py-3">
                <label htmlFor="component-filter" className="sr-only">
                    Filter components
                </label>
                <Input
                    ref={filterRef}
                    id="component-filter"
                    type="search"
                    placeholder="Find a component or task"
                    autoComplete="off"
                    value={query}
                    onChange={(event) => {
                        setQuery(event.target.value);
                        if (navRef.current) navRef.current.scrollTop = 0;
                    }}
                />
            </div>
            <nav
                ref={navRef}
                aria-label="Design system"
                className="flex-1 overflow-y-auto overscroll-contain px-3 py-4"
                onClick={(event) => {
                    if (
                        event.target instanceof Element &&
                        event.target.closest("a")
                    ) {
                        event.currentTarget
                            .closest<HTMLElement>("[popover]")
                            ?.hidePopover?.();
                    }
                }}
            >
                {!query &&
                    props.pages
                        .slice(0, 2)
                        .map((page) => (
                            <PageLink key={page.href} page={page} />
                        ))}
                {levels.map((level) => (
                    <LevelLinks
                        key={level.name + needle}
                        level={level}
                        query={needle}
                    />
                ))}
                {standalone.length > 0 && (
                    <div className="py-2">
                        <Text variant="eyebrow" className="mb-1 px-3">
                            Other React exports
                        </Text>
                        {standalone.map((page) => (
                            <PageLink key={page.href} page={page} />
                        ))}
                    </div>
                )}
                {query && levels.length === 0 && standalone.length === 0 && (
                    <StatusText className="break-words px-3 py-2">
                        Nothing matches “{query}”.
                    </StatusText>
                )}
                {!query && (
                    <div className="mt-4 border-t border-box-border pt-4">
                        <Text variant="eyebrow" className="mb-1 px-3">
                            Reference
                        </Text>
                        {props.pages.slice(2).map((page) => (
                            <PageLink key={page.href} page={page} />
                        ))}
                        <PageLink page={props.shell} external />
                    </div>
                )}
            </nav>
            {toggle && createPortal(<SidebarToggle />, toggle)}
        </>
    );
}
