import {
    useEffect,
    useLayoutEffect,
    useRef,
    useState,
    type CSSProperties,
    type RefObject,
} from "react";

/**
 * Close on outside pointer or focus events, or Escape. Escape restores trigger
 * focus unless onEscape supplies a replacement handler; nested controls can
 * stop propagation to handle Escape themselves.
 */
export function useDismiss(
    root: RefObject<HTMLElement | null>,
    trigger: RefObject<HTMLElement | null>,
    open: boolean,
    onClose: () => void,
    { onEscape }: { onEscape?: () => void } = {},
) {
    const handlers = useRef({ onClose, onEscape });
    useLayoutEffect(() => {
        handlers.current = { onClose, onEscape };
    });

    useEffect(() => {
        if (!open) return;

        function dismissOutside(event: Event) {
            if (!root.current?.contains(event.target as Node))
                handlers.current.onClose();
        }

        function dismissOnEscape(event: KeyboardEvent) {
            if (event.key !== "Escape") return;
            // Close the menu before the browser cancels its parent dialog.
            if (root.current?.closest("dialog")) event.preventDefault();
            const { onClose, onEscape } = handlers.current;
            if (onEscape) {
                onEscape();
                return;
            }
            onClose();
            trigger.current?.focus();
        }

        document.addEventListener("pointerdown", dismissOutside);
        document.addEventListener("focusin", dismissOutside);
        document.addEventListener("keydown", dismissOnEscape);
        return () => {
            document.removeEventListener("pointerdown", dismissOutside);
            document.removeEventListener("focusin", dismissOutside);
            document.removeEventListener("keydown", dismissOnEscape);
        };
    }, [open, root, trigger]);
}

export type AnchoredPlacementOptions = {
    open: boolean;
    trigger: RefObject<HTMLElement | null>;
    panel: RefObject<HTMLElement | null>;
    /** Which edge of the trigger the panel lines up with. */
    align?: "start" | "end" | "center";
    preferredSide?: "top" | "bottom";
    /**
     * A width in pixels, narrowed to fit the window, or "content" to let the
     * panel size itself between `minWidth` and the window.
     */
    width: number | "content";
    /** A CSS length. Used only when `width` is "content". */
    minWidth?: string;
    /** Space between the trigger and the panel, in pixels. */
    gap: number;
    /** Space kept clear of the window's edges, in pixels. */
    margin?: number;
    /**
     * When enabled, use the side with more room if the preferred side overflows,
     * and cap its height. Otherwise move above only if the full panel fits.
     */
    clampHeight?: boolean;
};

// Both link and command menus scroll inside the panel when neither side fits.
export function useMenuPlacement(
    options: Pick<
        AnchoredPlacementOptions,
        "open" | "trigger" | "panel" | "align" | "minWidth"
    >,
) {
    const { panel } = options;
    const placement = useAnchoredPlacement({
        ...options,
        width: "content",
        gap: 4,
        margin: 8,
        clampHeight: true,
    });

    // ArrowUp can focus the last item before the height limit takes effect.
    // Keep that item in view on opening and when the available space changes.
    useLayoutEffect(() => {
        const menu = panel.current;
        const focused = document.activeElement;
        if (
            placement.maxHeight !== undefined &&
            menu &&
            focused &&
            menu.contains(focused) &&
            menu.scrollHeight > menu.clientHeight
        )
            focused.scrollIntoView?.({ block: "nearest" });
    }, [panel, placement.maxHeight]);
    return placement;
}

const MIN_CLAMPED_HEIGHT = 80;

// max-content keeps the measured width independent of the panel's current
// horizontal position.
function contentWidth(
    minWidth: string,
    margin: number,
    limit?: number,
): CSSProperties {
    const room =
        limit === undefined ? `calc(100vw - ${2 * margin}px)` : `${limit}px`;
    return {
        width: "max-content",
        minWidth: `min(${minWidth}, ${room})`,
        maxWidth: room,
    };
}

// Keep the unplaced panel focusable; display:none and visibility:hidden
// would prevent focus on opening.
const UNPLACED: CSSProperties = { opacity: 0, pointerEvents: "none" };

function hiddenStyle(
    width: number | "content",
    minWidth: string,
    margin: number,
): CSSProperties {
    if (width !== "content") return UNPLACED;
    return {
        ...UNPLACED,
        left: 0,
        top: 0,
        ...contentWidth(minWidth, margin),
    };
}

