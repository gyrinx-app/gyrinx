import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Icon, Input, ReactMark, StatusText, Text } from "../../ui";

type NavComponent = {
    slug: string;
    href: string;
    current: boolean;
    usesReact: boolean;
    parts: number;
    term: string;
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
    shell: Destination;
    levels: Level[];
    query?: string;
    focused?: boolean;
};

const link =
    "flex items-center gap-2 rounded-control px-3 py-1.5 hover:bg-ink-500/10 focus-ring";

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

function ComponentLink({ entry }: { entry: NavComponent }) {
    return (
        <a
            href={entry.href}
            aria-current={entry.current ? "page" : undefined}
            className={`${link} ${entry.current ? "nav-current" : ""}`}
        >
            <Text as="span" variant="small" className="break-words">
                {entry.slug}
            </Text>
            {entry.usesReact && <ReactMark />}
            {entry.parts > 0 && (
                <Text as="span" variant="caption" className="ml-auto">
                    +{entry.parts}
                </Text>
            )}
        </a>
    );
}

function LevelLinks({
    level,
    searching,
}: {
    level: Level;
    searching: boolean;
}) {
    const count = level.families.reduce(
        (n, family) => n + family.components.length,
        0,
    );
    return (
        <details className="group" open={searching || level.current}>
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
                                <li key={entry.slug}>
                                    <ComponentLink entry={entry} />
                                </li>
                            ))}
                        </ul>
                    </div>
                ))}
            </div>
        </details>
    );
}

// Mirror the order of the links in the native fallback in designsystem/base.html.
export function GalleryNav(props: GalleryNavProps) {
    const [query, setQuery] = useState(props.query ?? "");
    const filterRef = useRef<HTMLInputElement>(null);
    const navRef = useRef<HTMLElement>(null);
    const needle = query.trim().toLowerCase().replaceAll("-", " ");
    const levels = props.levels
        .map((level) => ({
            ...level,
            families: level.families
                .map((family) => ({
                    ...family,
                    components: family.components.filter((entry) =>
                        entry.term.replaceAll("-", " ").includes(needle),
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
                        searching={Boolean(query)}
                    />
                ))}
                {query && levels.length === 0 && (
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
        </>
    );
}
