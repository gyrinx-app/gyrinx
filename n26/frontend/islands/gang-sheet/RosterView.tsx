import { useEffect, useRef, useState, type ReactNode } from "react";
import {
    Button,
    ButtonGroup,
    Icon,
    IndicatorDot,
    MenuAction,
    MenuButton,
    MenuGroup,
    MenuSeparator,
    Text,
} from "../../ui";
import { useCarouselGestures } from "../../ui/useCarouselGestures";
import type { Sheet } from "./sheet";

const widths = { small: "Small", standard: "Standard", large: "Large" };
const layouts = { grid: "Grid", row: "One row", groups: "Row per group" };
type Display = { width: keyof typeof widths; layout: keyof typeof layouts };
export type View = Display & { showGroups: boolean };
type StoredView = Display & { groupsOffAt?: number };
const standard: StoredView = { width: "standard", layout: "grid" };

export function readView(key: string): StoredView {
    try {
        const value = JSON.parse(localStorage.getItem(key) ?? "null");
        if (
            value &&
            typeof value.width === "string" &&
            Object.hasOwn(widths, value.width) &&
            typeof value.layout === "string" &&
            Object.hasOwn(layouts, value.layout)
        )
            return {
                width: value.width,
                layout: value.layout,
                groupsOffAt: Number.isSafeInteger(value.groupsOffAt)
                    ? value.groupsOffAt
                    : undefined,
            };
    } catch {
        // A private window may deny access to storage.
    }
    return standard;
}

export function useRosterView(sheet: Sheet) {
    const key = "n26:roster-view:" + sheet.viewer + ":" + sheet.gangId;
    const version = sheet.layout?.groupVersion ?? 0;
    const [{ width, layout, groupsOffAt }, update] = useState(() =>
        readView(key),
    );
    const view: View = { width, layout, showGroups: groupsOffAt !== version };
    function change({ showGroups, ...display }: View) {
        const next = {
            ...display,
            groupsOffAt: showGroups ? undefined : version,
        };
        update(next);
        try {
            localStorage.setItem(key, JSON.stringify(next));
        } catch {
            // Keep the current view for the life of this page.
        }
    }
    return { view, change };
}

export function ViewMenu({
    view,
    change,
    grouped,
    manage,
    single = false,
}: ReturnType<typeof useRosterView> & {
    grouped: boolean;
    manage?: () => void;
    single?: boolean;
}) {
    const showingGroups = grouped && view.showGroups;
    const layout =
        !showingGroups && view.layout === "groups" ? "row" : view.layout;
    return (
        <MenuButton
            align="start"
            label="Roster view"
            size="sm"
            title={showingGroups ? "Roster view (groups shown)" : "Roster view"}
            trigger={
                <>
                    <Icon name="layout-grid" />
                    <span className="relative">
                        View
                        {showingGroups && (
                            <span className="absolute -right-1.5 -top-2">
                                <IndicatorDot />
                            </span>
                        )}
                    </span>
                </>
            }
        >
            {manage && <MenuAction onClick={manage}>Manage cards</MenuAction>}
            {manage && <MenuSeparator />}
            <MenuAction
                checkType="checkbox"
                disabled={!grouped}
                checked={showingGroups}
                onClick={() =>
                    change({ ...view, showGroups: !view.showGroups })
                }
            >
                Show groups
            </MenuAction>
            {!single && (
                <>
                    <MenuSeparator />
                    <MenuGroup label="Layout">
                        {(Object.keys(layouts) as View["layout"][])
                            .filter((value) => value !== "groups" || grouped)
                            .map((value) => (
                                <MenuAction
                                    key={value}
                                    checked={layout === value}
                                    onClick={() =>
                                        change({
                                            ...view,
                                            layout: value,
                                            showGroups:
                                                value === "groups" ||
                                                view.showGroups,
                                        })
                                    }
                                >
                                    {layouts[value]}
                                </MenuAction>
                            ))}
                    </MenuGroup>
                    <div className="hidden @[38rem]/sheet:block">
                        <MenuSeparator />
                        <MenuGroup label="Card width">
                            {(Object.keys(widths) as View["width"][]).map(
                                (value) => (
                                    <MenuAction
                                        key={value}
                                        checked={view.width === value}
                                        onClick={() =>
                                            change({ ...view, width: value })
                                        }
                                    >
                                        {widths[value]}
                                    </MenuAction>
                                ),
                            )}
                        </MenuGroup>
                    </div>
                </>
            )}
        </MenuButton>
    );
}