function sameStyle(a: CSSProperties, b: CSSProperties) {
    const keys = Object.keys(a) as (keyof CSSProperties)[];
    return (
        keys.length === Object.keys(b).length &&
        keys.every((key) => a[key] === b[key])
    );
}

/**
 * Position a fixed panel beside its trigger on opening, resize and scroll. It
 * remains transparent until the first measurement.
 *
 * Scrollable panels fit the visible part of their parent dialog. Outside a
 * dialog they keep a minimum height of 80px even in a short viewport.
 */
export function useAnchoredPlacement({
    open,
    trigger,
    panel,
    align = "start",
    preferredSide = "bottom",
    width,
    minWidth = "0px",
    gap,
    margin = 16,
    clampHeight = false,
}: AnchoredPlacementOptions): CSSProperties {
    const [style, setStyle] = useState<CSSProperties>(() =>
        hiddenStyle(width, minWidth, margin),
    );

    useLayoutEffect(() => {
        if (!open) return;

        const dialog = clampHeight ? panel.current?.closest("dialog") : null;
        function place() {
            if (!trigger.current || !panel.current) return;
            const box = panel.current;
            const anchor = trigger.current.getBoundingClientRect();
            const bounds = dialog?.getBoundingClientRect();
            const leftEdge = Math.max(0, bounds?.left ?? 0) + margin;
            const rightEdge =
                Math.min(
                    window.innerWidth,
                    bounds?.right ?? window.innerWidth,
                ) - margin;
            const room = Math.max(0, rightEdge - leftEdge);
            const panelWidth = Math.min(
                width === "content" ? box.offsetWidth : width,
                room,
            );
            const at =
                align === "end"
                    ? anchor.right - panelWidth
                    : align === "center"
                      ? anchor.left + (anchor.width - panelWidth) / 2
                      : anchor.left;
            const left = Math.min(
                Math.max(leftEdge, at),
                rightEdge - panelWidth,
            );
            const sizing =
                width === "content"
                    ? contentWidth(minWidth, margin, bounds ? room : undefined)
                    : { width: panelWidth };

            let next: CSSProperties;
            if (clampHeight) {
                const topEdge = Math.max(0, bounds?.top ?? 0) + margin;
                const bottomEdge =
                    Math.min(
                        window.innerHeight,
                        bounds?.bottom ?? window.innerHeight,
                    ) - margin;
                const belowTop = Math.min(
                    Math.max(topEdge, anchor.bottom + gap),
                    bottomEdge,
                );
                const aboveBottom = Math.max(
                    topEdge,
                    Math.min(anchor.top - gap, bottomEdge),
                );
                const below = bottomEdge - belowTop;
                const above = aboveBottom - topEdge;
                // The visible box includes the border. Add the content hidden by a previous height limit.
                const fullHeight =
                    box.offsetHeight + (box.scrollHeight - box.clientHeight);
                const opensAbove =
                    preferredSide === "top"
                        ? fullHeight <= above || above >= below
                        : fullHeight > below && above > below;
                const maxHeight = Math.max(
                    bounds ? 0 : MIN_CLAMPED_HEIGHT,
                    opensAbove ? above : below,
                );
                const height = Math.min(fullHeight, maxHeight);
                const top = opensAbove
                    ? Math.max(topEdge, aboveBottom - height)
                    : belowTop;
                next = { left, top, ...sizing, maxHeight };
            } else {
                const height = box.offsetHeight;
                const below = anchor.bottom + gap;
                const top =
                    (preferredSide === "top" ||
                        below + height > window.innerHeight - margin) &&
                    anchor.top - gap - height >= margin
                        ? anchor.top - gap - height
                        : below;
                next = { left, top, ...sizing };
            }
            setStyle((previous) =>
                sameStyle(previous, next) ? previous : next,
            );
        }

        place();
        window.addEventListener("resize", place);
        window.addEventListener("scroll", place, true);
        const observer =
            typeof ResizeObserver === "undefined"
                ? null
                : new ResizeObserver(place);
        if (dialog) observer?.observe(dialog);
        if (trigger.current) observer?.observe(trigger.current);
        if (panel.current) observer?.observe(panel.current);
        return () => {
            observer?.disconnect();
            window.removeEventListener("resize", place);
            window.removeEventListener("scroll", place, true);
            // Reset placement so reopening measures the panel without its
            // previous constraints.
            setStyle(hiddenStyle(width, minWidth, margin));
        };
    }, [
        open,
        trigger,
        panel,
        align,
        preferredSide,
        width,
        minWidth,
        gap,
        margin,
        clampHeight,
    ]);

    return style;
}
