import {
    createElement,
    useCallback,
    useEffect,
    useId,
    useLayoutEffect,
    useRef,
    useState,
    type CSSProperties,
    type KeyboardEvent,
} from "react";
import cotton from "../generated/cotton.json";
import { useBusyControl } from "./Busy";
import { useDismiss } from "./anchoredPanel";

const recipe = cotton.quickSwitcher;

/**
 * A destination identified by href, or a selectable value passed to onChoose.
 * rowKey falls back to the label when both are absent.
 */
export type SwitcherRow = {
    label: string;
    description?: string;
    href?: string;
    value?: string;
    title?: string;
};

export type QuickSwitcherProps = {
    /** Leading link text; an empty label shows only the chevron. */
    label?: string;
    href?: string;
    heading: string;
    /** The chevron's accessible name. Unique on the page. */
    menuLabel: string;
    placeholder: string;
    empty?: string;
    align?: "start" | "end";
    minWidth?: string;
    /** One letter: Alt+Shift+that letter opens the panel. */
    hotkey?: string;
    /** Text inside the trigger button, before the chevron. */
    triggerWords?: string;
    /** Initial results, including the current destination when available. */
    items: SwitcherRow[];
    /** The identity of the row being viewed or chosen, or empty. */
    current?: string;
    /**
     * JSON endpoint for searches and pagination. When absent, filter items
     * locally.
     */
    source?: string;
    /** Next page offset, or null when there are no further results. */
    next?: number | null;
    /**
     * Selection callback; when provided, results pass their value and close
     * the panel.
     */
    onChoose?: (value: string) => void;
    /** Handle ordinary visits within the current page. Modified clicks stay links. */
    onFollow?: (href: string) => void;
    busy?: boolean;
    disabled?: boolean;
};

export function rowKey(row: SwitcherRow) {
    return row.href ?? row.value ?? row.label;
}

type Listing = { rows: SwitcherRow[]; next: number | null };

type Page = { items: SwitcherRow[]; next: number | null };

const GUTTER = 8;
const GAP = 4;
const SEARCH_DELAY = 150;
/** Distance from the list's bottom, in pixels, at which to fetch another page. */
const PREFETCH = 160;

function SvgIcon({
    name,
    className,
    strokeWidth,
}: {
    name: keyof typeof cotton.icons;
    className: string;
    strokeWidth: number;
}) {
    return (
        <svg
            className={className}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden="true"
        >
            {cotton.icons[name].map(({ tag, attrs }, key) =>
                createElement(tag, { ...attrs, key }),
            )}
        </svg>
    );
}

function pageUrl(source: string, query: string, offset: number) {
    const url = new URL(source, window.location.origin);
    url.searchParams.set("q", query);
    url.searchParams.set("offset", String(offset));
    return url.toString();
}

function appendNew(rows: SwitcherRow[], more: SwitcherRow[]) {
    const seen = new Set(rows.map(rowKey));
    return [...rows, ...more.filter((row) => !seen.has(rowKey(row)))];
}

/**
 * Search destinations locally or through a JSON endpoint, fetching additional
 * results as the panel scrolls.
 */