export function CardRow({
    cards,
    label,
    heading,
}: {
    cards: ReactNode[];
    label: string;
    heading?: (index: number) => ReactNode;
}) {
    const track = useRef<HTMLDivElement>(null);
    const dragging = useCarouselGestures(track, true);
    const [visible, setVisible] = useState({
        first: 0,
        last: cards.length - 1,
    });
    const { first, last } = visible;
    useEffect(() => {
        const row = track.current!;
        function measure() {
            const { left, right } = row.getBoundingClientRect();
            const items = Array.from(row.children);
            const shown = items
                .map((card, i) => {
                    const bounds = card.getBoundingClientRect();
                    const centre = (bounds.left + bounds.right) / 2;
                    return centre >= left && centre <= right ? i : -1;
                })
                .filter((i) => i >= 0);
            if (shown.length)
                setVisible({ first: shown[0], last: shown.at(-1)! });
        }
        measure();
        if (typeof ResizeObserver === "undefined") return;
        const observer = new ResizeObserver(measure);
        observer.observe(row);
        for (const child of row.children) observer.observe(child);
        row.addEventListener("scroll", measure, { passive: true });
        return () => {
            observer.disconnect();
            row.removeEventListener("scroll", measure);
        };
    }, [cards.length]);
    function go(index: number) {
        const el = track.current!;
        const card =
            el.children[Math.min(cards.length - 1, Math.max(0, index))];
        if (card)
            el.scrollTo({
                left:
                    card.getBoundingClientRect().left -
                    el.getBoundingClientRect().left +
                    el.scrollLeft,
            });
    }
    const overflow = first > 0 || last < cards.length - 1;
    const title = heading?.(first);
    return (
        <div className="n26-card-row col-span-full min-w-0">
            {(title || overflow) && (
                <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="min-w-0">{title}</div>
                    {overflow && (
                        <div className="flex shrink-0 items-center gap-2">
                            <Text as="span" variant="caption">
                                {first === last
                                    ? first + 1
                                    : `${first + 1}–${last + 1}`}{" "}
                                of {cards.length}
                            </Text>
                            <ButtonGroup>
                                <Button
                                    size="sm"
                                    compact
                                    disabled={!first}
                                    aria-label="Previous card"
                                    onClick={() => go(first - 1)}
                                >
                                    <Icon name="chevron-left" />
                                </Button>
                                <Button
                                    size="sm"
                                    compact
                                    disabled={last === cards.length - 1}
                                    aria-label="Next card"
                                    onClick={() => go(first + 1)}
                                >
                                    <Icon name="chevron-right" />
                                </Button>
                            </ButtonGroup>
                        </div>
                    )}
                </div>
            )}
            <div
                ref={track}
                tabIndex={overflow ? 0 : undefined}
                aria-label={label}
                role="group"
                className={`n26-card-track focus-ring ${dragging ? "cursor-grabbing select-none snap-none!" : "motion-safe:scroll-smooth"}`}
                onKeyDown={(event) => {
                    if (
                        event.target !== event.currentTarget ||
                        event.ctrlKey ||
                        event.metaKey ||
                        event.altKey
                    )
                        return;
                    const positions: Record<string, number> = {
                        Home: 0,
                        End: cards.length - 1,
                        ArrowLeft: first - 1,
                        ArrowRight: first + 1,
                    };
                    if (!Object.hasOwn(positions, event.key)) return;
                    event.preventDefault();
                    go(positions[event.key]);
                }}
            >
                {cards}
            </div>
        </div>
    );
}
