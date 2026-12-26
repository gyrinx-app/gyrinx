import { useEffect, useRef, useState, type RefObject } from "react";
import { Button, Icon } from "../../ui";
import type { Block } from "./blocks";

type Position = { top: number; height: number };

export function Grips({
    root,
    blocks,
    move,
    open,
}: {
    root: RefObject<HTMLDivElement | null>;
    blocks: Block[];
    move: (from: number, to: number) => void;
    open: (i: number) => void;
}) {
    const order = JSON.stringify(blocks.map((node) => node.id));
    const [rows, layout] = useState<Position[]>([]);
    const [drag, setDrag] = useState<number>();
    const start = useRef(0);
    useEffect(() => {
        const parent = root.current;
        if (!parent) return;
        function measure() {
            if (!parent) return;
            const top = parent.getBoundingClientRect().top;
            const elements = parent.querySelectorAll(
                ".fp-body > [data-slate-node='element']",
            );
            layout(
                Array.from(elements, (element) => {
                    const rect = element.getBoundingClientRect();
                    return { top: rect.top - top, height: rect.height };
                }),
            );
        }
        measure();
        function hover(event: PointerEvent) {
            if (!parent) return;
            const element =
                event.target instanceof Element
                    ? event.target.closest(
                          ".fp-body > [data-slate-node=element]",
                      )
                    : null;
            const previous = parent.querySelector<HTMLElement>(
                ".fp-rail[data-hover]",
            );
            const index = element
                ? Array.prototype.indexOf.call(
                      element.parentElement?.children,
                      element,
                  )
                : -1;
            const row =
                index >= 0
                    ? parent.querySelectorAll<HTMLElement>(".fp-rail")[index]
                    : null;
            if (row === previous) return;
            previous?.removeAttribute("data-hover");
            if (row) row.dataset.hover = "true";
        }
        parent.addEventListener("pointerover", hover);
        parent.addEventListener("pointerleave", hover);
        const observer = new ResizeObserver(measure);
        observer.observe(parent);
        return () => {
            observer.disconnect();
            parent.removeEventListener("pointerover", hover);
            parent.removeEventListener("pointerleave", hover);
        };
    }, [order, root]);

    function target(y: number) {
        const at = y - (root.current?.getBoundingClientRect().top || 0);
        return rows.filter((row) => row.top + row.height / 2 < at).length;
    }
    return (
        <>
            {rows.map(
                ({ top, height }, i) =>
                    blocks[i] && (
                        <div
                            className="fp-rail"
                            key={String(blocks[i].id)}
                            style={{ top, height }}
                        >
                            <Button
                                variant="ghost"
                                size="sm"
                                compact
                                aria-label={"Move or edit block " + (i + 1)}
                                title="Drag to move, or choose block actions"
                                onPointerDown={(event) => {
                                    event.currentTarget.setPointerCapture(
                                        event.pointerId,
                                    );
                                    start.current = event.clientY;
                                }}
                                onPointerMove={(event) => {
                                    if (
                                        !event.currentTarget.hasPointerCapture(
                                            event.pointerId,
                                        )
                                    )
                                        return;
                                    if (
                                        Math.abs(
                                            event.clientY - start.current,
                                        ) > 4
                                    )
                                        setDrag(target(event.clientY));
                                    if (event.clientY < 120)
                                        window.scrollBy(0, -16);
                                    if (event.clientY > window.innerHeight - 60)
                                        window.scrollBy(0, 16);
                                }}
                                onPointerCancel={() => setDrag(undefined)}
                                onPointerUp={(event) => {
                                    const to = target(event.clientY);
                                    if (drag !== undefined)
                                        move(i, to > i ? to - 1 : to);
                                    else open(i);
                                    setDrag(undefined);
                                }}
                                onClick={(event) => {
                                    if (event.detail === 0) open(i);
                                }}
                            >
                                <Icon name="grip-vertical" />
                            </Button>
                        </div>
                    ),
            )}
            {drag !== undefined && rows.length > 0 && (
                <div
                    className="fp-drop"
                    style={{
                        top:
                            rows[drag]?.top ??
                            rows[rows.length - 1].top +
                                rows[rows.length - 1].height,
                    }}
                />
            )}
        </>
    );
}
