import {
    useCallback,
    useEffect,
    useMemo,
    useRef,
    useState,
    type ComponentProps,
    type KeyboardEvent,
} from "react";
import { NodeApi } from "platejs";
import { Button, Icon, LiveRegion } from "../../ui";
import { choices, type Block } from "./blocks";

type Props = {
    blocks: Block[];
    selected: number;
    move: (from: number, to: number) => void;
    focus: (index: number) => void;
    actions: (index: number) => void;
    close: () => void;
};

const icons: Record<string, ComponentProps<typeof Icon>["name"]> = {
    note: "info",
    expand: "chevron-down",
    example: "book-open",
    carousel: "gallery-horizontal",
    links: "layers",
    download: "arrow-down",
    email: "external-link",
    faq: "circle-question-mark",
    dice: "dices",
    protected: "pin",
    img: "image",
    ul: "menu",
};
const glyphs: Record<string, string> = {
    p: "¶",
    blockquote: "❝",
    hr: "—",
    ol: "1.",
};

function describe(block: Block) {
    const type = choices[block.type] || "Protected section";
    const text = NodeApi.string(block).trim();
    const title = block.label || block.alt || text || type;
    return {
        id: String(block.id),
        type,
        title,
        words: text.match(/\S+/g)?.length ?? 0,
    };
}

type Drag = { from: number; to: number; keyboard: boolean };