export function QuickSwitcher({
    label = "",
    href = "",
    heading,
    menuLabel,
    placeholder,
    empty = "No matches",
    align = "start",
    minWidth = "16rem",
    hotkey = "",
    triggerWords = "",
    items,
    current = "",
    source = "",
    next = null,
    onChoose,
    onFollow,
    busy = false,
    disabled = false,
}: QuickSwitcherProps) {
    const progress = useBusyControl(busy);
    const locked = busy || disabled;
    const panelId = useId();
    const listId = useId();
    const root = useRef<HTMLDivElement>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const header = useRef<HTMLDivElement>(null);
    const input = useRef<HTMLInputElement>(null);
    const listings = useRef(
        new Map<string, Listing>([["", { rows: items, next }]]),
    );
    const inFlight = useRef<AbortController | null>(null);
    const [open, setOpen] = useState(false);
    const [query, setQuery] = useState("");
    const [shownQuery, setShownQuery] = useState("");
    const [listing, setListing] = useState<Listing>({ rows: items, next });
    const [base, setBase] = useState<Listing>({ rows: items, next });
    const [loading, setLoading] = useState(false);
    const [failed, setFailed] = useState(false);
    const [active, setActive] = useState(-1);
    const [placed, setPlaced] = useState<CSSProperties | null>(null);
    const isOpen = useRef(open);
    useEffect(() => {
        isOpen.current = open;
    }, [open]);

    // Once the base list is complete, searches can run locally.
    const whole = !source || base.next === null;
    const wanted = query.trim().toLowerCase();
    const searching = !whole && shownQuery !== query.trim();
    const matches = (row: SwitcherRow) =>
        row.label.toLowerCase().includes(wanted) ||
        row.description?.toLowerCase().includes(wanted);
    // Filter loaded results immediately while the server search is pending.
    const found = whole
        ? (source ? base.rows : items).filter(matches)
        : searching
          ? listing.rows.filter(matches)
          : listing.rows;
    // Preserve the current public gang sheet when the endpoint lists only
    // the user's own gangs.
    const pinned = items.find((row) => !!current && row.href === current);
    const rows =
        pinned &&
        wanted &&
        matches(pinned) &&
        !found.some((row) => row.href === pinned.href)
            ? [pinned, ...found]
            : found;
    const name = menuLabel || heading;

    const fetchPage = useCallback(
        (forQuery: string, offset: number) => {
            inFlight.current?.abort();
            const controller = new AbortController();
            inFlight.current = controller;
            setLoading(true);
            setFailed(false);
            fetch(pageUrl(source, forQuery, offset), {
                headers: { Accept: "application/json" },
                credentials: "same-origin",
                signal: controller.signal,
            })
                .then((response) => {
                    if (!response.ok) throw new Error(`${response.status}`);
                    return response.json() as Promise<Page>;
                })
                .then((page) => {
                    if (controller.signal.aborted) return;
                    const known =
                        offset === 0
                            ? { rows: [], next: null }
                            : (listings.current.get(forQuery) ?? {
                                  rows: [],
                                  next: null,
                              });
                    const updated = {
                        rows: appendNew(known.rows, page.items),
                        next: page.next,
                    };
                    listings.current.set(forQuery, updated);
                    if (forQuery === "") setBase(updated);
                    setListing(updated);
                    setShownQuery(forQuery);
                    setLoading(false);
                    // Reset the highlight after replacing results so Enter
                    // cannot select a different destination at the same
                    // index.
                    if (offset === 0) setActive(-1);
                })
                .catch((error: unknown) => {
                    if (controller.signal.aborted) return;
                    console.error("Switcher page failed to load", error);
                    setLoading(false);
                    setFailed(true);
                });
        },
        [source],
    );

    const loadMore = useCallback(() => {
        if (whole || loading || failed || listing.next === null) return;
        if (shownQuery !== query.trim()) return;
        fetchPage(shownQuery, listing.next);
    }, [whole, loading, failed, listing.next, shownQuery, query, fetchPage]);

    // Reuse cached results for repeated searches.
    useEffect(() => {
        if (whole || !open) return;
        const trimmed = query.trim();
        const known = listings.current.get(trimmed);
        if (known) {
            inFlight.current?.abort();
            setLoading(false);
            setFailed(false);
            setListing(known);
            setShownQuery(trimmed);
            return;
        }
        const timer = window.setTimeout(
            () => fetchPage(trimmed, 0),
            SEARCH_DELAY,
        );
        return () => window.clearTimeout(timer);
    }, [whole, open, query, fetchPage]);

    useEffect(() => () => inFlight.current?.abort(), []);

    function show() {
        setQuery("");
        setActive(-1);
        setPlaced(null);
        setOpen(true);
    }

    function close() {
        setOpen(false);
    }

    function closeAndFocus() {
        setOpen(false);
        trigger.current?.focus();
    }

    useEffect(() => {
        if (!hotkey || locked) return;
        const letter = hotkey.toUpperCase();
        function chord(event: globalThis.KeyboardEvent) {
            if (
                !event.altKey ||
                !event.shiftKey ||
                event.metaKey ||
                event.ctrlKey
            )
                return;
            // Alt can change event.key to a layout-specific character; code
            // and keyCode identify the shortcut letter.
            if (
                event.code !== `Key${letter}` &&
                event.keyCode !== letter.charCodeAt(0)
            )
                return;
            // A picker may keep the previous page and its shortcuts mounted.
            if (root.current?.closest("[hidden], [inert]")) return;
            event.preventDefault();
            if (event.repeat) return;
            if (isOpen.current) {
                setOpen(false);
                if (root.current?.contains(document.activeElement))
                    trigger.current?.focus();
            } else {
                setQuery("");
                setActive(-1);
                setPlaced(null);
                setOpen(true);
            }
        }
        window.addEventListener("keydown", chord, true);
        return () => window.removeEventListener("keydown", chord, true);
    }, [hotkey, locked]);

    useEffect(() => {
        if (open) input.current?.focus({ preventScroll: true });
    }, [open]);

    useDismiss(root, trigger, open, close);

    // Use the visual viewport because the on-screen keyboard can reduce its
    // height without changing the layout viewport.
    const place = useCallback(() => {
        const box = panel.current;
        const anchorNode = root.current;
        if (!box || !anchorNode) return;
        const viewport = window.visualViewport;
        const left = viewport ? viewport.offsetLeft : 0;
        const top = viewport ? viewport.offsetTop : 0;
        const room = viewport
            ? viewport.width
            : document.documentElement.clientWidth;
        const drop = viewport
            ? viewport.height
            : document.documentElement.clientHeight;
        const anchor = anchorNode.getBoundingClientRect();
        const width = box.offsetWidth;
        const at = align === "end" ? anchor.right - width : anchor.left;
        const x = Math.max(
            left + GUTTER,
            Math.min(at, left + room - GUTTER - width),
        );
        const preferred =
            21.25 *
            parseFloat(getComputedStyle(document.documentElement).fontSize);
        const below = Math.max(0, top + drop - GUTTER - anchor.bottom - GAP);
        const above = Math.max(0, anchor.top - GAP - top - GUTTER);
        const opensAbove =
            below < Math.min(box.scrollHeight, preferred) && above > below;
        const available = Math.min(
            drop - 2 * GUTTER,
            opensAbove ? above : below,
        );
        const maxHeight = Math.max(0, Math.min(preferred, available));
        const height = Math.min(box.scrollHeight, maxHeight);
        const y = opensAbove ? anchor.top - GAP - height : anchor.bottom + GAP;
        const next: CSSProperties = {
            left: x,
            top: Math.max(
                top + GUTTER,
                Math.min(y, top + drop - GUTTER - height),
            ),
            maxHeight,
            scrollPaddingTop: header.current?.offsetHeight ?? 0,
        };
        setPlaced((previous) =>
            previous && JSON.stringify(previous) === JSON.stringify(next)
                ? previous
                : next,
        );
    }, [align]);

    useLayoutEffect(() => {
        if (!open) return;
        place();
    }, [open, place, rows.length, loading, failed]);

    useEffect(() => {
        if (!open) return;
        function replace(event: Event) {
            // Scrolling the results does not change the panel's viewport
            // position.
            if (
                event.type === "scroll" &&
                panel.current?.contains(event.target as Node)
            )
                return;
            requestAnimationFrame(place);
        }
        const viewport = window.visualViewport;
        viewport?.addEventListener("resize", replace);
        viewport?.addEventListener("scroll", replace);
        window.addEventListener("resize", replace);
        window.addEventListener("scroll", replace, true);
        return () => {
            viewport?.removeEventListener("resize", replace);
            viewport?.removeEventListener("scroll", replace);
            window.removeEventListener("resize", replace);
            window.removeEventListener("scroll", replace, true);
        };
    }, [open, place]);

    // Fill short lists without waiting for a scroll event that cannot occur
    // yet.
    useEffect(() => {
        const box = panel.current;
        if (!open || !box || !placed) return;
        if (box.scrollHeight - box.scrollTop - box.clientHeight < PREFETCH)
            loadMore();
    }, [open, placed, rows.length, loadMore]);

    function onScroll() {
        const box = panel.current;
        if (!box) return;
        if (box.scrollHeight - box.scrollTop - box.clientHeight < PREFETCH)
            loadMore();
    }

    function move(step: number) {
        if (!rows.length) {
            setActive(-1);
            return;
        }
        const to =
            active < 0
                ? step > 0
                    ? 0
                    : rows.length - 1
                : (active + step + rows.length) % rows.length;
        setActive(to);
        document
            .getElementById(`${listId}-${to}`)
            ?.scrollIntoView({ block: "nearest" });
    }

    function keys(event: KeyboardEvent<HTMLInputElement>) {
        if (event.key === "ArrowDown" || event.key === "ArrowUp") {
            event.preventDefault();
            move(event.key === "ArrowDown" ? 1 : -1);
        } else if (event.key === "Enter") {
            // Prevent an enclosing form submission when no menu result is active.
            event.preventDefault();
            const row = document.getElementById(`${listId}-${active}`);
            if (active < 0 || !row) return;
            row.click();
        } else if (event.key === "Escape") {
            // Escape clears an active search before closing the panel.
            event.stopPropagation();
            event.nativeEvent.stopImmediatePropagation();
            if (query) {
                setQuery("");
                setActive(-1);
            } else {
                closeAndFocus();
            }
        }
    }

    // Set width before measuring and keep the unplaced search field
    // focusable with opacity:0.
    const panelStyle: CSSProperties = {
        minWidth: `min(${minWidth}, calc(100vw - ${2 * GUTTER}px))`,
        maxWidth: `calc(100vw - ${2 * GUTTER}px)`,
        ...(placed ?? { opacity: 0, left: GUTTER, top: 0 }),
    };

    return (
        <div ref={root} data-quick-switcher className={recipe.root}>
            <div role="group" className={recipe.group}>
                {label && (
                    <a href={href} className={recipe.label}>
                        <span className={recipe.labelContent}>
                            <span className={recipe.labelText}>{label}</span>
                        </span>
                    </a>
                )}
                <button
                    ref={trigger}
                    {...progress}
                    disabled={locked}
                    type="button"
                    className={
                        triggerWords ? recipe.chevronWords : recipe.chevron
                    }
                    aria-label={name}
                    title={
                        hotkey ? `${name} (⌥⇧${hotkey.toUpperCase()})` : name
                    }
                    aria-keyshortcuts={
                        hotkey ? `Alt+Shift+${hotkey.toUpperCase()}` : undefined
                    }
                    aria-haspopup="menu"
                    aria-expanded={open}
                    aria-controls={open ? panelId : undefined}
                    onClick={() => (open ? close() : show())}
                >
                    {triggerWords && (
                        <span className={recipe.triggerWords}>
                            {triggerWords}
                        </span>
                    )}
                    <span className={recipe.chevronIcon}>
                        <SvgIcon
                            name="chevron-down"
                            strokeWidth={2.5}
                            className={`${recipe.chevronSvg} ${open ? "rotate-180" : ""}`}
                        />
                    </span>
                </button>
            </div>
            {open && (
                <div
                    ref={panel}
                    id={panelId}
                    className={`${recipe.panel} fixed`}
                    style={panelStyle}
                    onScroll={onScroll}
                >
                    <div className={recipe.body}>
                        <div ref={header} className={recipe.header}>
                            <div className={recipe.inputGroup}>
                                <div className={recipe.inputIcon}>
                                    <SvgIcon
                                        name="search"
                                        strokeWidth={1.5}
                                        className="size-4"
                                    />
                                </div>
                                <input
                                    ref={input}
                                    type="search"
                                    className={recipe.input}
                                    placeholder={placeholder}
                                    aria-label={placeholder}
                                    autoComplete="off"
                                    value={query}
                                    onChange={(event) => {
                                        setQuery(event.target.value);
                                        setActive(-1);
                                    }}
                                    onKeyDown={keys}
                                    aria-controls={listId}
                                    aria-activedescendant={
                                        active >= 0
                                            ? `${listId}-${active}`
                                            : undefined
                                    }
                                />
                            </div>
                        </div>
                        <div
                            id={listId}
                            role="menu"
                            aria-label={heading}
                            aria-busy={loading || searching}
                        >
                            {rows.map((row, index) => {
                                const identity = rowKey(row);
                                const here = !!current && identity === current;
                                const shared = {
                                    id: `${listId}-${index}`,
                                    role: "menuitem",
                                    title: row.title,
                                    onMouseEnter: () => setActive(index),
                                };
                                const state = `${here ? recipe.rowCurrent : recipe.rowOther} ${active === index ? recipe.rowHighlight : ""}`;
                                const content = (
                                    <>
                                        <span className={recipe.rowLabel}>
                                            {row.label}
                                            {row.description && (
                                                <span className="block truncate text-muted">
                                                    {row.description}
                                                </span>
                                            )}
                                        </span>
                                        {here && (
                                            <SvgIcon
                                                name="check"
                                                strokeWidth={2}
                                                className={recipe.rowCheck}
                                            />
                                        )}
                                    </>
                                );
                                return onChoose ? (
                                    <button
                                        key={identity}
                                        {...shared}
                                        type="button"
                                        aria-current={here ? "true" : undefined}
                                        className={`${recipe.choice} ${state}`}
                                        onClick={() => {
                                            onChoose(row.value ?? row.label);
                                            closeAndFocus();
                                        }}
                                    >
                                        {content}
                                    </button>
                                ) : (
                                    <a
                                        key={identity}
                                        {...shared}
                                        href={row.href}
                                        aria-current={here ? "page" : undefined}
                                        className={`${recipe.row} ${state}`}
                                        onClick={(event) => {
                                            close();
                                            if (
                                                !onFollow ||
                                                !row.href ||
                                                event.defaultPrevented ||
                                                event.button !== 0 ||
                                                event.altKey ||
                                                event.ctrlKey ||
                                                event.metaKey ||
                                                event.shiftKey ||
                                                event.currentTarget.origin !==
                                                    location.origin
                                            )
                                                return;
                                            event.preventDefault();
                                            if (!locked) onFollow(row.href);
                                        }}
                                    >
                                        {content}
                                    </a>
                                );
                            })}
                        </div>
                        {failed ? (
                            <p role="alert" className={recipe.empty}>
                                The list did not load.{" "}
                                <button
                                    type="button"
                                    className="underline"
                                    onClick={() =>
                                        fetchPage(
                                            query.trim(),
                                            shownQuery === query.trim()
                                                ? (listing.next ?? 0)
                                                : 0,
                                        )
                                    }
                                >
                                    Try again
                                </button>
                            </p>
                        ) : loading || searching ? (
                            <p role="status" className={recipe.empty}>
                                Loading…
                            </p>
                        ) : (
                            rows.length === 0 && (
                                <p className={recipe.empty}>{empty}</p>
                            )
                        )}
                    </div>
                </div>
            )}
        </div>
    );
}