export function Outline({
    blocks,
    selected,
    move,
    focus,
    actions,
    close,
}: Props) {
    const list = useRef<HTMLDivElement>(null);
    const pointer = useRef<number | null>(null);
    const startY = useRef(0);
    const [drag, setDrag] = useState<Drag>();
    const [message, announce] = useState("");
    const rows = useMemo(() => blocks.map(describe), [blocks]);
    const words = rows.reduce((count, row) => count + row.words, 0);
    const last = rows.length - 1;
    const clamp = (i: number) => Math.max(0, Math.min(last, i));

    const active = drag?.keyboard ? drag.to : selected;
    useEffect(() => {
        const parent = list.current;
        const row = parent?.children[active];
        if (!parent || !row) return;
        // Scroll only the sidebar. Scrolling the document here loses the caret.
        const bounds = parent.getBoundingClientRect();
        const rect = row.getBoundingClientRect();
        if (rect.top < bounds.top) parent.scrollTop += rect.top - bounds.top;
        else if (rect.bottom > bounds.bottom)
            parent.scrollTop += rect.bottom - bounds.bottom;
    }, [active]);

    // Equal-height rows let the pointer cross long guides without building a
    // quadratic table of every possible source and destination.
    const destination = useCallback(
        (y: number) => {
            const parent = list.current!;
            const height =
                parent.firstElementChild!.getBoundingClientRect().height;
            return Math.max(
                0,
                Math.min(
                    last,
                    Math.floor(
                        (y -
                            parent.getBoundingClientRect().top +
                            parent.scrollTop) /
                            height,
                    ),
                ),
            );
        },
        [last],
    );
    const dragging = drag?.keyboard === false;
    useEffect(() => {
        if (!dragging) return;
        let frame: number;
        function scroll() {
            const parent = list.current;
            const y = pointer.current;
            if (!parent || y === null) return;
            const rect = parent.getBoundingClientRect();
            const distance = Math.min(40, rect.height / 3);
            const delta =
                Math.min(0, y - rect.top - distance) +
                Math.max(0, y - rect.bottom + distance);
            if (delta) {
                parent.scrollTop += Math.max(-14, Math.min(14, delta * 0.35));
                const to = destination(y);
                setDrag((previous) =>
                    previous && previous.to !== to
                        ? { ...previous, to }
                        : previous,
                );
            }
            frame = requestAnimationFrame(scroll);
        }
        frame = requestAnimationFrame(scroll);
        return () => cancelAnimationFrame(frame);
    }, [dragging, destination]);

    function cancel() {
        pointer.current = null;
        setDrag(undefined);
    }
    function drop(from: number, to: number, handle?: HTMLButtonElement) {
        cancel();
        if (from === to) return;
        move(from, to);
        announce(
            "Moved " +
                rows[from].title +
                " to position " +
                (to + 1) +
                " of " +
                rows.length +
                ".",
        );
        if (handle)
            requestAnimationFrame(() => handle.focus({ preventScroll: true }));
    }
    function key(event: KeyboardEvent<HTMLButtonElement>, i: number) {
        const at = drag?.to ?? i;
        const targets: Record<string, number> = {
            ArrowUp: at - 1,
            ArrowDown: at + 1,
            Home: 0,
            End: last,
        };
        if (event.key === "Escape") {
            cancel();
            announce("Move cancelled.");
        } else if (event.key === "Enter" || event.key === " ") {
            if (drag) drop(i, at, event.currentTarget);
            else {
                setDrag({ from: i, to: i, keyboard: true });
                announce(
                    "Use arrow keys to move. Enter drops the block. Escape cancels.",
                );
            }
        } else if (Object.hasOwn(targets, event.key)) {
            const to = clamp(targets[event.key]);
            if (!drag) drop(i, to, event.currentTarget);
            else {
                setDrag({ ...drag, to });
                announce("Position " + (to + 1) + " of " + rows.length);
            }
        } else return;
        event.preventDefault();
        event.stopPropagation();
    }

    return (
        <div className="fp-outline-panel">
            <div className="fp-outline-caption">
                Page outline <span>{blocks.length}</span>
                <small>
                    {words.toLocaleString()} {words === 1 ? "word" : "words"}
                </small>
                <Button
                    variant="ghost"
                    compact
                    size="sm"
                    aria-label="Close page outline"
                    onClick={close}
                >
                    <Icon name="x" />
                </Button>
            </div>
            <LiveRegion className="sr-only">{message}</LiveRegion>
            <div ref={list} className="fp-outline-list">
                {rows.map(({ type, title, id }, i) => {
                    const kind = blocks[i].type;
                    const heading = /^h[1-6]$/.test(kind);
                    return (
                        <div
                            key={id}
                            className="fp-outline-entry"
                            data-current={i === selected}
                            data-heading={heading}
                            data-dragging={drag?.from === i}
                            data-drop={
                                drag?.to === i && i !== drag.from
                                    ? i < drag.from
                                        ? "before"
                                        : "after"
                                    : undefined
                            }
                        >
                            <Button
                                variant="ghost"
                                size="sm"
                                className="fp-outline-grip"
                                aria-label={"Move block " + (i + 1)}
                                title="Drag or use the arrow keys to move"
                                aria-pressed={drag?.from === i}
                                disabled={last === 0}
                                onKeyDown={(event) => key(event, i)}
                                onBlur={() => {
                                    if (drag?.keyboard) cancel();
                                }}
                                onPointerDown={(event) => {
                                    if (event.button !== 0) return;
                                    event.currentTarget.setPointerCapture(
                                        event.pointerId,
                                    );
                                    startY.current = event.clientY;
                                }}
                                onPointerMove={(event) => {
                                    if (
                                        !event.currentTarget.hasPointerCapture(
                                            event.pointerId,
                                        )
                                    )
                                        return;
                                    if (
                                        pointer.current === null &&
                                        Math.abs(
                                            startY.current - event.clientY,
                                        ) < 4
                                    )
                                        return;
                                    pointer.current = event.clientY;
                                    const to = destination(event.clientY);
                                    if (drag?.to !== to)
                                        setDrag({
                                            from: i,
                                            to,
                                            keyboard: false,
                                        });
                                }}
                                onPointerUp={(event) => {
                                    if (drag && pointer.current !== null)
                                        drop(i, destination(event.clientY));
                                }}
                                onLostPointerCapture={cancel}
                                onPointerCancel={cancel}
                            >
                                <Icon name="grip-vertical" />
                            </Button>
                            <Button
                                variant="ghost"
                                size="sm"
                                className="fp-outline-pick"
                                aria-current={
                                    selected === i ? "location" : undefined
                                }
                                title={
                                    type === title ? type : type + " · " + title
                                }
                                onClick={() => focus(i)}
                            >
                                <span aria-hidden="true">
                                    {icons[kind] ? (
                                        <Icon name={icons[kind]} />
                                    ) : heading ? (
                                        kind.toUpperCase()
                                    ) : (
                                        glyphs[kind]
                                    )}
                                </span>
                                <span>{title}</span>
                            </Button>
                            <Button
                                variant="ghost"
                                size="sm"
                                aria-label={"Actions for block " + (i + 1)}
                                className="fp-outline-actions"
                                onClick={() => actions(i)}
                            >
                                <Icon name="ellipsis" />
                            </Button>
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
